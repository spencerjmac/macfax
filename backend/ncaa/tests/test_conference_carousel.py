"""
Conference carousel (render_conference_carousel).

Invariants pinned here:
- A conference's rows are its teams in résumé-score order with conference ranks 1..n.
- Rows are sized so the biggest conference fits the body (18 teams fit at the 1350 px height).
- The data self-check fails on a missing, extra or duplicated team, ranks out of order, a missing or malformed
  record and a missing logo.
- Slide 1's rating rows are the run's as-of AdjEM; a missing one stops the render.
- Every slide must show the run's as-of date.
- The slide self-check fails on a wrong row/logo count, an overflow, overlapping rows, a missing font and text
  other than the expected.
"""

from datetime import date

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from ncaa.analytics.conference_carousel_config import CAROUSEL_CONFERENCES
from ncaa.management.commands import render_conference_carousel as c


def row(slug, conf, score, rank, overall="10-2", conf_rec="5-1"):
    return {"team": {"slug": slug, "name": slug.title()}, "conference": conf, "score": score, "rank": rank,
            "overall_record": overall, "conference_record": conf_rec}


ROWS = [row("a1", "AAA", 1.0, 1), row("b1", "BBB", 0.9, 2), row("a2", "AAA", 0.5, 3), row("a3", "AAA", 0.7, 4)]
MEMBERSHIP = {"a1": "AAA", "a2": "AAA", "a3": "AAA", "b1": "BBB"}


def slide():
    rows = c.conference_rows(ROWS, "AAA")
    for r in rows:
        r["logo"] = b"png"
    return {"code": "AAA", "name": "Triple A", "rows": rows}


class RowTests(SimpleTestCase):
    def test_order_ranks_and_config(self):
        rows = c.conference_rows(ROWS, "AAA")
        self.assertEqual([(r["team"]["slug"], r["conf_rank"]) for r in rows], [("a1", 1), ("a3", 2), ("a2", 3)])
        self.assertEqual([code for code, _ in CAROUSEL_CONFERENCES],
                         ["B12", "SEC", "B10", "BE", "ACC", "MWC", "WCC", "A10"])
        self.assertEqual([name for _, name in CAROUSEL_CONFERENCES],
                         ["Big 12", "SEC", "Big Ten", "Big East", "ACC", "Mountain West", "WCC", "A-10"])

    def test_eighteen_rows_fit(self):
        h = c.row_height(18)
        self.assertLessEqual(c.ROWS_TOP + 18 * h, c.HEIGHT)
        self.assertGreaterEqual(h, 56)
        self.assertEqual(c.row_height(3), 76)   # capped


class DataCheckTests(SimpleTestCase):
    def test_clean_and_failures(self):
        self.assertEqual(c.check_data([slide()], ROWS, MEMBERSHIP), [])
        missing = slide()
        missing["rows"] = missing["rows"][:2]
        self.assertTrue(c.check_data([missing], ROWS, MEMBERSHIP))
        extra = {**MEMBERSHIP, "a4": "AAA"}
        self.assertTrue(c.check_data([slide()], ROWS, extra))
        dup = slide()
        dup["rows"] = dup["rows"] + dup["rows"][:1]
        self.assertTrue(c.check_data([dup], ROWS, MEMBERSHIP))
        ranks = slide()
        ranks["rows"][1]["conf_rank"] = 5
        self.assertTrue(c.check_data([ranks], ROWS, MEMBERSHIP))
        unordered = slide()
        unordered["rows"] = list(reversed(unordered["rows"]))
        self.assertTrue(c.check_data([unordered], ROWS, MEMBERSHIP))
        for bad in (None, "", "5", "5-"):
            nullrec = slide()
            nullrec["rows"][0]["conference_record"] = bad
            self.assertTrue(c.check_data([nullrec], ROWS, MEMBERSHIP), bad)
        nologo = slide()
        nologo["rows"][0]["logo"] = None
        self.assertTrue(c.check_data([nologo], ROWS, MEMBERSHIP))


class AsOfTests(SimpleTestCase):
    def test_grid_rows_use_the_runs_adj_em(self):
        rows = [{**r, "adj_em": 10.0 + i} for i, r in enumerate(ROWS)]
        self.assertEqual(c.grid_rows(rows)[1],
                         {"conference": "BBB", "team_slug": "b1", "team_name": "B1", "adj_em": 11.0})
        for bad in (ROWS, rows[:-1] + [{**rows[-1], "adj_em": None}]):
            with self.assertRaises(CommandError):
                c.grid_rows(bad)

    def test_every_slide_shows_the_as_of_date(self):
        through = date(2026, 11, 29)
        same = ["through November 29, 2026"] * 3
        self.assertEqual(c.check_dates(same, 3, through), [])
        self.assertIn("slide 1", c.check_dates(["through December 6, 2026"] + same[1:], 3, through)[0])
        self.assertTrue(c.check_dates(same[:2] + [""], 3, through))
        self.assertTrue(c.check_dates(same[:2], 3, through))


class ResultCheckTests(SimpleTestCase):
    def setUp(self):
        self.slide, self.through = slide(), date(2026, 11, 29)
        text = c.expected_text(self.slide, self.through)
        self.found = [{"code": "AAA", "rows": 3, "logos": 3, "broken": 0, "outside": [], "rowOverlap": 0,
                       "lastBottom": 1300, "font": True, "text": text}]

    def test_clean(self):
        self.assertEqual(c.check_result(self.found, [self.slide], self.through), [])

    def test_each_failure(self):
        for change in ({"rows": 2}, {"logos": 2}, {"broken": 1}, {"outside": ["cs-name:x"]}, {"rowOverlap": 1},
                       {"font": False}, {"text": ["extra"]}, {"code": "BBB"}):
            found = [{**self.found[0], **change}]
            self.assertTrue(c.check_result(found, [self.slide], self.through), change)
