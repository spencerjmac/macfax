"""
compute_sor: home-court advantage applies (lowercase sites; the Game's neutral flag counts), canceled 0-0
'final' games are skipped, and reruns are identical.

SOR is exact (a Poisson-binomial), counts only games where both teams were D1 that season on the actual and the
expected side, takes its baseline from D1 teams only, and clears the rank of a team with no D1 game.
"""
from datetime import date
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

import numpy as np

from api.matchup_engine import forecast_game_unrounded
from ncaa.management.commands.compute_sor import compute_sor_season, poisson_binomial_tail, sor_logit
from ncaa.models import (
    Game, NationalAverages, PipelineConfig, Season, Team, TeamGameStats, TeamSeasonMembership, TeamSeasonRatings,
)


class ComputeSorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2025, display_name="2024-25")
        NationalAverages.objects.create(
            season=cls.season, avg_ortg=105.0, avg_pace=68.0, avg_efg=0.5, avg_tov=0.18, avg_orb=0.3, avg_ftr=0.3,
            total_possessions=1.0, total_games=3, hca_points=3.0, prediction_sigma=11.0, coef_efg=0.0,
            coef_tov=0.0, coef_orb=0.0, coef_ftr=0.0, coef_intercept=0.0, coef_r_squared=0.0)
        PipelineConfig.objects.update_or_create(pk=1, defaults=dict(
            sor_baseline_rank_min=1, sor_baseline_rank_max=3, sor_fallback_rank_min=1, sor_fallback_rank_max=3))
        cls.teams = [Team.objects.create(slug=f"s{i}", name=f"S{i}", is_d1=True) for i in range(3)]
        for rank, t in enumerate(cls.teams, start=1):
            TeamSeasonRatings.all_objects.create(team=t, season=cls.season, is_pre_tournament=False, adj_o=105.0 - rank,
                                                 adj_d=100.0, adj_em=5.0 - rank, adj_tempo=68.0, rank_adj_em=rank)
        # (home, away, neutral flag, home pts, away pts); the last is canceled ('final' 0-0)
        for n, (h, a, neutral, hs, as_) in enumerate(
                [(0, 1, False, 70, 60), (2, 0, False, 70, 60), (1, 2, True, 70, 60), (0, 2, False, 0, 0)], start=1):
            g = Game.objects.create(season_year=2025, game_date=date(2025, 1, n), home_team=cls.teams[h],
                                    away_team=cls.teams[a], status="final", home_score=hs, away_score=as_,
                                    neutral_site=neutral, source="espn", source_game_id=f"sor{n}")
            TeamGameStats.objects.create(game=g, team=cls.teams[h], opponent=cls.teams[a], home_away="H", pts=hs)
            TeamGameStats.objects.create(game=g, team=cls.teams[a], opponent=cls.teams[h], home_away="A", pts=as_)

    def _run(self):
        seen = []

        def spy(**kw):
            seen.append(kw["site"])
            return forecast_game_unrounded(**kw)

        with mock.patch("ncaa.management.commands.compute_sor.forecast_game_unrounded", side_effect=spy):
            call_command("compute_sor", season=2025, stdout=StringIO())
        return seen

    def test_sites_lowercase_neutral_flag_and_canceled_skipped(self):
        seen = self._run()
        # 3 played games x 2 sides; the canceled game is never forecast
        self.assertEqual(len(seen), 6)
        self.assertEqual(sorted(seen), ["away", "away", "home", "home", "neutral", "neutral"])

    def test_rerun_gives_same_ranks(self):
        self._run()
        first = list(TeamSeasonRatings.all_objects.order_by("team_id").values_list("sor_rank", flat=True))
        self._run()
        second = list(TeamSeasonRatings.all_objects.order_by("team_id").values_list("sor_rank", flat=True))
        self.assertEqual(first, second)


