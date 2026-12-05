"""
Exhibitions the feed lists as finals are never stored; Johnson & Wales is an ordinary non-D-I opponent (Task 10i).
"""

from unittest import mock

from django.test import TestCase

from ncaa.management.commands.ingest_gamelogs import EXHIBITION_GAME_IDS, Command as Ingest
from ncaa.models import Game, Season, Team
from ncaa.tests.test_ingest_side_flip import box, row
from ncaa.utils.team_mapping import TeamMapper


class ExhibitionAndNonD1Tests(TestCase):
    def setUp(self):
        self.season = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        Team.objects.create(name="Brown", slug="brown", is_d1=True)

    def process(self, data, **kw):
        client = mock.Mock()
        client.get_game_details.return_value = {"home": box(98), "away": box(52)}
        return Ingest()._process_game(data, self.season, client, TeamMapper(source="ncaa"), dry_run=False,
                                      source="ncaa", **kw)

    def test_exhibition_is_not_stored_even_on_refresh(self):
        self.assertIn("6653175", EXHIBITION_GAME_IDS)
        result = self.process(row("6653175", "Brown", 75, "Wayne St. (MI)", 82), refresh=True)
        self.assertFalse(result["created"])
        self.assertFalse(Game.objects.exists())

    def test_jwu_game_is_stored_with_a_non_d1_opponent(self):
        self.process(row("6652593", "Brown", 98, "JWU (Providence)", 52), refresh=False)
        game = Game.objects.get(source_game_id="6652593")
        self.assertEqual((game.away_team.name, game.away_team.is_d1), ("JWU (Providence)", False))
        self.assertEqual((game.home_team.name, game.home_score, game.away_score), ("Brown", 98, 52))
