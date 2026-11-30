"""
Power 30 stability (Task 8): ncaa.analytics.power30_stability.

Invariants pinned here:
- Ramp power weight = w0 * max(0, 1 - (date - Dec 1)/(reveal - Dec 1)): w0 on Dec 1, 0 on/after the reveal.
- Weekly dates: Mondays from the first Monday of December before Selection Sunday, then Selection Sunday.
- A week belongs to the period of its later date; |Δrank| over the current top N; turnover = entries.
- Largest top-10 move and volatile team-weeks consider teams in the top of either week.
"""
from datetime import date

from django.test import SimpleTestCase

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
