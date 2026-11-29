"""
Résumé calculators (Power 30 Task 3): ncaa.analytics.resume and compute_resume.

Invariants pinned here:
- SOR is the exact Poisson-binomial tail P(benchmark wins >= W); sor_logit = ln(p / (1 - p)).
- Win probabilities and margins are forecast_game's math unrounded (forecast_game_unrounded), not the
  display-rounded forecast_game values.
- WAB = sum(result - bubble team's win probability) over the team's games.
- Game value = mean of (clip(margin, ±C) - clip(benchmark's expected margin, ±C)) / 2C.
- Quadrant edges follow the NCAA site ranges exactly.
- Benchmarks are picked by as-of AdjEM rank among the teams passed in.
- Only games where both teams were D-I that season count (membership, not Team.is_d1 today).
- compute_resume: one row per D-I team, games after --as-of ignored, nothing written to the DB.
"""
import csv
import itertools
import os
import random
import tempfile
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from api.matchup_engine import forecast_game, forecast_game_unrounded
from ncaa.analytics.resume import (QUADRANT_LIMITS, build_resume, default_bubble_rank, game_value, logit,
                                   poisson_binomial_tail, quadrant, rank_teams)
from ncaa.models import (Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonMembership,
                         TeamSeasonMetrics, TeamSeasonRatings)

NAT = dict(nat_avg_ortg=100.0, hca_points=3.5, sigma=10.5)


def brute_tail(probs, k):
    total = 0.0
    for outcome in itertools.product((0, 1), repeat=len(probs)):
        if sum(outcome) >= k:
            pr = 1.0
            for o, p in zip(outcome, probs):
                pr *= p if o else 1 - p
            total += pr
    return total


def ratings_for(ems):
    """{team_id: rating} with AdjEM ems[i] for team i + 1, split evenly between offense and defense."""
    return {i + 1: {"aor": 100 + em / 2, "adr": 100 - em / 2, "pace": 68.0} for i, em in enumerate(ems)}


def fg(a, b, site):
    ra, rb = a, b
    return forecast_game_unrounded(adj_o_a=ra["aor"], adj_d_a=ra["adr"], adj_em_a=ra["aor"] - ra["adr"], tempo_a=ra["pace"],
                         adj_o_b=rb["aor"], adj_d_b=rb["adr"], adj_em_b=rb["aor"] - rb["adr"], tempo_b=rb["pace"],
                         site=site, **NAT)


class MathTests(SimpleTestCase):
    def test_poisson_binomial_matches_brute_force(self):
        rng = random.Random(7)
        for _ in range(30):
            probs = [rng.random() for _ in range(rng.randint(1, 9))]
            for k in range(len(probs) + 2):
                self.assertAlmostEqual(poisson_binomial_tail(probs, k), brute_tail(probs, k), places=12)
        self.assertEqual(poisson_binomial_tail([], 0), 1.0)
        self.assertAlmostEqual(poisson_binomial_tail([0.5, 0.5], 1), 0.75)

    def test_logit(self):
        self.assertAlmostEqual(logit(0.5), 0.0)
        self.assertAlmostEqual(logit(0.2), -logit(0.8))
        self.assertTrue(logit(1.0) > 25 and logit(0.0) < -25)   # clipped, finite

    def test_quadrant_edges(self):
        cases = {"home": [(30, 1), (31, 2), (75, 2), (76, 3), (160, 3), (161, 4)],
                 "neutral": [(50, 1), (51, 2), (100, 2), (101, 3), (200, 3), (201, 4)],
                 "away": [(75, 1), (76, 2), (135, 2), (136, 3), (240, 3), (241, 4)]}
        for site, pairs in cases.items():
            for rank, q in pairs:
                self.assertEqual(quadrant(rank, site), q, (site, rank))
        self.assertEqual(set(QUADRANT_LIMITS), {"home", "neutral", "away"})

    def test_forecast_game_is_rounded_unrounded(self):
        r = ratings_for([17.3, -4.1])
        for site in ("home", "away", "neutral"):
            raw, shown = fg(r[1], r[2], site), forecast_game(
                adj_o_a=r[1]["aor"], adj_d_a=r[1]["adr"], adj_em_a=17.3, tempo_a=68.0, adj_o_b=r[2]["aor"],
                adj_d_b=r[2]["adr"], adj_em_b=-4.1, tempo_b=68.0, site=site, **NAT)
            self.assertEqual(shown["margin"], round(raw["margin"], 1))
            self.assertEqual(shown["prob_a"], round(raw["prob_a"], 3))
            self.assertEqual(shown["spread_team"], raw["spread_team"])
            self.assertNotEqual(raw["prob_a"], round(raw["prob_a"], 3))   # full precision, not display

    def test_default_bubble_rank(self):
        self.assertEqual([default_bubble_rank(y) for y in (2012, 2026, 2027, 2030)], [61, 61, 70, 70])

    def test_game_value_clips_and_scales(self):
        self.assertAlmostEqual(game_value(30, 5, 15), (15 - 5) / 30)
        self.assertAlmostEqual(game_value(-40, 20, 15), -1.0)
        self.assertAlmostEqual(game_value(3, 3, 15), 0.0)

    def test_rank_teams(self):
        r = ratings_for([5, 20, -3, 20])
        self.assertEqual(rank_teams(r, [1, 2, 3, 4, 99]), [2, 4, 1, 3])   # tie on 20 -> lower id first; 99 unrated


