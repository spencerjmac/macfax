"""
N1 P2a: size of the per-date correction and the team-rating shift (the comparison tables and the bar are those of
backtesting.p2a0.bars, N1_P2a_natavg.md uses the P2a0 bar).
"""

from __future__ import annotations

from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.p2a import run as p2
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, solve


def a_equals_asof() -> dict:
    """Variant (a) at E = D-1 against the 1b-3 as-of average of day D (SeasonCtx.natavg): max |diff| per season."""
    out = {}
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        base, arr = p2.AVG[(y, "a")]
        e = np.array([int(day) - 1 for day in c.days])
        got = np.where(e - base >= 0, arr[np.clip(e - base, 0, len(arr) - 1)], np.nan)
        ok = ~np.isnan(got) & (e >= base)
        out[y] = float(np.max(np.abs(got[ok] - c.natavg[ok, 0]))) if ok.any() else None
    return out


def correction(variant: str) -> list[dict]:
    """Per season: mean A_ref / A(E) over the rows used at each month's forecast days, and A(E) at the first and last
    game day."""
    rows = []
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        d = c.d
        base, arr = p2.AVG[(y, variant)]
        months = np.array([date.fromordinal(int(dd)).month for dd in c.days])
        per_day = np.zeros(len(c.days))
        for i, day in enumerate(c.days):
            n = int(np.searchsorted(d.date, int(day) - 1, side="right"))
            per_day[i] = float(np.mean(c.natavg[i, 0] / arr[d.date[:n] - base])) if n else 1.0
        row = {"season": y, "first_day_avg": float(arr[int(c.days[0]) - 1 - base] if int(c.days[0]) - 1 >= base else arr[0]),
               "last_day_avg": float(arr[int(c.days[-1]) - 1 - base]),
               "ref_first": float(c.natavg[0, 0]), "ref_last": float(c.natavg[-1, 0])}
        for mo in we.MONTHS:
            k = months == mo
            row[we.MONTH_NAME[mo]] = float(per_day[k].mean()) if k.any() else None
        rows.append(row)
    return rows


def rating_shift(runner, variant: str) -> list[dict]:
    """VN - V at the last forecast day of each season."""
    rows = []
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        d = c.d
        i = len(c.days) - 1
        cutoff = date.fromordinal(int(c.days[i]) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        base_arr = p2.AVG[(y, variant)]
        extra = pr.spec_inputs(y, p2.LIVE_V)
        kw = dict(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0], shrink_ceiling=wr.SHRINK_BASE[1],
                  shrink_decay=wr.SHRINK_BASE[2], recency_lambda=pr.LAM, prior_decay_games=pr.FADE_LIVE, **extra)
        sv = solve(d, cutoff, SolveInputs(**kw))
        sx = solve(d, cutoff, SolveInputs(date_avg=base_arr[1], date_avg_base=base_arr[0], **kw))
        played = (sv.games > 0) & (sx.games > 0)
        dem = (sx.aor - sx.adr) - (sv.aor - sv.adr)
        do = sx.aor - sv.aor
        rows.append({"season": y, "day": str(cutoff), "teams": int(played.sum()),
                     "mean_abs_d_em": float(np.abs(dem[played]).mean()), "max_abs_d_em": float(np.abs(dem[played]).max()),
                     "mean_abs_d_adjo": float(np.abs(do[played]).mean()), "mean_d_adjo": float(do[played].mean())})
    return rows
