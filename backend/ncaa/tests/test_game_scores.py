"""
compute_adjusted_ratings per-game values (Task 2.2, Game Score).

Invariants pinned here:
- The full-season write stores the final iteration's game_adj_o / game_adj_d on every rated team-game.
- Closure: the solver's weighted mean of a team's stored per-game values plus its shrinkage term gives back the
  team's stored AdjO / AdjD.
- --game-scores-only stores the same per-game values and writes nothing else: stored ratings, rankings and
  national averages stay as they were (no rows created either).
- A team-game the solve skips (non-D1 opponent, game no longer final) is null, and stale values are cleared.
- --pre-tournament runs never write per-game values; --game-scores-only refuses the read-only and snapshot modes.
"""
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


class GameScoreTests(TestCase):
    def setUp(self):
        self.season = Season.objects.create(year=2010, display_name="2009-10", is_current=False,
                                            selection_sunday_date=date(2010, 3, 14))
        self.teams = [Team.objects.create(name=n, slug=n.lower(), is_d1=True, elevation=e)
                      for n, e in (("Alpha", 0), ("Beta", 4500), ("Gamma", 800))]
        self.non_d1 = Team.objects.create(name="Small College", slug="small-college", is_d1=False)
        for t in self.teams:
            TeamSeasonMembership.objects.create(season=self.season, team=t, is_d1=True, is_reclassifying=False,
                                                source="manual")
            for pre in (False, True):
                TeamSeasonMetrics.all_objects.create(team=t, season=self.season, is_pre_tournament=pre, games=4,
                                                     ortg=100.0, drtg=100.0, pace=68.0)
        self.nat = NationalAverages.objects.create(
            season=self.season, avg_ortg=100.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0, avg_orb=30.0,
            avg_ftr=33.0, total_possessions=1000.0, total_games=10)
        a, b, c = self.teams
        games = [(date(2010, 1, 5), a, b, 80, 70, False), (date(2010, 1, 9), b, c, 75, 65, False),
                 (date(2010, 1, 12), c, a, 70, 72, True), (date(2010, 3, 20), a, b, 66, 81, False),
                 (date(2010, 3, 22), c, b, 88, 60, False)]
        self.games = []
        for n, (d, h, aw, hs, as_, neutral) in enumerate(games, start=1):
            g = Game.objects.create(season_year=2010, game_date=d, home_team=h, away_team=aw, status="final",
                                    home_score=hs, away_score=as_, source="espn", source_game_id=f"gs{n}",
                                    period_count=2, neutral_site=neutral, elevation=h.elevation)
            box(g, h, aw, "H", hs)
            box(g, aw, h, "A", as_)
            self.games.append(g)
        # a non-D1 opponent: not in the solve
        g = Game.objects.create(season_year=2010, game_date=date(2010, 1, 2), home_team=a, away_team=self.non_d1,
                                status="final", home_score=90, away_score=50, source="espn",
                                source_game_id="gs-nond1", period_count=2)
        self.non_d1_row = box(g, a, self.non_d1, "H", 90)
        box(g, self.non_d1, a, "A", 50)

    def _solve(self, **kw):
        solver = Solver()
        call_command(solver, season=2010, stdout=StringIO(), stderr=StringIO(), iterations=50, no_bpr_prior=True,
                     **kw)
        return solver

    def _stored_game_values(self):
        return {(r.team_id, r.game_id): (r.game_adj_o, r.game_adj_d) for r in TeamGameStats.objects.all()}

    def test_full_write_stores_values_and_closes(self):
        solver = self._solve()
        stored = self._stored_game_values()
        rated = {k: v for k, v in stored.items() if v[0] is not None}
        self.assertEqual(len(rated), 10)  # 5 D1 games x 2 teams
        self.assertEqual(set(rated), set(solver.game_values))
        for tid in [t.id for t in self.teams]:
            sw, k, prior_o, prior_d = solver.team_terms[tid]
            rows = [(gid, v) for (t, gid), v in rated.items() if t == tid]
            o = (sum(solver.game_values[(tid, gid)][2] * v[0] for gid, v in rows) + k * prior_o) / (sw + k)
            d = (sum(solver.game_values[(tid, gid)][2] * v[1] for gid, v in rows) + k * prior_d) / (sw + k)
            r = TeamSeasonRatings.all_objects.get(team_id=tid, season=self.season, is_pre_tournament=False)
            self.assertAlmostEqual(o, r.adj_o, places=4)
            self.assertAlmostEqual(d, r.adj_d, places=4)
        row = TeamGameStats.objects.filter(game_adj_o__isnull=False).first()
        self.assertAlmostEqual(row.game_score, row.game_adj_o - row.game_adj_d)
        self.assertIsNone(TeamGameStats.objects.get(pk=self.non_d1_row.pk).game_score)

    def test_game_scores_only_writes_only_per_game_columns(self):
        self._solve()
        full = self._stored_game_values()
        TeamGameStats.objects.update(game_adj_o=None, game_adj_d=None)
        # Stored ratings that differ from what the solve gives: they must survive untouched
        TeamSeasonRatings.all_objects.filter(season=self.season).update(adj_o=1.0, adj_d=2.0, adj_em=-1.0,
                                                                        rank_adj_em=99)
        before = list(TeamSeasonRatings.all_objects.order_by("id").values())
        nat_before = NationalAverages.objects.filter(pk=self.nat.pk).values().get()
        self._solve(game_scores_only=True, update_natavg=True)
        self.assertEqual(self._stored_game_values(), full)
        self.assertEqual(list(TeamSeasonRatings.all_objects.order_by("id").values()), before)
        self.assertEqual(NationalAverages.objects.filter(pk=self.nat.pk).values().get(), nat_before)

    def test_game_scores_only_creates_no_rating_rows(self):
        self._solve(game_scores_only=True)
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)
        self.assertEqual(TeamGameStats.objects.filter(game_adj_o__isnull=False).count(), 10)

    def test_skipped_rows_cleared(self):
        TeamGameStats.objects.filter(pk=self.non_d1_row.pk).update(game_adj_o=150.0, game_adj_d=50.0)
        self._solve()
        # the game is later canceled: its rows drop out of the solve and lose their values
        Game.objects.filter(pk=self.games[1].pk).update(status="canceled")
        self._solve(game_scores_only=True)
        nulls = TeamGameStats.objects.filter(game_adj_o__isnull=True, game_adj_d__isnull=True)
        self.assertEqual({r.game_id for r in nulls}, {self.games[1].id, self.non_d1_row.game_id})

    def test_pre_tournament_run_writes_no_game_values(self):
        self._solve(pre_tournament=True)
        self.assertTrue(TeamSeasonRatings.all_objects.filter(is_pre_tournament=True).exists())
        self.assertFalse(TeamGameStats.objects.filter(game_adj_o__isnull=False).exists())

    def test_read_only_modes_write_no_game_values(self):
        self._solve(no_write=True)
        self._solve(as_of=date(2010, 2, 1))
        self.assertFalse(TeamGameStats.objects.filter(game_adj_o__isnull=False).exists())

    def test_game_scores_only_refuses_other_modes(self):
        for kw in ({"pre_tournament": True}, {"as_of": date(2010, 2, 1)}, {"no_write": True}):
            err = StringIO()
            call_command("compute_adjusted_ratings", season=2010, game_scores_only=True, stdout=StringIO(),
                         stderr=err, **kw)
            self.assertIn("--game-scores-only", err.getvalue())
        self.assertFalse(TeamGameStats.objects.filter(game_adj_o__isnull=False).exists())
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)
