"""
Conference rankings slide (render_conference_rankings).

Invariants pinned here:
- A conference's rating is the mean AdjEM of its teams; ranks run best first, conferences showing the same
  one-decimal average share a rank (T-n); independents are left out.
- The grid has at most 8 rows (32 conferences are 4 x 8).
- The data self-check fails on a conference ranked twice or missing, rank gaps, wrong order, and any team
  count / membership that differs from the season's membership file.
- The slide self-check fails on a missing tile, a logo that did not load, a fallback label that does not match,
  overlapping text, and any text but the title, date, ranks, (fallback names) and ratings.
"""

from datetime import date

from django.test import SimpleTestCase

from ncaa.management.commands import render_conference_rankings as r


def team(slug, conf, em):
    return {"team_slug": slug, "team_name": slug.title(), "conference": conf, "adj_em": em}


ROWS = [team("a1", "AAA", 20.0), team("a2", "AAA", 10.0), team("b1", "BBB", 12.0), team("b2", "BBB", 8.0),
        team("b3", "BBB", 4.0), team("c1", "CCC", 30.0), team("i1", "", 50.0), team("i2", "Ind", 40.0)]


class TableTests(SimpleTestCase):
    def test_rank_by_mean_and_drop_independents(self):
        table, independents = r.conference_table(ROWS)
        self.assertEqual(independents, 2)
        self.assertEqual([(c["code"], c["rank"], c["n"]) for c in table], [("CCC", 1, 1), ("AAA", 2, 2), ("BBB", 3, 3)])
        aaa = table[1]
        self.assertEqual((aaa["avg"], aaa["best"]["team_slug"], aaa["worst"]["team_slug"]), (15.0, "a1", "a2"))
        self.assertEqual(table[2]["avg"], 8.0)

    def test_grid_shape_and_labels(self):
        self.assertEqual(r.grid_shape(32), (4, 8))
        self.assertEqual(r.grid_shape(33), (5, 7))
        self.assertEqual(r.grid_shape(5), (1, 5))
        self.assertEqual(r.rate_label(18.44), "+18.4")
        self.assertEqual(r.rate_label(-3.2), "−3.2")
        self.assertEqual(r.through_label(date(2026, 12, 5)), "through December 5, 2026")
        self.assertEqual(r.season_year_of("2026-27"), 2027)


class DataCheckTests(SimpleTestCase):
    def setUp(self):
        self.table, _ = r.conference_table(ROWS)
        self.codes = {"AAA", "BBB", "CCC"}
        self.membership = {"a1": "AAA", "a2": "AAA", "b1": "BBB", "b2": "BBB", "b3": "BBB", "c1": "CCC"}

    def test_clean(self):
        self.assertEqual(r.check_data(self.table, self.codes, self.membership, ROWS), [])
        self.assertEqual(r.check_data(self.table, self.codes, None, ROWS), [])

    def test_failures(self):
        self.assertTrue(r.check_data(self.table, self.codes | {"DDD"}, self.membership, ROWS))       # missing
        self.assertTrue(r.check_data(self.table + [self.table[0]], self.codes, self.membership, ROWS))  # twice
        gap = [dict(c) for c in self.table]
        gap[2]["rank"] = 4
        self.assertTrue(r.check_data(gap, self.codes, self.membership, ROWS))
        unordered = [dict(c) for c in reversed(self.table)]
        for i, c in enumerate(unordered, 1):
            c["rank"] = i
        self.assertTrue(r.check_data(unordered, self.codes, self.membership, ROWS))
        moved = dict(self.membership, b3="AAA")
        self.assertTrue(any("AAA" in m or "BBB" in m for m in r.check_data(self.table, self.codes, moved, ROWS)))


class ResultCheckTests(SimpleTestCase):
    def setUp(self):
        self.table, _ = r.conference_table(ROWS)
        for c in self.table:
            c["logo"] = b"png"
        self.table[2]["logo"] = None   # BBB has no logo: its code is the fallback label
        self.through = date(2026, 12, 5)
        text = f"{r.TITLE} {r.through_label(self.through)} 1 +30.0 2 +15.0 3 BBB +8.0".split()
        self.found = {"tiles": 3, "logos": 2, "fallbacks": ["BBB"], "broken": 0, "outside": [], "clipped": 0,
                      "overlap": [], "font": True, "text": text}

    def test_clean(self):
        self.assertEqual(r.check_result(self.found, self.table, self.through), [])

    def test_each_failure(self):
        for change in ({"tiles": 2}, {"logos": 1}, {"broken": 1}, {"fallbacks": []}, {"outside": ["x"]},
                       {"clipped": 1}, {"overlap": ["3"]}, {"font": False}, {"text": ["extra"]}):
            self.assertTrue(r.check_result({**self.found, **change}, self.table, self.through), change)


class TieTests(SimpleTestCase):
    """Conferences showing the same one-decimal average share the best rank ('T-n'); the next rank skips."""

    def setUp(self):
        rows = [team("c1", "CCC", 30.0), team("a1", "AAA", 10.04), team("b1", "BBB", 10.02),
                team("d1", "DDD", 5.0), team("e1", "EEE", 10.2)]
        self.table, _ = r.conference_table(rows)
        self.rows = rows
        self.codes = {"AAA", "BBB", "CCC", "DDD", "EEE"}

    def test_shared_rank_and_skip(self):
        got = [(c["code"], r.rank_label(c)) for c in self.table]
        self.assertEqual(got, [("CCC", "1"), ("EEE", "2"), ("AAA", "T-3"), ("BBB", "T-3"), ("DDD", "5")])
        self.assertEqual([c["tied"] for c in self.table], [False, False, True, True, False])

    def test_check_data_accepts_ties_and_rejects_wrong_ones(self):
        self.assertEqual(r.check_data(self.table, self.codes, None, self.rows), [])
        unshared = [dict(c) for c in self.table]
        for c in unshared:
            if c["code"] == "BBB":
                c["rank"], c["tied"] = 4, False
        self.assertTrue(r.check_data(unshared, self.codes, None, self.rows))
