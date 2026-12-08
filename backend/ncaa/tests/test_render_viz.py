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


class NBALandscapeSlideTests(SimpleTestCase):
    teams = [{"team_slug": f"t{i}", "o_rate": 110 + i * 0.3, "d_rate": 112 - i * 0.1} for i in range(30)]

    def logos(self, expected):
        return [{"slug": slug, "vx": o, "vy": d} for slug, (o, d) in expected.items()]

    def test_values_are_relative_to_the_unweighted_mean(self):
        expected = render.nba_relative(self.teams)
        self.assertAlmostEqual(sum(o for o, _ in expected.values()), 0)
        self.assertAlmostEqual(sum(d for _, d in expected.values()), 0)
        self.assertEqual(render.check_nba(self.logos(expected), expected), [])

    def test_raw_values_or_a_missing_team_fail(self):
        expected = render.nba_relative(self.teams)
        raw = [{"slug": t["team_slug"], "vx": t["o_rate"], "vy": t["d_rate"]} for t in self.teams]
        self.assertEqual(len(render.check_nba(raw, expected)), 3)  # both means, and every value
        self.assertIn("29 teams, expected 30", render.check_nba(self.logos(expected)[:29], expected))


def _rows():
    def row(slug, adj_o, adj_d, efg=50.0, tov=18.0, orb=30.0, ftr=33.0):
        return {"team_slug": slug, "adj_o": adj_o, "adj_d": adj_d, "efg_pct": efg, "tov_pct": tov,
                "orb_pct": orb, "ftr": ftr}
    return [row("a", 120, 90), row("b", 110, 95, tov=16.0), row("c", 130, 99)]


class MatchupSlideTests(SimpleTestCase):
    def test_whole_percents_sum_to_100_and_round_halves_up(self):
        for prob in (0, 0.004, 0.495, 0.5, 0.505, 0.552, 0.9996, 1):
            self.assertEqual(sum(render.whole_percents(prob)), 100)
        self.assertEqual(render.whole_percents(0.552), (55, 45))
        self.assertEqual(render.whole_percents(0.545), (55, 45))

    def test_whole_scores_never_tie(self):
        self.assertEqual(render.whole_scores(74.1, 72.7, 1.4), (74, 73))
        self.assertEqual(render.whole_scores(73.4, 73.1, 0.3), (74, 73))
        self.assertEqual(render.whole_scores(73.1, 73.4, -0.3), (73, 74))

    def test_stat_lines_rank_among_all_teams_and_pick_the_better_side(self):
        lines = render.stat_lines(_rows(), "a", "b")
        self.assertEqual(len(lines), 6)
        self.assertEqual(lines[0], ("Adjusted offense", "120.0", 2, "110.0", 3, "a"))
        self.assertEqual(lines[1], ("Adjusted defense", "90.0", 1, "95.0", 2, "a"))  # low is better
        self.assertEqual(lines[2][5], None)  # same eFG% -> same rank
        self.assertEqual(lines[3], ("Turnover rate", "18.0%", 2, "16.0%", 1, "b"))  # low is better

    def test_stat_lines_need_every_value(self):
        rows = _rows()
        rows[1]["ftr"] = None
        with self.assertRaises(CommandError):
            render.stat_lines(rows, "a", "b")
        with self.assertRaises(CommandError):
            render.stat_lines(_rows(), "a", "zzz")

    def test_when_label(self):
        from datetime import datetime
        from ncaa.utils.game_time import ET
        self.assertEqual(render.when_label(datetime(2026, 12, 12, 17, 30, tzinfo=ET)),
                         "Saturday, December 12 · 5:30 PM ET")
        self.assertEqual(render.when_label(datetime(2026, 12, 6, 12, 0, tzinfo=ET)), "Sunday, December 6 · 12:00 PM ET")

    def _found(self, expected):
        text = [("title", "MATCHUP"), ("date", expected["when"]), ("site", expected["site"])]
        text += [("record", r) for r in expected["records"]] + [("prob", f"{p}%") for p in expected["percents"]]
        text += [("score", str(s)) for s in expected["scores"]] + [("label", "Win probability"),
                                                                    ("label", "Projected score")]
        for label, ta, ra, tb, rb, _ in expected["stats"]:
            text += [("label", label), ("stat", ta), ("rank", f"#{ra}"), ("stat", tb), ("rank", f"#{rb}")]
        # DOM order: all the stat values of a row, then ranks, as the slide writes them per side
        return {"broken": [], "images": [{}, {}], "overflow": [], "font": True, "covered": False, "text": text,
                "highlighted": [line[5] for line in expected["stats"]]}

    def _expected(self):
        return {"when": "Saturday, December 12 · 5:30 PM ET", "site": "vs", "records": ["8-2", "9-0"],
                "percents": (55, 45), "scores": (74, 73), "stats": render.stat_lines(_rows(), "a", "b")}

    def test_check_matchup(self):
        expected = self._expected()
        found = self._found(expected)
        # the page writes each side as rank + value (A) and value + rank (B), per row
        stats = [t for k, t in found["text"] if k == "stat"]
        ranks = [t for k, t in found["text"] if k == "rank"]
        self.assertEqual(stats[:2], [expected["stats"][0][1], expected["stats"][0][3]])
        self.assertEqual(render.check_matchup(found, expected), [])

        broken = {**found, "broken": ["x.png"], "overflow": ["stat: 1"], "images": [{}]}
        messages = " ".join(render.check_matchup(broken, expected))
        self.assertIn("failed to load", messages)
        self.assertIn("overflows", messages)
        self.assertIn("expected 2", messages)

        expected_bad = {**expected, "percents": (55, 44)}
        self.assertIn("sum to 100", " ".join(render.check_matchup(found, expected_bad)))

        wrong = {**found, "highlighted": ["b"] * 6}
        self.assertIn("highlighted", " ".join(render.check_matchup(wrong, expected)))
        extra = {**found, "text": found["text"] + [("other", "footer")]}
        self.assertIn("unexpected text", " ".join(render.check_matchup(extra, expected)))
        self.assertTrue(ranks)
