"""render_power30: movement arrows, background choice and the slide self-checks (no browser, no network)."""

from datetime import date
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase
from PIL import Image

from ncaa.management.commands.render_power30 import (build_html, check_result, movement, pick_background,
                                                     season_of)

AS_OF = date(2026, 11, 29)


def found(**changes):
    text = ["POWER", "30", "through", "November", "29,", "2026", *map(str, range(1, 31))]
    return {"tiles": 30, "ranks": list(range(1, 31)), "logos": 30, "broken": 0, "font": True,
            "asOf": "2026-11-29", "text": text, **changes}


class RenderPower30Tests(SimpleTestCase):
    def test_movement(self):
        self.assertEqual([movement(5, prev, True) for prev in (8, 5, 2, 48, None)],
                         ["up", "", "down", "up", "up"])
        self.assertEqual(movement(5, None, False), "")          # first ranking of the season: no arrows

    def test_season_of(self):
        self.assertEqual((season_of(AS_OF), season_of(date(2027, 3, 14))), (2027, 2027))

    def test_alternate_only_when_the_team_colour_hides_the_logo(self):
        red = Image.new("RGBA", (50, 50), (200, 16, 46, 255))
        self.assertEqual(pick_background(red, "c8102e", "ffffff")[:2], ("ffffff", "alternate"))
        self.assertEqual(pick_background(red, "003594", "ffffff")[:2], ("003594", "color"))
        self.assertEqual(pick_background(red, "c8102e", None)[:2], ("c8102e", "color"))

    def test_self_checks(self):
        self.assertEqual(check_result(found(), AS_OF), [])
        for change in ({"tiles": 29}, {"ranks": [1] + list(range(1, 30))}, {"broken": 1}, {"font": False},
                       {"asOf": "2026-11-22"}, {"text": found()["text"] + ["Houston"]}):
            self.assertTrue(check_result(found(**change), AS_OF), change)

    def test_slide_has_one_tile_per_team_and_arrows_only_for_movers(self):
        tiles = [{"rank": r, "bg": "000000", "logo": b"x", "move": {1: "", 2: "up", 3: "down"}.get(r, "")}
                 for r in range(1, 31)]
        html = build_html(tiles, AS_OF, b"x", b"x")
        self.assertEqual(html.count('class="tile"'), 30)
        self.assertEqual((html.count('data-move="up"'), html.count('data-move="down"')), (1, 1))
        self.assertIn("through November 29, 2026", html)

    def test_as_of_must_be_a_sunday(self):
        with self.assertRaisesMessage(CommandError, "give the Sunday"):
            call_command("render_power30", as_of=date(2026, 11, 30), out="/nonexistent", stdout=StringIO())
