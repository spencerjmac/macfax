"""render_power30: movement arrows, background choice and the slide self-checks (no browser, no network)."""

import json
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase
from PIL import Image

from ncaa.management.commands.render_power30 import (PROD_URL, ROOT, apply_override, build_html, check_result, movement,
                                                     near_white, pick_style, season_of, tile_color)

AS_OF = date(2026, 11, 29)


def found(**changes):
    text = ["POWER", "30", "through", "November", "29,", "2026", *map(str, range(1, 31))]
    return {"tiles": 30, "ranks": list(range(1, 31)), "colors": ["1c1c1c"] * 30, "logos": 30, "broken": 0, "font": True,
            "asOf": "2026-11-29", "text": text, **changes}


class RenderPower30Tests(SimpleTestCase):
    def test_movement(self):
        self.assertEqual([movement(5, prev, True) for prev in (8, 5, 2, 48, None)],
                         ["up", "", "down", "up", "up"])
        self.assertEqual(movement(5, None, False), "")          # first ranking of the season: no arrows

    def test_season_of(self):
        self.assertEqual((season_of(AS_OF), season_of(date(2027, 3, 14))), (2027, 2027))

    def test_tile_style_cascade(self):
        def logo(rgb):
            return Image.new("RGBA", (50, 50), (*rgb, 255))
        red, white = logo((200, 16, 46)), logo((255, 255, 255))

        def style(color, default, dark, alternate="000066"):
            got = pick_style(color, alternate, default, dark)
            return got and (got["bg"], got["variant"], got["outline"], got["alternate"])

        self.assertEqual(style("003594", red, white), ("003594", "default", False, False))
        self.assertEqual(style("c8102e", red, white), ("c8102e", "dark", False, False))
        self.assertEqual(style("c8102e", red, red), ("c8102e", "dark", True, False))     # outline, not alternate
        self.assertEqual(style("c8102e", red, None), ("c8102e", "default", True, False))
        self.assertEqual(style("ffffff", red, white), ("000066", "default", False, True))  # never a white tile
        self.assertIsNone(style("ffffff", red, white, alternate="fafafa"))

    def test_overrides_change_only_what_they_name(self):
        auto = {"bg": "c8102e", "variant": "dark", "outline": True, "alternate": False}
        self.assertEqual(apply_override(auto, {"outline": False}), {**auto, "outline": False})
        got = apply_override(auto, {"color": "035131"})
        self.assertEqual((got["bg"], got["variant"], got["outline"]), ("035131", "dark", False))
        self.assertEqual(apply_override(None, {"color": "D10000", "logo": "white"}),
                         {"bg": "d10000", "variant": "white", "outline": False})
        for bad in ({"color": "ffffff"}, {"logo": "gold"}, {"colour": "000066"}):
            with self.assertRaises(ValueError):
                apply_override(auto, bad)

    def test_black_and_near_white(self):
        self.assertEqual([tile_color(c) for c in ("000000", "101010", "1a1a1a", "0f2439")],
                         ["1c1c1c", "1c1c1c", "1a1a1a", "0f2439"])
        self.assertEqual([near_white(c) for c in ("ffffff", "f2f2f2", "fdd023", "9aa0a6")],
                         [True, True, False, False])

    def test_prod_source_reads_macfax_org_and_reports_a_404(self):
        response = mock.Mock(status_code=404)
        response.json.return_value = {"detail": "No Power 30 rankings stored"}
        with mock.patch("ncaa.management.commands.render_power30.requests.get", return_value=response) as get:
            with self.assertRaisesMessage(CommandError, "prod /api/ncaa/power30/ 404: No Power 30"):
                call_command("render_power30", as_of=AS_OF, out="/nonexistent", source="prod", stdout=StringIO())
        get.assert_called_once_with(PROD_URL, params={"date": "2026-11-29"}, timeout=60)

    def test_self_checks(self):
        self.assertEqual(check_result(found(), AS_OF), [])
        for change in ({"tiles": 29}, {"ranks": [1] + list(range(1, 30))}, {"broken": 1}, {"font": False},
                       {"asOf": "2026-11-22"}, {"colors": ["ffffff"] + ["1c1c1c"] * 29}, {"text": found()["text"] + ["Houston"]}):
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

class ExportPower30WebTests(SimpleTestCase):
    def test_committed_web_tiles_match_tools_assets(self):
        committed = ROOT / "web" / "src" / "lib" / "power30Tiles.json"
        with tempfile.TemporaryDirectory() as tmp:
            call_command("export_power30_web", web_dir=Path(tmp), stdout=StringIO())
            fresh = json.loads((Path(tmp) / "src" / "lib" / "power30Tiles.json").read_text())
        self.assertEqual(fresh, json.loads(committed.read_text()),
                         "run: python manage.py export_power30_web, and commit")
        for slug in fresh:
            self.assertTrue((ROOT / "web" / "public" / "power30" / f"{slug}.png").exists(), slug)
