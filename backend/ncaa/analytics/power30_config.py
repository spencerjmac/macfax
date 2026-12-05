"""
Power 30 v1 production constants (approved 2026-11-30, Task 10a).

Evidence (NET-era backtests, local runs; see ncaa/data/committee/README.md for the fixtures):
- f678d9a backtest_power30 --select: margin cap C uncapped chosen by leave-one-season-out in every fold
  (held-out objective 0.642 vs 0.754 at C = 15); re-check kept weights 0.35/0.30/0.35, tau 0, P 100; the w
  sweep kept power weight 0; nested held-out pass bar: beats AdjEM 7/7 and WAB 7/7 seasons, NET on seed-line
  MAE 5/7 and top-40 rho 7/7.
- 9983c95 stability_power30: the early-season ramp did not improve stability, so there is no ramp; the QA
  thresholds below were set from that report.

Power 30 score = résumé pillar = 0.35 z(SOR) + 0.30 z(WAB) + 0.35 z(GV), z-scored on the pool. No power
blend, no head-to-head adjustment (the season series against neighbours is stored for display only).
"""

from datetime import date

from ncaa.analytics.resume import BUBBLE_RANK, BUBBLE_RANK_2027, default_bubble_rank

VERSION = "v1"
COMMITS = ("f678d9a", "9983c95")

SOR_WEIGHT = 0.35
WAB_WEIGHT = 0.30
GV_WEIGHT = 0.35
POWER_WEIGHT = 0.0          # composite = (1 - POWER_WEIGHT) * résumé + POWER_WEIGHT * power
RESUME_WEIGHT = 1.0 - POWER_WEIGHT
TAU = 0.0                   # no head-to-head adjustment
POOL_SIZE = 100
MARGIN_CAP = None           # uncapped game value
SOR_RANK = 25               # SOR benchmark: as-of AdjEM rank
GV_RANK = 5                 # game value benchmark
BUBBLE_THROUGH_2026 = BUBBLE_RANK          # 61
BUBBLE_FROM_2027 = BUBBLE_RANK_2027        # 70

# QA alerts (never block a run); before Dec 1 a run only records them as informational
QA_TOP = 30
QA_TOP_SMALL = 10
QA_MEDIAN_DELTA_DEC_JAN = 4     # median |Δrank| in the top 30 above this -> alert (Nov-Jan dates)
QA_MEDIAN_DELTA_FEB_MAR = 3     # ... (Feb onward)
QA_TURNOVER = 8                 # top-30 entries above this -> alert
QA_TOP10_MOVE = 15              # any move of this many places into or out of the top 10 -> alert

NEIGHBOR_TOP = 40               # season series stored against rank +/- 1 for teams in the top 40


def bubble_rank(season_year: int) -> int:
    return default_bubble_rank(season_year)


def qa_applies(as_of) -> bool:
    """QA alerts apply to as-of dates on or after Dec 1 of the season (through the following spring)."""
    return as_of.month == 12 or as_of.month <= 6


def median_delta_limit(as_of: date) -> int:
    return QA_MEDIAN_DELTA_FEB_MAR if as_of.month in (2, 3, 4) else QA_MEDIAN_DELTA_DEC_JAN
