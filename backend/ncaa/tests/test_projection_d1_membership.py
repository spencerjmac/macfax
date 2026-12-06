"""
Team projection ranks and D1 averages use season membership, not Team.is_d1 ("D1 today").

Prod 2026-12-05: Saint Francis (PA) is_d1 true, not D1 in 2026-27 (no membership row), and had an all-zero
2027 rating row that pulled the mean adj_o from 108.423 to 108.127.
"""
from django.test import TestCase

from ncaa.analytics.player_value.team_projection.service import _get_d1_averages, ranked_team_ids
from ncaa.models import Season, Team, TeamSeasonMembership, TeamSeasonRatings


class Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.s26 = Season.objects.create(year=2026, display_name="2025-26")
        cls.s27 = Season.objects.create(year=2027, display_name="2026-27")
        cls.t = {}
        for slug in ("a", "b", "sf", "newbie", "gone"):
            cls.t[slug] = Team.objects.create(slug=slug, name=slug.title(), is_d1=slug != "gone")   # today's flag
        # 2026: a, b, sf, gone are D1; newbie is not (moves up in 2027)
        for slug, d1 in (("a", True), ("b", True), ("sf", True), ("gone", True), ("newbie", False)):
            TeamSeasonMembership.objects.create(season=cls.s26, team=cls.t[slug], is_d1=d1,
                                                is_reclassifying=False if d1 else None, source="manual")
        # 2027: a, b, newbie, gone are D1; sf has no row at all (not D1)
        for slug, d1 in (("a", True), ("b", True), ("newbie", True), ("gone", True)):
            TeamSeasonMembership.objects.create(season=cls.s27, team=cls.t[slug], is_d1=d1,
                                                is_reclassifying=False, source="manual")


class RankedTeamIdsTests(Fixture):
    def ids(self, *slugs):
        return {self.t[s].id for s in slugs}

    def test_projected_season_membership_is_used_when_it_exists(self):
        # projecting 2026 -> 2027: sf is "D1 today" but not D1 in 2027; newbie is D1 in 2027
        got = ranked_team_ids(2026, 2027, [t.id for t in self.t.values()])
        self.assertEqual(got, self.ids("a", "b", "newbie", "gone"))

    def test_source_season_membership_stands_in_when_the_projected_season_has_none(self):
        # projecting 2027 -> 2028 (no 2028 rows yet): D1 in 2027, whatever Team.is_d1 says
        got = ranked_team_ids(2027, 2028, [t.id for t in self.t.values()])
        self.assertEqual(got, self.ids("a", "b", "newbie", "gone"))
        self.assertNotIn(self.t["sf"].id, got)

    def test_only_projected_teams_are_ranked(self):
        self.assertEqual(ranked_team_ids(2026, 2027, [self.t["a"].id, self.t["sf"].id]), self.ids("a"))


class D1AveragesTests(Fixture):
    def test_stray_non_d1_rating_row_does_not_move_the_means(self):
        for slug, o, d in (("a", 110.0, 100.0), ("b", 106.0, 104.0), ("newbie", 108.0, 102.0), ("gone", 108.0, 102.0)):
            TeamSeasonRatings.all_objects.create(team=self.t[slug], season=self.s27, is_pre_tournament=False,
                                                 adj_o=o, adj_d=d, adj_em=o - d, adj_tempo=68.0)
        clean = _get_d1_averages(self.s27)
        TeamSeasonRatings.all_objects.create(team=self.t["sf"], season=self.s27, is_pre_tournament=False,
                                             adj_o=0, adj_d=0, adj_em=0, adj_tempo=0)       # the empty row
        self.assertEqual(_get_d1_averages(self.s27), clean)
        self.assertAlmostEqual(clean[0], 108.0)
        self.assertAlmostEqual(clean[1], 102.0)
