"""
Macfax Player Market Value — committed constants (Phase 6 Stage 2, 2026-07-17).

HUMAN-REVIEWED CONSTANTS — operator gate cleared on the Stage 1 derivation
(`manage.py derive_market_value`); do not auto-update. House doctrine applies:
"constants that feed a chain get sanity bounds at birth" — the derivation
command carries a plausibility guard (its logistic k must land in [0.01, 0.5];
the first fit attempt diverged to k=1.12 and was refused, which is why the
guard exists).

Chain: BPR → marginal EM → marginal wins → dollars. Valuation basis is
current-season ACTUALS.
"""

from __future__ import annotations

import hashlib

# ── Wins per EM (operator decision D1) ────────────────────────────────────────
# Convention B, logistic at league center, FLAT for all players:
#   P(win) = σ(0.1343·ΔEM + 0.544·home), fit on 28,259 D1-vs-D1 game results
#   2022-2026 → marginal wins per EM point on a 30-game league-average
#   schedule = 30·k/4 = 1.007.
# Convention A (schedule-blind OLS, slope 0.400 wins/30) REJECTED: schedule
# residuals are material (power-conference −2.45 wins/30, mid-major +0.68) —
# a comparative product must not price a player by who their conference makes
# them play. Same principle as the Phase 3 D1 demeaning ruling.
WINS_PER_EM_NCAA: float = 1.007

# ── Market-value chain slopes (2026-11-26 recalibration) ─────────────────────
# EM per (minutes share × BPR above replacement), per side. The chain used the team-projection
# slopes (SLOPE_OFF 0.73 / SLOPE_DEF 0.66), which are fit to forecast NEXT season from last
# season's ratings and so carry forecasting shrinkage. Against the SAME season's results they
# under-credit both sides: 2025-26 team sums of offensive / defensive marginal wins vs
# 1.007·(GP/30)·(AdjO − D1 mean) / (D1 mean − AdjD) had slopes 0.701 / 0.614. With 1.0 / 1.0 the
# closure slopes are 0.960 / 0.930 (r 0.980 / 0.965), stable on random halves of teams.
# Projection slopes are untouched (team_projection/constants.py).
MV_SLOPE_OFF: float = 1.0
MV_SLOPE_DEF: float = 1.0

# ── Replacement level, ACTUALS side (operator decision D3) ────────────────────
# Minutes-weighted mean obpr/dbpr of D-I players outside their team's top-8
# actual-minutes rotation (rank>8 by mpg), pooled 2024-25 + 2025-26 (the seasons
# with real substitutions), N=1458. Re-derived 2026-12-03 on MPR whose box prior
# rates are per 100 box-score possessions (d1_games.overlay_d1_box), centered on
# each season's minutes-weighted D-I mean (was −1.724 / −0.487 with stint-possession
# box rates, 2026-11-29). LOYO closure slopes 0.945 (2024-25) / 1.041 (2025-26).
# NOT the projection-side REPLACEMENT_FILL constants (+0.255/+0.316): those
# are shrunk toward the mean by the projection pipeline; actuals are not.
REPLACEMENT_ACTUALS_OBPR: float = -1.666
REPLACEMENT_ACTUALS_DBPR: float = -0.379

# ── Dollar anchor (operator decision D2 — tightened range) ────────────────────
# 2026-27 school rev-share cap, public reporting.
CAP_2026_27: float = 21_300_000.0
# MBB pool share 17-23% of cap. Public anchors bracketing the range:
#   - Texas Tech publicly projected ~17-18% of its full rev-share pool to
#     men's basketball.
#   - Missouri MBB credited with 23.2% of department revenue / 23.3% of
#     payments to its NIL entity.
# Corroborating: power schools with FBS football expected to direct ~75% to
# football, leaving ≈$4M for MBB — inside this pool range.
# (Supersedes Stage 1's provisional 15-25%.)
MBB_SHARE_LOW: float = 0.17
MBB_SHARE_HIGH: float = 0.23
MBB_POOL_LOW: float = CAP_2026_27 * MBB_SHARE_LOW    # $3.621M
MBB_POOL_HIGH: float = CAP_2026_27 * MBB_SHARE_HIGH  # $4.899M

# ── $/marginal-win ────────────────────────────────────────────────────────────
# pool ÷ median power-conference roster's total positive marginal wins.
# Median = 26.16 (n=158 power team-seasons, 2024-25 + 2025-26 actuals, centered MPR with box-score
# possession box rates, the replacement level above; was 27.57 with stint-possession box rates,
# 2026-11-29). 2025-26 D1 total positive value (low anchor) $653M; LOYO (constants from 2024-25 only)
# $680M.
MEDIAN_POWER_ROSTER_MWINS: float = 26.16
DOLLARS_PER_WIN_LOW: float = MBB_POOL_LOW / MEDIAN_POWER_ROSTER_MWINS    # ≈ $138.4k
DOLLARS_PER_WIN_HIGH: float = MBB_POOL_HIGH / MEDIAN_POWER_ROSTER_MWINS  # ≈ $187.3k

# ── Anchor B — DECLINED (operator decision D4, preserved verbatim) ────────────
# Third-party NIL multiplier: no defensible public multiplier exists (On3
# figures are model estimates, not payments; CSC-cleared deals are a
# non-representative fraction of the market). Documented decline per the
# Phase 3 D3 pattern; revisit only if a sourced multiplier appears.

METHODOLOGY_VERSION: str = "1.1-pending-signoff"  # 1.1: own chain slopes 1.0/1.0, re-derived median


def constants_hash() -> str:
    """Provenance hash of the committed constant set (stored per value row)."""
    blob = repr(sorted({
        "WINS_PER_EM_NCAA": WINS_PER_EM_NCAA,
        "MV_SLOPE_OFF": MV_SLOPE_OFF,
        "MV_SLOPE_DEF": MV_SLOPE_DEF,
        "REPLACEMENT_ACTUALS_OBPR": REPLACEMENT_ACTUALS_OBPR,
        "REPLACEMENT_ACTUALS_DBPR": REPLACEMENT_ACTUALS_DBPR,
        "CAP_2026_27": CAP_2026_27,
        "MBB_SHARE_LOW": MBB_SHARE_LOW,
        "MBB_SHARE_HIGH": MBB_SHARE_HIGH,
        "MEDIAN_POWER_ROSTER_MWINS": MEDIAN_POWER_ROSTER_MWINS,
    }.items()))
    return hashlib.md5(blob.encode()).hexdigest()[:12]
