"""
GET /api/games/ pages through every game exactly once: games share a date and often have no tip time, so the
ordering needs id as a unique tiebreak.
"""

from datetime import date
from unittest import mock

from django.test import TestCase
from rest_framework.pagination import PageNumberPagination

from ncaa.models import Game, Season, Team


class GamesPaginationTests(TestCase):
    def setUp(self):
        Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        a = Team.objects.create(name="Alpha", slug="alpha")
        b = Team.objects.create(name="Beta", slug="beta")
        self.ids = [Game.objects.create(season_year=2027, game_date=date(2026, 11, 2), home_team=a, away_team=b,
                                        status="scheduled", source="ncaa", source_game_id=str(i)).id
                    for i in range(23)]

    def test_no_repeats_across_pages(self):
        seen, url = [], "/api/games/?season=2027"
        with mock.patch.object(PageNumberPagination, "page_size", 5):
            while url:
                data = self.client.get(url).json()
                seen += [g["id"] for g in data["results"]]
                url = data["next"]
        self.assertEqual(seen, sorted(self.ids, reverse=True))
