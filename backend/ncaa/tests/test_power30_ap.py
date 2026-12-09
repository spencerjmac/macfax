"""Power 30 v2 step 1: AP-poll comparison metrics (pure functions) and the AP fixture."""

import csv
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from ncaa.analytics.power30_ap import (ap_positions, blend_positions, final_verdict, prediction, ramp_weight,
                                      week_deltas, zscores)

AP_FILE = Path(settings.BASE_DIR) / "ncaa" / "data" / "ap" / "ap_polls.csv"


def poll(*entries):
    """entries: (team_id, rank or '', points)."""
    return [{"team_id": t, "rank": r, "points": p, "order": i} for i, (t, r, p) in enumerate(entries, start=1)]


class Power30APTests(SimpleTestCase):
    def test_ap_positions_share_ties(self):
        pos = ap_positions(poll((1, 1, 900), (2, 2, 800), (3, "", 50), (4, "", 50), (5, "", 50), (6, "", 10)))
        self.assertEqual(pos, {1: 1, 2: 2, 3: 4.0, 4: 4.0, 5: 4.0, 6: 6})
        tied = ap_positions(poll((1, 1, 900), (2, 2, 300), (3, 2, 300), (4, "", 300)))   # a tie at 2
        self.assertEqual(tied, {1: 1, 2: 2.5, 3: 2.5, 4: 4})

    def test_blend_and_ramp(self):
        zr, zp = {1: 1.0, 2: 0.0, 3: -1.0}, {1: -1.0, 2: 2.0, 3: 0.0}
        self.assertEqual(blend_positions(zr, zp, 1.0), {1: 1, 2: 2, 3: 3})
        self.assertEqual(blend_positions(zr, zp, 0.0), {2: 1, 3: 2, 1: 3})
        self.assertEqual([ramp_weight(f, 0.2, 0.8) for f in (-1, 0, 0.5, 1, 2)], [0.2, 0.2, 0.5, 0.8, 0.8])
        z = zscores({1: 1.0, 2: 3.0, 9: 5.0}, [1, 2])
        self.assertEqual(z, {1: -1.0, 2: 1.0, 9: 3.0})

    def test_prediction_counts_only_listed_pairs_and_ties_half(self):
        rankings = {"m": {1: 1, 2: 2, 3: 3}, "ap": {1: 2.5, 2: 2.5, 3: 1}}
        games = [(1, 2), (3, 1), (1, 4)]          # team 4 is not listed: skipped
        self.assertEqual(prediction(games, {1, 2, 3}, rankings), {"m": (1.0, 2), "ap": (1.5, 2)})

    def test_final_verdict_ties_unlisted_teams(self):
        seeds = {1: 1, 2: 2, 3: 3, 4: 4}
        self.assertAlmostEqual(final_verdict({1: 1, 2: 2, 3: 3, 4: 4, 5: 5}, seeds), 1.0)
        # AP lists only 1 and 2: 3 and 4 tie below them, still a perfect order where it can tell
        self.assertAlmostEqual(final_verdict({1: 1, 2: 2}, seeds, censor_at=2), 0.9486832980505138)
        self.assertAlmostEqual(final_verdict({1: 1, 2: 2, 3: 3, 4: 4}, seeds, censor_at=2), 0.9486832980505138)

    def test_week_deltas_censor_previous_positions(self):
        prev, cur = {1: 1, 2: 2, 3: 40}, {3: 1, 1: 2, 2: 3}
        self.assertEqual(week_deltas(prev, cur, top=3), [39, 1, 1])
        self.assertEqual(week_deltas(prev, cur, top=3, censor_at=30), [30, 1, 1])
        self.assertEqual(week_deltas({1: 1}, {1: 1, 7: 2}, top=2, censor_at=25), [0, 24])


class APFixtureTests(SimpleTestCase):
    def test_every_poll_is_a_clean_top_25_with_mapped_teams(self):
        polls = defaultdict(list)
        for r in csv.DictReader(open(AP_FILE)):
            polls[(r["season"], r["poll_type"], r["poll_week"])].append(r)
            self.assertTrue(r["team_id"] and r["team_slug"], r)
            self.assertTrue(r["source_url"].startswith("http://sports.core.api.espn.com/"), r)
        self.assertEqual(len(polls), 292)
        for key, rows in polls.items():
            ranks = sorted(int(r["rank"]) for r in rows if r["rank"])
            self.assertTrue(25 <= len(ranks) <= 27, key)                # ties at the bottom list 26 or 27
            self.assertEqual(ranks[0], 1, key)
            self.assertTrue(all(r <= i for i, r in enumerate(ranks, start=1)), key)   # ties only, no skipped ranks
            self.assertEqual(len({r["team_id"] for r in rows}), len(rows), key)
            self.assertEqual(len({r["as_of"] for r in rows}), 1, key)
            others = [int(r["points"]) for r in sorted(rows, key=lambda r: int(r["order"])) if not r["rank"]]
            self.assertEqual(others, sorted(others, reverse=True), key)
