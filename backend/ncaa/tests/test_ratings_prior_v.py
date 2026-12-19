"""
The last-seasons prior (V, model 2.0) in compute_adjusted_ratings and ncaa.analytics.ratings_prior.

Pinned:
- deviations are centred on each source season's D-I means, use only D-I full-season rows with all three values,
  and are weighted rho**(j-1) renormalised over the seasons a team has;
- prior strength k = avg_pace * max(floor, K0 * max(0, 1 - games/G));
- V with no past seasons and a constant strength is the flat prior with that fixed shrinkage;
- a team's past seasons pull its rating toward them; --no-bpr-prior is flat whatever the mode;
- the default mode is the projection prior (1.0) and the model version follows the mode;
- season guard: V applies only to seasons >= PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON (2027); an earlier season
  is solved exactly as under the projection prior, whatever the mode. The fixture seasons here are 2010 and
  before, so setUp moves the first V season to 2010; the guard tests move it around 2010.
"""
from datetime import date
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from ncaa.analytics.ratings_prior import last_seasons_deviations, prior_k, season_deviations
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import (Game, NationalAverages, PipelineConfig, Season, Team, TeamGameStats, TeamSeasonMembership,
                         TeamSeasonMetrics, TeamSeasonRatings)
from validation.models import current_model_version


