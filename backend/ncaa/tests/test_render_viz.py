"""render_viz: which teams, the date line, crowding and the slide self-checks (no browser, no network)."""

from datetime import date

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from ncaa.management.commands import render_viz as render


class RenderVizTests(SimpleTestCase):
    def test_team_counts(self):
        def landscape(above, total=60):
            return {"lines": {"hit_miss": 16.7},
                    "teams": [{"net": 16.7}] * above + [{"net": 16.6}] * (total - above)}

        for above, count in ((37, 37), (10, 25), (50, 40)):
            self.assertEqual(render.default_count("landscape", landscape(above)), count)
        self.assertEqual(render.default_count("trapezoid", {"teams": [{}] * 50}), 35)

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

    def test_unreadable_is_covered_from_above_or_too_small(self):
        def box(slug, x, w=50, h=30):
            return {"slug": slug, "x": x, "y": 0, "w": w, "h": h}

        logos = [box("top", 0), box("half", 25), box("clear", 200), box("small", 300, w=39, h=39)]
        self.assertEqual(render.covered_shares(logos), {"top": 0.0, "half": 0.5, "clear": 0.0, "small": 0.0})
        self.assertEqual(render.unreadable(logos), ["half", "small"])

    def test_check_result(self):
        spec = render.PAGES["landscape"]
        sub = "through December 3, 2026"
        text = [["title", spec["title"]], ["date", sub], ["tick", "110"], *(["axis", a] for a in spec["axes"]),
                ["tier", "Final 4"]]
        found = {"logos": [{"slug": "duke"}], "broken": [], "offSlide": [], "onLabel": [], "font": True,
                 "covered": False, "text": text}
        self.assertEqual(render.check_result(found, ["duke"], spec, sub), [])
        found.update(offSlide=["duke"], text=text + [["other", "Filters"]])
        self.assertEqual(len(render.check_result(found, ["duke"], spec, sub)), 2)