class BuildResumeTests(SimpleTestCase):
    def setUp(self):
        # 8 teams; AdjEM descending with id, so as-of rank == id
        self.r = ratings_for([30, 25, 20, 15, 10, 5, 0, -5])
        self.ids = list(range(1, 9))
        # team 6: beat 1 at home by 20, lost at 2 by 3, beat 3 neutral by 1, beat 9 (not in the D-I list) by 50
        g = [(6, 1, "home", 80, 60), (6, 2, "away", 70, 73), (6, 3, "neutral", 61, 60), (6, 9, "home", 100, 50)]
        self.games = g + [(o, t, {"home": "away", "away": "home"}.get(s, s), op, p) for t, o, s, p, op in g]

    def build(self, **kw):
        rows, bench = build_resume(self.games, self.r, self.ids, sor_rank=4, bubble_rank=5, gv_rank=2, margin_cap=15,
                                   **NAT, **kw)
        return {row["team_id"]: row for row in rows}, bench

    def test_one_row_per_team_and_non_member_games_dropped(self):
        rows, bench = self.build()
        self.assertEqual(sorted(rows), self.ids)
        self.assertEqual(bench, {"sor": 4, "bubble": 5, "gv": 2})
        t6 = rows[6]
        self.assertEqual((t6["games"], t6["wins"], t6["losses"]), (3, 2, 1))   # the game v team 9 is out
        self.assertEqual(rows[8]["games"], 0)
        self.assertEqual(rows[8]["sor_p"], 1.0)
        self.assertIsNone(rows[8]["game_value"])

    def test_metrics_for_team_6(self):
        rows, _ = self.build()
        t6, r = rows[6], self.r
        sched = [(1, "home", 1, 20), (2, "away", 0, -3), (3, "neutral", 1, 1)]
        bubble = [fg(r[5], r[o], s)["prob_a"] for o, s, _, _ in sched]
        self.assertAlmostEqual(t6["wab"], sum(w - p for (_, _, w, _), p in zip(sched, bubble)))
        sor = [fg(r[4], r[o], s)["prob_a"] for o, s, _, _ in sched]
        self.assertAlmostEqual(t6["sor_p"], brute_tail(sor, 2))
        self.assertAlmostEqual(t6["sor_logit"], logit(brute_tail(sor, 2)))
        gv = [game_value(m, fg(r[2], r[o], s)["margin"], 15) for o, s, _, m in sched]
        self.assertAlmostEqual(t6["game_value"], sum(gv) / 3)
        # unrounded: the rounded probabilities give a different WAB
        rounded = [round(p, 3) for p in bubble]
        self.assertNotAlmostEqual(t6["wab"], sum(w - p for (_, _, w, _), p in zip(sched, rounded)), places=7)
        # opponent ranks 1 (home: Q1), 2 (away: Q1), 3 (neutral: Q1)
        self.assertEqual((t6["q1_w"], t6["q1_l"], t6["q2_w"] + t6["q3_w"] + t6["q4_w"]), (2, 1, 0))

    def test_benchmark_rank_out_of_range(self):
        with self.assertRaises(ValueError):
            build_resume(self.games, self.r, self.ids, sor_rank=9, **NAT)

    def test_ranks_order(self):
        rows, _ = self.build()
        by = lambda col: sorted(rows, key=lambda t: rows[t][col])
        self.assertEqual(by("sor_rank")[0], min(rows, key=lambda t: (rows[t]["sor_p"], t)))
        self.assertEqual(by("wab_rank")[0], max(rows, key=lambda t: (rows[t]["wab"], -t)))
        self.assertEqual(by("game_value_rank")[-1], 8)   # no games: ranked last


