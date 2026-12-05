"""render_viz: which teams, the date line, crowding and the slide self-checks (no browser, no network)."""

from datetime import date

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from ncaa.management.commands import render_viz as render


class RenderVizTests(SimpleTestCase):
    def test_landscape_shows_teams_on_or_above_hit_or_miss(self):
        data = {"lines": {"hit_miss": 16.7},
                "teams": [{"net": 20.0}, {"net": 16.7}, {"net": 16.6}]}
        self.assertEqual([t["net"] for t in render.contenders("landscape", data)], [20.0, 16.7])

    def test_subtitle(self):
        data = {"meta": {"season": 2027, "is_pre_tournament": False, "through_date": "2026-12-03"}}
        self.assertEqual(render.subtitle("trapezoid", data), "through December 3, 2026")
        self.assertEqual(render.subtitle("trapezoid", data, date(2026, 12, 4)), "through December 4, 2026")
        self.assertEqual(render.subtitle("landscape", {"season": 2026, "is_pre_tournament": True}),
                         "Selection Sunday 2026")
        with self.assertRaises(CommandError):
            render.subtitle("landscape", {"season": 2027, "is_pre_tournament": False})

    def test_api_url_default(self):
        self.assertEqual(render.api_url_for("http://localhost:3000"), render.LOCAL_API_URL)
        self.assertEqual(render.api_url_for("https://macfax.org/"), "https://macfax.org")
        self.assertEqual(render.api_url_for("http://localhost:3000", "https://macfax.org"), "https://macfax.org")

    def test_covered_share_counts_only_logos_above(self):
        logos = [{"slug": "top", "x": 100, "y": 100}, {"slug": "under", "x": 100, "y": 100},
                 {"slug": "clear", "x": 400, "y": 400}]
        self.assertEqual(render.covered_shares(logos, 58), {"top": 0.0, "under": 1.0, "clear": 0.0})

    def test_check_result(self):
        spec = render.PAGES["trapezoid"]
        sub = "through December 3, 2026"
        found = {"logos": [{"slug": "duke"}], "broken": [], "offSlide": [], "font": True, "covered": False,
                 "text": f"{spec['title']} {sub} {spec['credit']}".split()}
        self.assertEqual(render.check_result(found, ["duke"], spec, sub), [])
        found.update(offSlide=["duke"], text=found["text"] + ["Filters"])
        self.assertEqual(len(render.check_result(found, ["duke"], spec, sub)), 2)
