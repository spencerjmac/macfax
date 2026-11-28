"""
fetch_net_rankings date guard: the payload's "updated" date must fall inside the season
(Nov 1 of year-1 through Apr 30 of year), else nothing is written and one line is logged.

Off-season the API keeps serving last season's final NET ("Through Games Apr. 06 2026"),
which must not land on season 2027.
"""
from datetime import date
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.management.commands.fetch_net_rankings import net_date_in_season, parse_net_updated
from ncaa.models import Season, Team, TeamSeasonRatings

GET = "ncaa.management.commands.fetch_net_rankings.requests.get"
LIVE_APR = "Through Games Apr. 06 2026"


class ParseTests(SimpleTestCase):
    def test_live_string(self):
        self.assertEqual(parse_net_updated(LIVE_APR), date(2026, 4, 6))

    def test_variants(self):
        self.assertEqual(parse_net_updated("Through Games Nov. 30 2026"), date(2026, 11, 30))
        self.assertEqual(parse_net_updated("Through Games March 15, 2027"), date(2027, 3, 15))
        self.assertEqual(parse_net_updated("Through Games Sept. 1 2026"), date(2026, 9, 1))

    def test_unparseable(self):
        for s in (None, "", "Unknown", "Through Games Foo. 06 2026", "Through Games Feb. 30 2026"):
            self.assertIsNone(parse_net_updated(s), s)

    def test_window(self):
        self.assertFalse(net_date_in_season(parse_net_updated(LIVE_APR), 2027))
        self.assertTrue(net_date_in_season(parse_net_updated(LIVE_APR), 2026))
        self.assertTrue(net_date_in_season(date(2026, 11, 1), 2027))
        self.assertTrue(net_date_in_season(date(2027, 4, 30), 2027))
        self.assertFalse(net_date_in_season(date(2026, 10, 31), 2027))
        self.assertFalse(net_date_in_season(date(2027, 5, 1), 2027))
        self.assertFalse(net_date_in_season(None, 2027))


class CommandGuardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2027)
        cls.team = Team.objects.create(name="Duke")

    def _run(self, updated):
        resp = mock.Mock()
        resp.json.return_value = {"updated": updated, "data": [{"Rank": "1", "School": "Duke"}]}
        resp.raise_for_status.return_value = None
        out = StringIO()
        with mock.patch(GET, return_value=resp):
            call_command("fetch_net_rankings", season=2027, stdout=out, stderr=StringIO())
        return out.getvalue()

    def test_last_season_date_skips(self):
        out = self._run(LIVE_APR)
        self.assertIn("NET skipped", out)
        self.assertIn("2026-04-06 outside", out)
        self.assertFalse(TeamSeasonRatings.objects.filter(season=self.season).exists())

    def test_missing_date_skips(self):
        out = self._run(None)
        self.assertIn("NET skipped", out)
        self.assertIn("unparseable", out)
        self.assertFalse(TeamSeasonRatings.objects.filter(season=self.season).exists())

    def test_in_season_date_writes(self):
        out = self._run("Through Games Nov. 27 2026")
        self.assertNotIn("NET skipped", out)
        self.assertEqual(TeamSeasonRatings.objects.get(season=self.season, team=self.team).net_rank, 1)
