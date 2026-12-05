"""
Power 30 backtest metrics (Task 6): how a model ordering compares with the committee. Pure functions.

`order` is a list of team ids, best first (every team the model ranks). Committee rows are dicts with
team_id, overall_seed and (seed lists) auto_bid, from ncaa/data/committee.

Selection Sunday, per season:
- Top-40: the committee's seeds 1-40 ordered by the model -> Spearman(overall seed, model position);
  seed lines ceil(seed / 4) vs ceil(model position / 4) -> MAE, exact %, within-1 %.
- All-68: Spearman over the whole field the same way.
- Selection: auto bids fixed; the model's top k non-auto-bid teams (k = at-large count) that are eligible
  for the tournament that season (ncaa/data/committee/ineligible.csv) -> hits, plus the misses both ways.
  Ineligible teams stay in every ordering metric.
February reveals: top-16 overlap, and for each committee team ceil(model overall rank / 4) vs its
committee line -> MAE.
"""

import math

from scipy.stats import spearmanr

TOP_N = 40
REVEAL_N = 16


def line(rank: int) -> int:
    return math.ceil(rank / 4)


def _ordered(order: list, team_ids) -> list:
    pos = {t: i for i, t in enumerate(order)}
    missing = [t for t in team_ids if t not in pos]
    if missing:
        raise ValueError(f"committee teams the model did not rank: {missing}")
    return sorted(team_ids, key=lambda t: pos[t])


def _spearman(seeds: dict, model_order: list) -> float:
    model_pos = {t: i for i, t in enumerate(model_order, start=1)}
    ids = sorted(seeds, key=seeds.get)
    return float(spearmanr([seeds[t] for t in ids], [model_pos[t] for t in ids]).statistic)


def selection_sunday_metrics(order: list, field: list, top_n: int = TOP_N, ineligible=frozenset()) -> dict:
    seeds = {int(r["team_id"]): int(r["overall_seed"]) for r in field}
    top = {t: s for t, s in seeds.items() if s <= top_n}
    top_order = _ordered(order, top)
    errs = [abs(line(top[t]) - line(i)) for i, t in enumerate(top_order, start=1)]

    auto = {int(r["team_id"]) for r in field if str(r["auto_bid"]) == "1"}
    at_large = set(seeds) - auto
    k = len(at_large)
    picks = [t for t in order if t not in auto and t not in ineligible][:k]
    return {
        "top40_spearman": _spearman(top, top_order),
        "line_mae": sum(errs) / len(errs),
        "line_exact": sum(e == 0 for e in errs) / len(errs),
        "line_within1": sum(e <= 1 for e in errs) / len(errs),
        "all68_spearman": _spearman(seeds, _ordered(order, seeds)),
        "k": k,
        "hits": len(set(picks) & at_large),
        "model_only": sorted(set(picks) - at_large, key=order.index),          # model in, committee out
        "committee_only": sorted(at_large - set(picks), key=seeds.get),        # committee in, model out
    }


def reveal_metrics(order: list, reveal: list, top_n: int = REVEAL_N) -> dict:
    seeds = {int(r["team_id"]): int(r["overall_seed"]) for r in reveal}
    _ordered(order, seeds)
    rank = {t: i for i, t in enumerate(order, start=1)}
    errs = [abs(line(rank[t]) - line(s)) for t, s in seeds.items()]
    return {"overlap": len(set(order[:top_n]) & set(seeds)), "n": len(seeds), "line_mae": sum(errs) / len(errs)}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def aggregate_selection(per_season: dict) -> dict:
    """Means of the per-season values (Spearman, line metrics); hits summed over seasons."""
    v = list(per_season.values())
    return {"seasons": len(v),
            "top40_spearman": mean(x["top40_spearman"] for x in v),
            "line_mae": mean(x["line_mae"] for x in v),
            "line_exact": mean(x["line_exact"] for x in v),
            "line_within1": mean(x["line_within1"] for x in v),
            "all68_spearman": mean(x["all68_spearman"] for x in v),
            "hits": sum(x["hits"] for x in v), "k": sum(x["k"] for x in v)}


def aggregate_reveals(per_season: dict) -> dict:
    v = list(per_season.values())
    return {"seasons": len(v), "overlap": sum(x["overlap"] for x in v), "n": sum(x["n"] for x in v),
            "line_mae": mean(x["line_mae"] for x in v)}


def head_to_head_counts(default: dict, baseline: dict) -> dict:
    """Seasons where `default` beats `baseline`: higher top-40 Spearman; lower line MAE. Ties counted apart."""
    out = {"spearman_wins": 0, "spearman_ties": 0, "mae_wins": 0, "mae_ties": 0, "seasons": 0}
    for y in sorted(set(default) & set(baseline)):
        d, b = default[y], baseline[y]
        out["seasons"] += 1
        ds, bs = round(d["top40_spearman"], 9), round(b["top40_spearman"], 9)
        out["spearman_wins"] += ds > bs
        out["spearman_ties"] += ds == bs
        dm, bm = round(d["line_mae"], 9), round(b["line_mae"], 9)
        out["mae_wins"] += dm < bm
        out["mae_ties"] += dm == bm
    return out