def box(game, team, opp, ha, pts, fga=60, fta=20, oreb=10, tov=12):
    return TeamGameStats.objects.create(game=game, team=team, opponent=opp, home_away=ha, pts=pts,
                                        fgm=pts // 2 - 5, fga=fga, fta=fta, ftm=10, oreb=oreb, dreb=25, tov=tov)


def build_league(self):
    """Six D-I teams (2009-10), plus Exie (D-I today, not that season) and a game after Feb 1. Sets self.t,
    self.ex, self.season, self.out."""
    self.season = Season.objects.create(year=2010, display_name="2009-10", is_current=False,
                                        selection_sunday_date=date(2010, 3, 14))
    names = ["Alpha", "Beta", "Gamma", "Delta", "Eps", "Zeta"]
    self.t = [Team.objects.create(name=n, slug=n.lower(), is_d1=True) for n in names]
    # Hartford-style: D-I today (Team.is_d1) but not a D-I member that season
    self.ex = Team.objects.create(name="Exie", slug="exie", is_d1=True)
    for t in self.t:
        TeamSeasonMembership.objects.create(season=self.season, team=t, is_d1=True, is_reclassifying=False,
                                            source="manual")
        TeamSeasonMetrics.all_objects.create(team=t, season=self.season, is_pre_tournament=False, games=3,
                                             ortg=100.0, drtg=100.0, pace=68.0)
    TeamSeasonMembership.objects.create(season=self.season, team=self.ex, is_d1=False, is_reclassifying=False,
                                        source="manual")
    NationalAverages.objects.create(season=self.season, avg_ortg=100.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                    avg_orb=30.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10,
                                    hca_points=3.5, prediction_sigma=10.5)
    n = 0
    a, b, c, d, e, z = self.t
    sched = [(a, b, 80, 70), (c, d, 75, 65), (e, z, 70, 72), (a, c, 66, 60), (b, d, 81, 70), (z, a, 60, 75),
             (d, e, 70, 64), (b, z, 72, 71), (c, e, 90, 80), (a, self.ex, 100, 40)]
    for day, (h, aw, hs, as_) in enumerate(sched, start=1):
        n += 1
        g = Game.objects.create(season_year=2010, game_date=date(2010, 1, day), home_team=h, away_team=aw,
                                status="final", home_score=hs, away_score=as_, source="espn",
                                source_game_id=f"res{n}", period_count=2)
        box(g, h, aw, "H", hs)
        box(g, aw, h, "A", as_)
    late = Game.objects.create(season_year=2010, game_date=date(2010, 3, 1), home_team=z, away_team=a,
                               status="final", home_score=90, away_score=50, source="espn",
                               source_game_id="res-late", period_count=2)
    box(late, z, a, "H", 90)
    box(late, a, z, "A", 50)
    self.out = os.path.join(tempfile.mkdtemp(), "r.csv")


class ComputeResumeCommandTests(TestCase):
    def setUp(self):
        build_league(self)

    def run_cmd(self, as_of):
        call_command("compute_resume", season=2010, as_of=as_of, out=self.out, sor_rank=2, bubble_rank=3, gv_rank=1,
                     no_bpr_prior=True, stdout=StringIO())
        return {r["team_slug"]: r for r in csv.DictReader(open(self.out))}

    def test_rows_games_and_no_writes(self):
        rows = self.run_cmd(date(2010, 2, 1))
        self.assertEqual(sorted(rows), sorted(t.slug for t in self.t))          # one row per D-I member; no Exie
        a = rows["alpha"]
        self.assertEqual((a["games"], a["wins"], a["losses"]), ("3", "3", "0"))  # Exie game and late game out
        self.assertEqual(sum(int(r["games"]) for r in rows.values()), 18)        # 9 D-I games x 2 sides
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)
        self.assertEqual({r["as_of"] for r in rows.values()}, {"2010-02-01"})
        self.assertEqual(sorted(int(r["rank_adj_em"]) for r in rows.values()), list(range(1, 7)))
        for r in rows.values():
            q = sum(int(r[f"q{i}_{x}"]) for i in range(1, 5) for x in "wl")
            self.assertEqual(q, int(r["games"]))

    def test_late_game_counts_after_its_date(self):
        rows = self.run_cmd(date(2010, 3, 2))
        self.assertEqual((rows["alpha"]["games"], rows["alpha"]["losses"]), ("4", "1"))