class PoissonBinomialTests(TestCase):
    """The exact tail against a 200,000-trial simulation of the same games."""

    def test_exact_matches_simulation_within_0_005(self):
        probs = [0.93, 0.81, 0.77, 0.64, 0.58, 0.52, 0.47, 0.41, 0.33, 0.25, 0.18, 0.09, 0.04]
        rng = np.random.default_rng(12345)
        wins = (rng.random((200_000, len(probs))) < np.array(probs)).sum(axis=1)
        for k in range(0, len(probs) + 1):
            self.assertAlmostEqual(poisson_binomial_tail(probs, k), float((wins >= k).mean()), delta=0.005, msg=f"k={k}")

    def test_edges(self):
        self.assertEqual(poisson_binomial_tail([0.5, 0.5], 0), 1.0)
        self.assertEqual(poisson_binomial_tail([0.5, 0.5], 3), 0.0)
        self.assertAlmostEqual(poisson_binomial_tail([0.5, 0.5], 2), 0.25)
        self.assertAlmostEqual(poisson_binomial_tail([1.0, 0.0, 0.5], 2), 0.5)
        self.assertAlmostEqual(poisson_binomial_tail([1e-3] * 30, 20), 0.0, places=30)   # tiny tail is not rounded away


class SorLogitTests(TestCase):
    """The sort key: log P(X >= k) - log P(X < k), exact where P(X >= k) rounds to 1.0, independent of game order."""

    def test_weak_records_are_told_apart_where_the_probability_rounds_to_one(self):
        strong = [0.99] * 30          # the baseline almost surely wins most of these
        one_win, two_wins = sor_logit(strong, 1), sor_logit(strong, 2)
        self.assertEqual(poisson_binomial_tail(strong, 1), 1.0)      # rounded away
        self.assertEqual(poisson_binomial_tail(strong, 2), 1.0)
        self.assertLess(two_wins, one_win)                           # two wins is still the better record
        self.assertAlmostEqual(one_win, -np.log(0.01 ** 30), delta=1e-6)   # log(1 - p0) - log(p0), p0 = 0.01^30

    def test_key_does_not_depend_on_game_order(self):
        probs = list(np.random.default_rng(7).random(31))
        for k in (0, 1, 3, 15, 30, 31, 32):
            self.assertEqual(sor_logit(probs, k), sor_logit(list(reversed(probs)), k))

    def test_key_follows_the_tail(self):
        probs = [0.93, 0.81, 0.77, 0.64, 0.58, 0.52, 0.47, 0.41, 0.33, 0.25]
        for k in range(1, len(probs) + 1):
            t = poisson_binomial_tail(probs, k)
            self.assertAlmostEqual(sor_logit(probs, k), np.log(t) - np.log1p(-t), delta=1e-9)
        self.assertEqual(sor_logit(probs, 0), np.inf)
        self.assertEqual(sor_logit(probs, 11), -np.inf)


