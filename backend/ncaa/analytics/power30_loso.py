"""
Power 30 leave-one-season-out weight selection (Task 7.1). Pure functions over per-season metrics.

Each fold is one season: its Selection Sunday (top-40 seed-line MAE) and its February reveal (line MAE).
A fold's objective is the mean of the two. Training objective over a set of seasons:

    0.5 * mean(Selection Sunday line MAE) + 0.5 * mean(reveal line MAE)

where the reveal mean also covers `always_train_reveals` (seasons with a reveal but no tournament, 2020).
For each held-out season the candidate with the lowest training objective on the other folds is chosen.
Ties (to 1e-12) go to the candidate whose w is nearest `tie_ref`, then to the lower w. The held-out
season's metrics never enter its own selection.
"""

from statistics import mean

TIE_EPS = 1e-12


def objective(ss_mae, rv_mae) -> float:
    ss_mae, rv_mae = list(ss_mae), list(rv_mae)
    if ss_mae and rv_mae:
        return 0.5 * mean(ss_mae) + 0.5 * mean(rv_mae)
    if ss_mae or rv_mae:
        return mean(ss_mae or rv_mae)
    raise ValueError("objective over no seasons")


def fold_objective(ss: dict, rv: dict, year: int) -> float:
    return objective([ss[year]], [rv[year]])


def choose(candidates, scores: dict, tie_ref: float):
    """candidates: [(name, w)]; scores: {name: objective}. Lowest score; ties -> |w - tie_ref|, then w."""
    return min(candidates, key=lambda c: (round(scores[c[0]] / TIE_EPS) * TIE_EPS, abs(c[1] - tie_ref), c[1]))


def loso(ss: dict, rv: dict, candidates, folds, always_train_reveals=(), tie_ref: float = 0.60) -> list:
    """ss/rv: {candidate name: {season: line MAE}}. One row per held-out fold."""
    folds = sorted(folds)
    if len(folds) < 2:
        raise ValueError("leave-one-season-out needs at least two folds")
    out = []
    for y in folds:
        train = [f for f in folds if f != y]
        train_rv = train + [f for f in always_train_reveals if f not in folds]
        scores = {name: objective([ss[name][t] for t in train], [rv[name][t] for t in train_rv])
                  for name, _ in candidates}
        name, w = choose(candidates, scores, tie_ref)
        out.append({"season": y, "chosen": name, "w": w, "train_objective": scores[name],
                    "held_ss_mae": ss[name][y], "held_rv_mae": rv[name][y],
                    "held_objective": fold_objective(ss[name], rv[name], y)})
    return out
