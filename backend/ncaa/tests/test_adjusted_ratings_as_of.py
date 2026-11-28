"""
compute_adjusted_ratings --as-of / --out (Power 30 Task 2).

Invariants pinned here:
- --as-of D uses only games on or before D: a later game changes nothing (same solve with it deleted).
- --as-of and --out write nothing to the DB; --out writes one CSV row per team, ranked by AdjEM.
- --as-of starts from raw ratings over the same games (no stored metrics needed for the cutoff).
- --as-of with --pre-tournament is refused.
"""
import csv
import os
import tempfile
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import (Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonMembership,
                         TeamSeasonMetrics, TeamSeasonRatings)


def box(game, team, opp, ha, pts, fga=60, fta=20, oreb=10, tov=12):
    return TeamGameStats.objects.create(game=game, team=team, opponent=opp, home_away=ha, pts=pts,
                                        fgm=pts // 2 - 5, fga=fga, fta=fta, ftm=10, oreb=oreb, dreb=25, tov=tov)


class AsOfTests(TestCase):
    def setUp(self):
        self.season = Season.objects.create(year=2010, display_name="2009-10", is_current=False,
                                            selection_sunday_date=date(2010, 3, 14))
        self.teams = [Team.objects.create(name=n, slug=n.lower(), is_d1=True) for n in ("Alpha", "Beta", "Gamma")]
        for t in self.teams:
            TeamSeasonMembership.objects.create(season=self.season, team=t, is_d1=True, is_reclassifying=False,
                                                source="manual")
            # full-season metrics: deliberately not the as-of raw numbers
            TeamSeasonMetrics.all_objects.create(team=t, season=self.season, is_pre_tournament=False, games=3,
                                                 ortg=90.0, drtg=110.0, pace=60.0)
        NationalAverages.objects.create(season=self.season, avg_ortg=100.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=30.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10)
        a, b, c = self.teams
        for n, (d, h, aw, hs, as_) in enumerate([(date(2010, 1, 5), a, b, 80, 70), (date(2010, 1, 9), b, c, 75, 65),
                                                 (date(2010, 1, 12), c, a, 70, 72)], start=1):
            g = Game.objects.create(season_year=2010, game_date=d, home_team=h, away_team=aw, status="final",
                                    home_score=hs, away_score=as_, source="espn", source_game_id=f"asof{n}",
                                    period_count=2)
            box(g, h, aw, "H", hs)
            box(g, aw, h, "A", as_)
        # after the cutoff: Gamma blows out Alpha
        self.late = Game.objects.create(season_year=2010, game_date=date(2010, 2, 20), home_team=c, away_team=a,
                                        status="final", home_score=95, away_score=50, source="espn",
                                        source_game_id="asof-late", period_count=2)
        box(self.late, c, a, "H", 95)
        box(self.late, a, c, "A", 50)
        self.tmp = tempfile.mkdtemp()

    def _solve(self, **kw):
        solver = Solver()
        call_command(solver, season=2010, stdout=StringIO(), iterations=20, no_bpr_prior=True, **kw)
        return solver.solved

    def test_later_games_ignored(self):
        cut = date(2010, 1, 31)
        with_late = self._solve(as_of=cut)
        # the cutoff matters: counting the late game moves the ratings
        self.assertNotEqual(with_late, self._solve(as_of=date(2010, 2, 28)))
        self.late.delete()
        without_late = self._solve(as_of=cut)
        self.assertEqual(with_late, without_late)

    def test_no_db_writes_and_csv_out(self):
        path = os.path.join(self.tmp, "r.csv")
        self._solve(as_of=date(2010, 1, 31), out=path)
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)
        rows = list(csv.DictReader(open(path)))
        self.assertEqual(len(rows), 3)
        self.assertEqual([int(r["rank_adj_em"]) for r in rows], [1, 2, 3])
        ems = [float(r["adj_em"]) for r in rows]
        self.assertEqual(ems, sorted(ems, reverse=True))
        self.assertEqual({r["as_of"] for r in rows}, {"2010-01-31"})
        self.assertEqual({r["use_bpr_prior"] for r in rows}, {"0"})
        # --out alone (no --as-of) is also read-only
        self._solve(out=path)
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)

    def test_starts_from_raw_ratings_of_the_same_games(self):
        raw = Solver._raw_ratings(
            [dict(team_id=r.team_id, opponent_id=r.opponent_id, game_id=r.game_id, fga=r.fga, oreb=r.oreb, tov=r.tov,
                  fta=r.fta, pts=r.pts, minutes=r.minutes, game__period_count=2, game__went_to_ot=False)
             for r in TeamGameStats.objects.filter(game__game_date__lte=date(2010, 1, 31))],
            {(r.game_id, r.team_id): dict(fga=r.fga, oreb=r.oreb, tov=r.tov, fta=r.fta, pts=r.pts)
             for r in TeamGameStats.objects.all()})
        a = self.teams[0]
        # Alpha: 80 + 72 scored, 70 + 70 allowed; every row has 60 - 10 + 12 + 8.8 = 70.8 possessions
        self.assertAlmostEqual(raw[a.id]["aor"], 100 * 152 / 141.6)
        self.assertAlmostEqual(raw[a.id]["adr"], 100 * 140 / 141.6)
        self.assertAlmostEqual(raw[a.id]["pace"], 40 * 141.6 / 80)

    def test_as_of_with_pre_tournament_refused(self):
        err = StringIO()
        call_command("compute_adjusted_ratings", season=2010, as_of=date(2010, 3, 14), pre_tournament=True,
                     stdout=StringIO(), stderr=err)
        self.assertIn("exclusive", err.getvalue())
