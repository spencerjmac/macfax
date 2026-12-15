"""
V0-8a: cfb_ingest_detail refetches a cached response that predates a game being final, and nothing else.
Real client and cache code on a fixture cache; only the network (requests.Session.get) is faked.
"""

import io
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings

from cfb.models import CFBGame, CFBTeam
from cfb.providers.cache import RawCache, cache_name

KICK = {3: datetime(2025, 9, 13, 23, 30, tzinfo=timezone.utc), 4: datetime(2025, 9, 20, 23, 30, tzinfo=timezone.utc),
        5: datetime(2025, 9, 27, 23, 30, tzinfo=timezone.utc)}
SEP_15 = datetime(2025, 9, 15, tzinfo=timezone.utc)   # after week 3's finals, before week 4 kicks off


def summary(completed):
    return {"header": {"competitions": [{"status": {"type": {"completed": completed}}}]}}


class _Response:
    status_code = 200

    def __init__(self, data):
        self.data, self.text = data, json.dumps(data)

    def json(self):
        return self.data


@override_settings(CFBD_API_KEY="test", CFB_DISK_FLOOR_GIB=0)
class StaleRefetchTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patch = override_settings(CFB_CACHE_DIR=tmp.name)
        patch.enable()
        self.addCleanup(patch.disable)
        home = CFBTeam.objects.create(espn_id=10, school="Home U", slug="home-u")
        away = CFBTeam.objects.create(espn_id=20, school="Away St", slug="away-st")

        def game(gid, week, completed, kickoff=None):
            CFBGame.objects.create(espn_id=gid, season=2025, week=week, season_type="regular",
                                   start_date=kickoff or KICK[week], home_team=home, away_team=away,
                                   home_level="fbs", away_level="fbs", is_neutral=False, completed=completed,
                                   home_points=7 if completed else None, away_points=3 if completed else None)

        game(403, 3, True)      # finished before the caches below were written
        game(404, 4, True)      # played after they were written
        game(405, 5, False)     # not played yet
        game(406, 3, True)      # cached late enough by time, but the summary says it wasn't over

        self.seed("cfbd", "/games", {"year": 2025, "seasonType": "both", "classification": "fbs"}, [], SEP_15)
        self.seed("cfbd", "/drives", {"year": 2025, "seasonType": "regular"}, [], SEP_15)
        for path in ("/plays", "/games/teams"):
            for week in (3, 4, 5):
                self.seed("cfbd", path, {"year": 2025, "week": week, "seasonType": "regular"}, [], SEP_15)
        for gid, done in ((403, True), (404, False), (405, False), (406, False)):
            self.seed("espn", "/summary", {"event": gid}, summary(done), SEP_15)

    def seed(self, source, path, params, data, fetched_at):
        written = RawCache(self.root, source).write(cache_name(path, params), json.dumps(data))
        os.utime(written, (fetched_at.timestamp(), fetched_at.timestamp()))

    def run_ingest(self, *extra):
        """The command's network requests as (path, week-or-event) and its output."""
        requests_made = []

        def get(session, url, params=None, **kwargs):
            params = params or {}
            if url.endswith("/info"):
                return _Response({"tierName": "test", "remainingCalls": 1, "monthlyLimit": 1})
            path = next(p for p in ("/drives", "/plays", "/games/teams", "/summary") if url.endswith(p))
            requests_made.append((path, params.get("week") or params.get("event")))
            return _Response(summary(True) if path == "/summary" else [])

        out = io.StringIO()
        with mock.patch("requests.Session.get", get), mock.patch("cfb.providers.http.time.sleep"):
            call_command("cfb_ingest_detail", "--season", "2025", "--parts", "plays,teamstats", "--fetch-only",
                         *extra, stdout=out)
        return sorted(requests_made, key=str), out.getvalue()

    def test_refetches_only_what_predates_a_final_and_then_nothing(self):
        made, out = self.run_ingest()
        self.assertEqual(made, sorted([("/drives", None), ("/plays", 4), ("/games/teams", 4), ("/summary", 404),
                                       ("/summary", 406)], key=str))
        self.assertIn("Cached before a game was final, refetched: 5 responses", out)
        again, out = self.run_ingest()
        self.assertEqual(again, [])
        self.assertNotIn("Cached before a game was final", out)

    def test_cached_during_the_game_is_stale_and_long_after_is_not(self):
        week4 = {"year": 2025, "week": 4, "seasonType": "regular"}
        self.seed("cfbd", "/plays", week4, [], KICK[4] + timedelta(hours=3))
        self.assertIn(("/plays", 4), self.run_ingest()[0])
        self.seed("cfbd", "/plays", week4, [], KICK[4] + timedelta(hours=13))
        self.assertNotIn(("/plays", 4), self.run_ingest()[0])

    def test_cache_only_requests_nothing_and_says_so(self):
        made, out = self.run_ingest("--cache-only", "--espn", "all")
        self.assertEqual(made, [])
        self.assertIn("used as they are (--cache-only): 5 responses", out)
