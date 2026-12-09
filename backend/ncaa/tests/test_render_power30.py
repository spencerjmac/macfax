"""render_power30: movement arrows, background choice and the slide self-checks (no browser, no network)."""

import json
import tempfile
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase
from PIL import Image

from ncaa.management.commands import render_power30 as render
from ncaa.management.commands.render_power30 import (PROD_URL, ROOT, apply_override, build_html, build_proof_html,
                                                     check_proof_result, check_result, load_proof, movement, near_white,
                                                     pick_style, proof_text, season_of, tile_color)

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

    def test_no_movement_draws_no_arrows(self):
        rows = [{"rank": r, "prev_rank": 31 - r, "team": {"name": f"T{r}", "slug": f"t{r}"}} for r in range(1, 31)]
        data = {"rankings": rows, "prev_date": "2026-11-22"}
        cache = mock.Mock(report=mock.Mock(return_value=""))
        logo = mock.Mock(read_bytes=mock.Mock(return_value=b"x"))
        with mock.patch.object(render, "espn_ids", return_value={f"t{r}": (f"T{r}", str(r)) for r in range(1, 31)}), \
                mock.patch.object(render, "team_overrides", return_value={}), \
                mock.patch.object(render, "AssetCache", return_value=cache), \
                mock.patch.object(render, "team_tile", return_value=({"bg": "000000", "outline": False,
                                                                       "variant": "default"}, logo)):
            command = render.Command(stdout=StringIO())
            moved = [t["move"] for t in command._tiles(data)[0]]
            still = [t["move"] for t in command._tiles(data, show_movement=False)[0]]
        self.assertEqual((moved.count("up"), moved.count("down")), (15, 15))
        self.assertEqual(set(still), {""})

    def test_as_of_must_be_a_sunday(self):
        with self.assertRaisesMessage(CommandError, "give the Sunday"):
            call_command("render_power30", as_of=date(2026, 11, 30), out="/nonexistent", stdout=StringIO())

PROOF = {"macfax_pct": 61.2, "ap_pct": 57.9, "seasons_better": 9, "seasons": 13, "games": 2300,
         "first_season": 2013, "last_season": 2025}


def proof_found(stats=PROOF, **changes):
    t = proof_text(stats)
    text = " ".join([t["title"], t["line"], t["macfax_name"], t["macfax_value"], t["ap_name"], t["ap_value"],
                     t["foot"]]).split()
    return {"broken": 0, "images": 1, "font": True, "text": text, "outside": 0, "slides": 1,
            "bars": {"macfax": {"share": stats["macfax_pct"] / 100, "color": "rgb(45, 212, 191)", "valueFits": True},
                     "ap": {"share": stats["ap_pct"] / 100, "color": "rgb(154, 160, 166)", "valueFits": True}},
            **changes}


class ProofSlideTests(SimpleTestCase):
    def config(self, **changes):
        path = Path(tempfile.mkdtemp()) / "power30_proof.json"
        path.write_text(json.dumps({**PROOF, **changes, "source": "test"}))
        return path

    def test_committed_config_is_the_launch_claim(self):
        stats = load_proof()
        self.assertEqual((stats["macfax_pct"], stats["ap_pct"], stats["seasons_better"], stats["seasons"],
                          stats["games"], stats["first_season"], stats["last_season"]),
                         (60.7, 58.4, 10, 14, 2271, 2012, 2026))

    def test_text_is_exactly_the_brief(self):
        t = proof_text(load_proof())
        self.assertEqual((t["title"], t["line"]), ("HOW WE KNOW", "When two ranked teams met, the higher-ranked team won:"))
        self.assertEqual((t["macfax_name"], t["macfax_value"], t["ap_name"], t["ap_value"]),
                         ("MacFax", "60.7%", "AP Poll", "58.4%"))
        self.assertEqual(t["foot"], "Better in 10 of 14 seasons \u00b7 2,271 games \u00b7 2012\u20132026")

    def test_numbers_come_from_the_config_not_the_template(self):
        html = build_proof_html(load_proof(self.config()), b"x", b"x")
        for shown in ("61.2%", "57.9%", "Better in 9 of 13 seasons", "2,300 games", "2013\u20132025"):
            self.assertIn(shown, html)
        for hard_coded in ("60.7", "58.4", "2,271", "2012", "10 of 14"):
            self.assertNotIn(hard_coded, html)
        self.assertIn('data-pct="61.2" style="width:61.2%', html)           # bar length = the percentage
        self.assertIn('data-pct="57.9" style="width:57.9%', html)
        self.assertEqual(html.count('class="slide"'), 1)

    def test_config_is_validated(self):
        bad = {"missing key": None, "pct over 100": {"macfax_pct": 101}, "pct zero": {"ap_pct": 0},
               "pct not a number": {"macfax_pct": "61"}, "MacFax not above AP": {"macfax_pct": 57.9},
               "better > seasons": {"seasons_better": 14}, "games not an int": {"games": 2300.5},
               "years reversed": {"first_season": 2025, "last_season": 2013}, "bool": {"games": True}}
        for label, changes in bad.items():
            if changes is None:
                path = self.config()
                data = json.loads(path.read_text()); del data["games"]; path.write_text(json.dumps(data))
            else:
                path = self.config(**changes)
            with self.assertRaises(ValueError, msg=label):
                load_proof(path)
        with self.assertRaises(ValueError):
            load_proof(Path(tempfile.mkdtemp()) / "nope.json")

    def test_self_checks(self):
        self.assertEqual(check_proof_result(proof_found(), PROOF), [])
        self.assertTrue(check_proof_result(proof_found(text=proof_found()["text"] + ["extra"]), PROOF))
        self.assertTrue(check_proof_result(proof_found(font=False), PROOF))
        self.assertTrue(check_proof_result(proof_found(outside=2), PROOF))
        self.assertTrue(check_proof_result(proof_found(broken=1), PROOF))
        wrong = proof_found()
        wrong["bars"]["macfax"]["share"] = 0.5
        self.assertTrue(any("macfax bar" in m for m in check_proof_result(wrong, PROOF)))
        tight = proof_found()
        tight["bars"]["ap"]["valueFits"] = False
        self.assertTrue(any("does not fit" in m for m in check_proof_result(tight, PROOF)))
        swapped = proof_found()
        swapped["bars"]["macfax"]["share"], swapped["bars"]["ap"]["share"] = 0.579, 0.612
        self.assertTrue(check_proof_result(swapped, PROOF))

    def test_with_proof_refuses_a_bad_config_before_any_request(self):
        with mock.patch.object(render, "PROOF_FILE", self.config(macfax_pct=50.0)), \
                mock.patch.object(render.requests, "get", side_effect=AssertionError("no request")):
            with self.assertRaisesMessage(CommandError, "not above ap_pct"):
                call_command("render_power30", as_of=date(2026, 12, 6), out="/nonexistent", source="prod",
                             with_proof=True, stdout=StringIO())


class AssetCacheTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for name, value in (("LOGO_DIR", self.tmp / "logos"), ("COLORS_FILE", self.tmp / "team_colors.json")):
            patcher = mock.patch.object(render, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def espn(self, logo_status=200, team=None, logo_statuses=None):
        png = BytesIO()
        Image.new("RGBA", (20, 20), (255, 255, 255, 255)).save(png, "PNG")
        team = {"color": "003594", "alternateColor": "ffb81c"} if team is None else team

        def get(url, timeout):
            if "/teams/" in url:
                return mock.Mock(status_code=200, json=mock.Mock(return_value={"team": team}))
            status = (logo_statuses or {}).get("dark" if "500-dark" in url else "default", logo_status)
            return mock.Mock(status_code=status, content=png.getvalue())

        return mock.patch.object(render.requests, "get", side_effect=get)

    def test_missing_assets_are_fetched_cached_and_reported_once(self):
        with self.espn():
            cache = render.AssetCache()
            style, logo = render.team_tile(cache, "7", "gamma", {})
            cache.save()
        self.assertEqual((style["bg"], logo.exists()), ("003594", True))
        self.assertIn("newly cached: 1 (gamma)", cache.report())
        with mock.patch.object(render.requests, "get", side_effect=AssertionError):   # all cached now
            again = render.AssetCache()
            render.team_tile(again, "7", "gamma", {})
        self.assertEqual(again.report(), "newly cached: none")

    def test_fails_only_when_espn_has_none(self):
        with self.espn(logo_statuses={"dark": 404}):           # no dark logo: the default one still works
            self.assertEqual(render.team_tile(render.AssetCache(), "7", "gamma", {})[0]["variant"], "default")
        with self.espn(logo_status=404), self.assertRaisesMessage(LookupError, "no logo"):
            render.team_tile(render.AssetCache(), "8", "delta", {})
        with self.espn(team={}), self.assertRaisesMessage(LookupError, "no colour"):
            render.team_tile(render.AssetCache(), "9", "exie", {})
        with self.espn(logo_status=503), self.assertRaisesMessage(CommandError, "ESPN returned 503"):
            render.team_tile(render.AssetCache(), "10", "zeta", {})


class ExportPower30WebTests(SimpleTestCase):
    def test_committed_web_tiles_match_tools_assets(self):
        committed = ROOT / "web" / "src" / "lib" / "power30Tiles.json"
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("ncaa.management.commands.render_power30.requests.get", side_effect=AssertionError):
                call_command("export_power30_web", web_dir=Path(tmp), offline=True, stdout=StringIO())
            fresh = json.loads((Path(tmp) / "src" / "lib" / "power30Tiles.json").read_text())
        self.assertEqual(fresh, json.loads(committed.read_text()),
                         "run: python manage.py export_power30_web, and commit")
        for slug in fresh:
            self.assertTrue((ROOT / "web" / "public" / "power30" / f"{slug}.png").exists(), slug)
