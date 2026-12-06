"""
GET /api/players/ is gzip-compressed when the client asks for it (GZipMiddleware).

The NCAA player list is large (about 11 MB for a full season), so compression
is what keeps it usable on a phone. Django only compresses bodies of 200 bytes
or more, so the test needs one real player row in the response.
"""

import gzip
import json

from django.test import TestCase

from ncaa.models import Player, PlayerSeasonStats, Season, Team

URL = "/api/players/"


class PlayersGzipTests(TestCase):
    def setUp(self):
        season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        team = Team.objects.create(slug="duke", name="Duke", is_d1=True)
        player = Player.objects.create(espn_athlete_id="1001", display_name="Test Player")
        PlayerSeasonStats.objects.create(player=player, season=season, team=team, gp=10, mpg=30.0, pts=18.5)

    def test_players_response_is_gzipped_when_client_accepts_gzip(self):
        resp = self.client.get(URL, HTTP_ACCEPT_ENCODING="gzip")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Encoding"], "gzip")
        self.assertIn("Accept-Encoding", resp["Vary"])
        rows = json.loads(gzip.decompress(resp.content))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["player_name"], "Test Player")

    def test_players_response_is_not_gzipped_without_accept_encoding(self):
        resp = self.client.get(URL)

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("Content-Encoding", resp)
        self.assertEqual(json.loads(resp.content)[0]["player_name"], "Test Player")