def box(game, team, opp, ha, pts, fga=60, fta=20, oreb=10, tov=12):
    return TeamGameStats.objects.create(game=game, team=team, opponent=opp, home_away=ha, pts=pts,
                                        fgm=pts // 2 - 5, fga=fga, fta=fta, ftm=10, oreb=oreb, dreb=25, tov=tov)


class LastSeasonsPriorTests(TestCase):
    def setUp(self):
        self.real_first_season = PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON
        patcher = mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2010)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.teams = [Team.objects.create(name=n, slug=n.lower(), is_d1=True) for n in ("Alpha", "Beta", "Gamma")]
        self.outsider = Team.objects.create(name="Delta", slug="delta", is_d1=False)
        a, b, c = self.teams
        # past seasons: (adj_o, adj_d, tempo) per team; Delta has a row but is not D-I
        past = {2009: {a: (110, 95, 70), b: (100, 100, 66), c: (90, 105, 64), self.outsider: (60, 140, 50)},
                2008: {a: (106, 99, 68), b: (98, 102, 67)},              # Gamma missing in 2008
                2007: {a: (104, 101, 69), b: (96, 104, 65), c: (100, 100, 70)}}
        for year, rows in past.items():
            s = Season.objects.create(year=year, display_name=f"{year - 1}-{year % 100:02d}", is_current=False)
            for t, (o, d, p) in rows.items():
                TeamSeasonMembership.objects.create(season=s, team=t, is_d1=t.is_d1, is_reclassifying=False,
                                                    source="manual")
                TeamSeasonRatings.all_objects.create(team=t, season=s, is_pre_tournament=False, adj_o=o, adj_d=d,
                                                     adj_em=o - d, adj_tempo=p)
            if year == 2009:   # a pre-tournament row is never used
                TeamSeasonRatings.all_objects.create(team=a, season=s, is_pre_tournament=True, adj_o=200, adj_d=50,
                                                     adj_em=150, adj_tempo=99)
        self.season = Season.objects.create(year=2010, display_name="2009-10", is_current=False,
                                            selection_sunday_date=date(2010, 3, 14))
        for t in self.teams:
            TeamSeasonMembership.objects.create(season=self.season, team=t, is_d1=True, is_reclassifying=False,
                                                source="manual")
            TeamSeasonMetrics.all_objects.create(team=t, season=self.season, is_pre_tournament=False, games=3,
                                                 ortg=100.0, drtg=100.0, pace=68.0)
        NationalAverages.objects.create(season=self.season, avg_ortg=100.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=30.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10)
        for n, (d, h, aw, hs, as_) in enumerate([(date(2010, 1, 5), a, b, 75, 74), (date(2010, 1, 9), b, c, 72, 71),
                                                 (date(2010, 1, 12), c, a, 70, 71)], start=1):
            g = Game.objects.create(season_year=2010, game_date=d, home_team=h, away_team=aw, status="final",
                                    home_score=hs, away_score=as_, source="espn", source_game_id=f"v{n}",
                                    period_count=2)
            box(g, h, aw, "H", hs)
            box(g, aw, h, "A", as_)

    # ── deviations ──────────────────────────────────────────────────────────────────────────────────────
    def test_centred_on_d1_means_only(self):
        a, b, c = self.teams
        dv = season_deviations(2009)
        self.assertEqual(set(dv), {a.id, b.id, c.id})          # Delta (not D-I) left out, and out of the mean
        self.assertAlmostEqual(dv[a.id][0], 10.0)               # mean adj_o 100
        self.assertAlmostEqual(dv[c.id][1], 5.0)                # mean adj_d 100
        self.assertAlmostEqual(dv[b.id][2], 66 - (70 + 66 + 64) / 3)

    def test_weights_renormalised_over_seasons_present(self):
        a, b, c = self.teams
        out = last_seasons_deviations(2010, [a.id, b.id, c.id], seasons=3, rho=0.5)
        d9, d8, d7 = season_deviations(2009), season_deviations(2008), season_deviations(2007)
        exp_a = [(1 * d9[a.id][i] + 0.5 * d8[a.id][i] + 0.25 * d7[a.id][i]) / 1.75 for i in range(3)]
        exp_c = [(1 * d9[c.id][i] + 0.25 * d7[c.id][i]) / 1.25 for i in range(3)]   # no 2008 row
        for i in range(3):
            self.assertAlmostEqual(out[a.id][i], exp_a[i])
            self.assertAlmostEqual(out[c.id][i], exp_c[i])
        one = last_seasons_deviations(2010, [a.id], seasons=1)
        self.assertEqual(one[a.id], d9[a.id])

    def test_team_without_history_has_no_entry(self):
        new = Team.objects.create(name="Newcomer", slug="newcomer", is_d1=True)
        self.assertNotIn(new.id, last_seasons_deviations(2010, [new.id]))

    def test_prior_k(self):
        self.assertAlmostEqual(prior_k(68.0, 0, 6.0, 90.0, 0.0), 6 * 68.0)
        self.assertAlmostEqual(prior_k(68.0, 30, 6.0, 90.0, 0.0), 4 * 68.0)
        self.assertAlmostEqual(prior_k(68.0, 120, 6.0, 90.0, 0.0), 0.0)
        self.assertAlmostEqual(prior_k(68.0, 120, 6.0, 90.0, 1.0), 68.0)
        self.assertAlmostEqual(prior_k(68.0, 500, 6.0, float("inf"), 0.0), 6 * 68.0)

    # ── the solve ───────────────────────────────────────────────────────────────────────────────────────
    def _solve(self, **kw):
        solver = Solver()
        call_command(solver, season=2010, stdout=StringIO(), iterations=40, as_of=date(2010, 2, 1), **kw)
        return solver

    def _set(self, **fields):
        cfg = PipelineConfig.get_config()
        for k, v in fields.items():
            setattr(cfg, k, v)
        cfg.save()

    def test_default_is_projection_model_1(self):
        cfg = PipelineConfig.get_config()
        self.assertEqual(cfg.adj_prior_mode, "projection")
        self.assertEqual(current_model_version(), "1.0")
        self.assertEqual(self._solve().prior_mode, "flat")       # no projection rows here: flat, as before

    def test_no_history_constant_k_equals_flat_fixed_shrinkage(self):
        Season.objects.filter(year__lt=2010).delete()
        self._set(adj_prior_mode="last_seasons", adj_prior_k0_games=3.0, adj_prior_decay_games=90.0,
                  adj_prior_floor_games=3.0)
        v = self._solve()
        self.assertEqual(v.prior_mode, "last_seasons")
        flat = self._solve(no_bpr_prior=True, shrinkage=3.0 * 68.0)
        for t in self.teams:
            for f in ("aor", "adr", "pace"):
                self.assertAlmostEqual(v.solved[t.id][f], flat.solved[t.id][f], places=9)

    def test_history_pulls_toward_past(self):
        a, b, c = self.teams
        flat = self._solve(no_bpr_prior=True)
        self._set(adj_prior_mode="last_seasons")
        v = self._solve()
        em = lambda s, t: s.solved[t.id]["aor"] - s.solved[t.id]["adr"]   # noqa: E731
        # Alpha was the best team in every past season, Gamma the worst in 2009
        self.assertGreater(em(v, a) - em(flat, a), 0)
        self.assertLess(em(v, c) - em(flat, c), 0)
        # tempo is shrunk to the past tempo too: Alpha played fastest
        self.assertGreater(v.solved[a.id]["pace"], flat.solved[a.id]["pace"])
        sw, k, po, pd = v.team_terms[a.id]
        self.assertAlmostEqual(k, prior_k(68.0, 2, 6.0, 90.0, 0.0))   # 2 valid games before the cutoff

    def test_no_bpr_prior_is_flat_in_v_mode(self):
        flat = self._solve(no_bpr_prior=True)
        self._set(adj_prior_mode="last_seasons")
        again = self._solve(no_bpr_prior=True)
        self.assertEqual(again.prior_mode, "flat")
        self.assertEqual(flat.solved, again.solved)

    def test_set_ratings_prior_switches_version(self):
        call_command("set_ratings_prior", mode="last_seasons", stdout=StringIO())
        self.assertEqual(PipelineConfig.get_config().adj_prior_mode, "last_seasons")
        self.assertEqual(current_model_version(), "2.0")
        call_command("set_ratings_prior", mode="projection", stdout=StringIO())
        self.assertEqual(current_model_version(), "1.0")

    # ── season guard ────────────────────────────────────────────────────────────────────────────────────
    def _same(self, a, b):
        self.assertEqual(a.prior_mode, b.prior_mode)
        self.assertEqual(a.solved, b.solved)
        self.assertEqual(a.team_terms, b.team_terms)

    def test_guard_first_season_is_2027(self):
        self.assertEqual(self.real_first_season, 2027)

    def test_guard_config_mode_solves_earlier_season_as_projection(self):
        proj = self._solve()                                       # mode projection (default)
        self._set(adj_prior_mode="last_seasons")
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2011):
            guarded = self._solve()
        self._same(guarded, proj)
        # control: without the guard the same config mode gives a different solve
        unguarded = self._solve()
        self.assertEqual(unguarded.prior_mode, "last_seasons")
        self.assertNotEqual(unguarded.solved, proj.solved)

    def test_guard_explicit_flag_solves_earlier_season_as_projection(self):
        proj = self._solve(prior_mode="projection")
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2011):
            self._same(self._solve(prior_mode="last_seasons"), proj)

    def test_guard_season_given_as_text(self):
        # call_command callers pass the season as text (the CLI parses an int)
        proj = Solver()
        call_command(proj, season="2010", stdout=StringIO(), iterations=40, as_of=date(2010, 2, 1))
        self._set(adj_prior_mode="last_seasons")
        guarded = Solver()
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2011):
            call_command(guarded, season="2010", stdout=StringIO(), iterations=40, as_of=date(2010, 2, 1))
        self._same(guarded, proj)

    def test_guard_season_at_the_first_season_gets_v(self):
        self._set(adj_prior_mode="last_seasons")
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2010):
            self.assertEqual(self._solve().prior_mode, "last_seasons")

    def test_guard_no_bpr_prior_still_flat(self):
        flat = self._solve(no_bpr_prior=True)
        self._set(adj_prior_mode="last_seasons")
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2011):
            self._same(self._solve(no_bpr_prior=True), flat)

    def test_guard_stored_ratings_identical_in_either_mode(self):
        """The full (writing) solve of a guarded season stores the same rows whichever the mode."""
        def stored():
            call_command("compute_adjusted_ratings", season=2010, stdout=StringIO(), iterations=40)
            return sorted(TeamSeasonRatings.all_objects.filter(season=self.season, is_pre_tournament=False)
                          .values_list("team_id", "adj_o", "adj_d", "adj_em", "adj_tempo"))
        proj = stored()
        self.assertEqual(len(proj), 3)
        TeamSeasonRatings.all_objects.filter(season=self.season).delete()
        self._set(adj_prior_mode="last_seasons")
        with mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", 2011):
            self.assertEqual(stored(), proj)

    def test_team_game_load_has_a_fixed_sort_order(self):
        """The solver sums floats in the order of its team-game rows: the load must be ordered (prod's parallel
        plan otherwise returns a different order each run)."""
        with CaptureQueriesContext(connection) as ctx:
            self._solve()
        loads = [q["sql"] for q in ctx.captured_queries
                 if "core_teamgamestats" in q["sql"] and "went_to_ot" in q["sql"] and q["sql"].lstrip().upper().startswith("SELECT")]
        self.assertEqual(len(loads), 1)
        self.assertIn('ORDER BY "core_teamgamestats"."game_id" ASC, "core_teamgamestats"."team_id" ASC', loads[0])
