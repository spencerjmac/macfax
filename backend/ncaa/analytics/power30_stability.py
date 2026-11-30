"""
Power 30 week-to-week stability (Task 8). Pure functions over weekly orderings.

An ordering is a list of team ids, best first. A week pairs two consecutive as-of dates (previous, current);
the week belongs to the period of the current date: December, January, or February-March.

- Ramp (experiment 6): power weight = w0 * max(0, 1 - (date - Dec 1) / (reveal date - Dec 1)), so the
  composite is (1 - power weight) * résumé + power weight * power. It is 0 on and after the reveal date.
- |Δrank| sample: teams in the current week's top `top` whose previous rank exists; median per period.
- Turnover: teams in the current top `top` that were not in the previous one (= teams that left).
- Largest top-10 move: the biggest |Δrank| among teams in the top 10 of either week.
- Volatile team-weeks: the biggest |Δrank| among teams in the top `top` of either week.
"""

from datetime import date, timedelta
from statistics import mean, median

PERIODS = ("Dec", "Jan", "Feb–Mar")


def ramp_power_weight(d: date, dec1: date, reveal: date, w0: float) -> float:
    if w0 == 0:
        return 0.0
    span = (reveal - dec1).days
    if span <= 0:
        raise ValueError("reveal date must be after Dec 1")
    return w0 * max(0.0, 1.0 - (d - dec1).days / span)


def weekly_dates(season_year: int, selection_sunday: date) -> list:
    """Every Monday from the first Monday of December (season_year - 1) before Selection Sunday, then SS."""
    d = date(season_year - 1, 12, 1)
    d += timedelta(days=(7 - d.weekday()) % 7)
    out = []
    while d < selection_sunday:
        out.append(d)
        d += timedelta(days=7)
    return out + [selection_sunday]


def period(d: date) -> str:
    return "Dec" if d.month == 12 else "Jan" if d.month == 1 else "Feb–Mar"


def _ranks(order):
    return {t: i for i, t in enumerate(order, start=1)}


def week_moves(prev_order, cur_order):
    """[(team, prev_rank, cur_rank)] for teams ranked in both weeks."""
    p, c = _ranks(prev_order), _ranks(cur_order)
    return [(t, p[t], c[t]) for t in cur_order if t in p]


def stability(series, top: int = 30, top_small: int = 10) -> dict:
    """series: [(date, order)] in date order. Returns per-period summaries and every team-week move."""
    per = {k: {"deltas": [], "turnover": [], "weeks": 0, "largest": None} for k in PERIODS}
    moves = []
    for (d0, o0), (d1, o1) in zip(series, series[1:]):
        k = period(d1)
        p, c = _ranks(o0), _ranks(o1)
        top_prev, top_cur = set(o0[:top]), set(o1[:top])
        per[k]["weeks"] += 1
        per[k]["turnover"].append(len(top_cur - top_prev))
        per[k]["deltas"] += [abs(c[t] - p[t]) for t in o1[:top] if t in p]
        for t in top_prev | top_cur:
            if t not in p or t not in c:
                continue
            mv = {"team": t, "prev_date": d0, "date": d1, "from": p[t], "to": c[t], "delta": abs(c[t] - p[t])}
            moves.append(mv)
            if (p[t] <= top_small or c[t] <= top_small) and (
                    per[k]["largest"] is None or mv["delta"] > per[k]["largest"]["delta"]):
                per[k]["largest"] = mv
    out = {}
    for k, v in per.items():
        out[k] = {"weeks": v["weeks"], "median_delta": median(v["deltas"]) if v["deltas"] else None,
                  "mean_delta": mean(v["deltas"]) if v["deltas"] else None,
                  "turnover_mean": mean(v["turnover"]) if v["turnover"] else None,
                  "turnover_max": max(v["turnover"]) if v["turnover"] else None,
                  "turnover_total": sum(v["turnover"]), "largest_top10": v["largest"], "n": len(v["deltas"])}
    return {"periods": out, "moves": moves}


def most_volatile(moves, n: int = 5) -> list:
    """Biggest |Δrank| team-weeks; ties go to the better best rank, then the earlier date."""
    return sorted(moves, key=lambda m: (-m["delta"], min(m["from"], m["to"]), m["date"]))[:n]
