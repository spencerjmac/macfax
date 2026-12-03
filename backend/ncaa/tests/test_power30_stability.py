"""
Power 30 stability (Task 8): ncaa.analytics.power30_stability.

Invariants pinned here:
- Ramp power weight = w0 * max(0, 1 - (date - Dec 1)/(reveal - Dec 1)): w0 on Dec 1, 0 on/after the reveal.
- Weekly dates: Mondays from the first Monday of December before Selection Sunday, then Selection Sunday.
- A week belongs to the period of its later date; |Δrank| over the current top N; turnover = entries.
- Largest top-10 move and volatile team-weeks consider teams in the top of either week.
"""
from datetime import date

from django.test import SimpleTestCase, TestCase

from ncaa.analytics.power30_stability import (most_volatile, period, ramp_power_weight, stability, week_moves,
                                             weekly_dates)


class RampTests(SimpleTestCase):
    def test_ramp(self):
        dec1, rev = date(2024, 12, 1), date(2025, 2, 15)
        self.assertAlmostEqual(ramp_power_weight(dec1, dec1, rev, 0.5), 0.5)
        self.assertAlmostEqual(ramp_power_weight(rev, dec1, rev, 0.5), 0.0)
        self.assertAlmostEqual(ramp_power_weight(date(2025, 3, 16), dec1, rev, 0.5), 0.0)
        half = date.fromordinal((dec1.toordinal() + rev.toordinal()) // 2)
        self.assertAlmostEqual(ramp_power_weight(half, dec1, rev, 0.3), 0.3 * (1 - (half - dec1).days / 76))
        self.assertEqual(ramp_power_weight(half, dec1, rev, 0.0), 0.0)
        with self.assertRaises(ValueError):
            ramp_power_weight(dec1, dec1, dec1, 0.3)


class DatesTests(SimpleTestCase):
    def test_weekly_dates(self):
        ds = weekly_dates(2025, date(2025, 3, 16))
        self.assertEqual(ds[0], date(2024, 12, 2))                      # first Monday of December 2024
        self.assertEqual(ds[-2:], [date(2025, 3, 10), date(2025, 3, 16)])
        self.assertTrue(all(d.weekday() == 0 for d in ds[:-1]))
        self.assertEqual(weekly_dates(2026, date(2026, 3, 15))[0], date(2025, 12, 1))   # Dec 1 is a Monday

    def test_period(self):
        self.assertEqual([period(date(2024, 12, 30)), period(date(2025, 1, 6)), period(date(2025, 3, 16))],
                         ["Dec", "Jan", "Feb–Mar"])


class StabilityTests(SimpleTestCase):
    def test_metrics(self):
        w1 = list(range(1, 41))
        w2 = [2, 1] + list(range(3, 30)) + [35, 30] + list(range(31, 35)) + list(range(36, 41))   # 35 jumps in
        w3 = [12] + [t for t in w2 if t != 12]                                                   # 12 jumps to #1
        s = stability([(date(2024, 12, 30), w1), (date(2025, 1, 6), w2), (date(2025, 1, 13), w3)], top=30)
        jan = s["periods"]["Jan"]
        self.assertEqual(jan["weeks"], 2)
        self.assertEqual(jan["turnover_total"], 1)                    # 35 entered (29 -> 30 ... 30 left)
        self.assertEqual(jan["largest_top10"]["team"], 12)
        self.assertEqual((jan["largest_top10"]["from"], jan["largest_top10"]["to"]), (12, 1))
        self.assertEqual(s["periods"]["Dec"]["weeks"], 0)
        top = most_volatile(s["moves"], 2)
        self.assertEqual([m["team"] for m in top], [12, 35])           # 12: 11 places; 35: 35 -> 30 (5)

    def test_week_moves_skip_new_teams(self):
        self.assertEqual(week_moves([1, 2], [3, 2, 1]), [(2, 2, 2), (1, 1, 3)])


class StabilityCommandRevealTests(TestCase):
    """stability_power30 scores each reveal at its data cutoff, not the reveal date."""

    def test_reveal_scored_at_cutoff(self):
        import csv
        import os
        import tempfile
        from io import StringIO
        from unittest import mock

        from django.core.management import call_command

        from ncaa.tests.test_resume import build_league

        build_league(self)
        tmp = tempfile.mkdtemp()
        reveals = os.path.join(tmp, "r.csv")
        with open(reveals, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "reveal_date", "overall_seed", "team_id"])
            for s, t in enumerate(self.t[:4], start=1):
                w.writerow([2010, "2010-02-13", s, t.id])
        seen = []
        from ncaa.management.commands.backtest_power30 import Command as Backtest
        real = Backtest._inputs

        def spy(self_, season, as_of, fp, opt, **kw):
            seen.append(as_of)
            return real(self_, season, as_of, fp, opt, **kw)

        with mock.patch.object(Backtest, "_inputs", spy):
            call_command("stability_power30", out_dir=os.path.join(tmp, "out"), cache_dir=os.path.join(tmp, "c"),
                         seasons="2010", reveal_file=reveals, reveal_cutoff_file="", w0="0.3", pool_size=6,
                         sor_rank=2, bubble_rank=3, gv_rank=1, stdout=StringIO(), stderr=StringIO())
        self.assertIn(date(2010, 2, 12), seen)          # reveal date - 1
        self.assertNotIn(date(2010, 2, 13), seen)