class D1OnlyTests(TestCase):
    """Non-D1 games are ignored; the baseline is D1 only; a team with no D1 game has no rank."""

    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2025, display_name="2024-25")
        NationalAverages.objects.create(
            season=cls.season, avg_ortg=105.0, avg_pace=68.0, avg_efg=0.5, avg_tov=0.18, avg_orb=0.3, avg_ftr=0.3,
            total_possessions=1.0, total_games=3, hca_points=3.0, prediction_sigma=11.0, coef_efg=0.0,
            coef_tov=0.0, coef_orb=0.0, coef_ftr=0.0, coef_intercept=0.0, coef_r_squared=0.0)
        PipelineConfig.objects.update_or_create(pk=1, defaults=dict(
            sor_baseline_rank_min=2, sor_baseline_rank_max=3, sor_fallback_rank_min=2, sor_fallback_rank_max=3))
        # (slug, D1 that season, adj_em). The strongest team in the table is not D1.
        spec = [("big", False, 30.0), ("a", True, 10.0), ("b", True, 8.0), ("c", True, 2.0), ("d", True, -4.0),
                ("lonely", True, 0.0), ("small", False, -20.0)]
        cls.t = {}
        for slug, d1, em in spec:
            team = Team.objects.create(slug=slug, name=slug.title(), is_d1=True)   # "D1 today" says yes for all
            TeamSeasonMembership.objects.create(season=cls.season, team=team, is_d1=d1,
                                                is_reclassifying=False if d1 else None,
                                                source=TeamSeasonMembership.SOURCE_MANUAL)
            TeamSeasonRatings.all_objects.create(
                team=team, season=cls.season, is_pre_tournament=False, adj_o=105.0 + em / 2, adj_d=105.0 - em / 2,
                adj_em=em, adj_tempo=68.0, rank_adj_em=len(cls.t) + 1, sor_rank=5)      # stale rank 5 everywhere
            cls.t[slug] = team
        cls.n = 0

    def _game(self, home, away, hs, as_):
        self.n += 1
        g = Game.objects.create(season_year=2025, game_date=date(2025, 1, self.n), home_team=self.t[home],
                                away_team=self.t[away], status="final", home_score=hs, away_score=as_,
                                neutral_site=False, source="espn", source_game_id=f"d1{self.n}")
        TeamGameStats.objects.create(game=g, team=self.t[home], opponent=self.t[away], home_away="H", pts=hs)
        TeamGameStats.objects.create(game=g, team=self.t[away], opponent=self.t[home], home_away="A", pts=as_)

    def _schedule(self):
        self._game("a", "b", 70, 60)        # D1 vs D1
        self._game("c", "a", 80, 60)
        self._game("d", "c", 60, 70)
        self._game("a", "small", 90, 50)    # D1 vs non-D1: ignored on both sides
        self._game("b", "small", 90, 50)
        self._game("c", "small", 90, 50)
        self._game("d", "small", 90, 50)
        self._game("lonely", "small", 90, 50)
        self._game("big", "a", 90, 50)      # non-D1 team beating a D1 team: also ignored

    def _run(self):
        call_command("compute_sor", season=2025, stdout=StringIO())
        return {r.team.slug: r.sor_rank for r in TeamSeasonRatings.all_objects.select_related("team")}

    def test_non_d1_wins_are_not_counted_and_cannot_zero_a_team(self):
        self._schedule()
        res = compute_sor_season(2025)
        rows = {r["team"]: r for r in res.rows}
        # d is 0-1 against D1 teams (its four wins over Small do not count); a is 1-1; c is 2-0, b is 0-1
        self.assertEqual((rows["D"]["wins"], rows["D"]["games"]), (0, 1))
        self.assertEqual((rows["A"]["wins"], rows["A"]["games"]), (1, 2))
        self.assertEqual((rows["C"]["wins"], rows["C"]["games"]), (2, 2))
        for r in res.rows:
            self.assertGreater(r["prob"], 0.0, r["team"])
        self.assertNotIn("Small", rows)
        self.assertNotIn("Big", rows)

    def test_baseline_is_d1_only_and_no_d1_game_clears_the_rank(self):
        self._schedule()
        res = compute_sor_season(2025)
        # D1 ranks 2-3 by AdjEM are B (8.0) and C (2.0), not the non-D1 team that tops the table
        self.assertAlmostEqual(res.baseline["adj_em"], 5.0)
        self.assertEqual(res.no_d1_game, 1)                      # Lonely played only Small
        ranks = self._run()
        self.assertIsNone(ranks["lonely"])                       # stale 5 cleared
        self.assertIsNone(ranks["small"])
        self.assertIsNone(ranks["big"])
        self.assertEqual(sorted(r for r in ranks.values() if r is not None), [1, 2, 3, 4])   # a, b, c, d

    def test_records_without_a_win_are_ordered_by_adj_em(self):
        self._schedule()
        ranks = self._run()
        # B (AdjEM 8) and D (AdjEM -4) are both 0-1 against D1 teams: P = 1 for both, the better AdjEM goes first
        self.assertEqual((ranks["b"], ranks["d"]), (3, 4))
        self.assertEqual(self._run(), ranks)                     # and a rerun is identical

    def test_dry_run_writes_nothing(self):
        self._schedule()
        call_command("compute_sor", season=2025, dry_run=True, stdout=StringIO())
        self.assertEqual(set(TeamSeasonRatings.all_objects.values_list("sor_rank", flat=True)), {5})
