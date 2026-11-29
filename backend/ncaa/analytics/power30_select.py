"""
Power 30 sequential selection with held-out checks (Task 7.4). Pure functions; the harness supplies
`evaluate(config)` -> {"ss": {season: selection metrics}, "rv": {season: reveal metrics}}.

Seasons:
- folds: NET-era seasons with a Selection Sunday and a February reveal (2019, 2021-2026);
- extra: reveal-only seasons that are always in training (2020).

Objectives (lower is better):
- training/full objective over seasons T: 0.5 mean(SS top-40 line MAE over T) + 0.5 mean(reveal line MAE
  over T + extra);
- a season's objective: mean of its SS and reveal line MAE; held-out objective = mean over held-out seasons.

Pipeline (each step starts from the config adopted so far):
1. margin cap C: leave-one-season-out over `caps` (each fold picks C by training objective, ties -> lower C).
   Adopted only if the pooled held-out objective beats fixed C = base_cap by >= margin; the adopted value is
   the full-sample choice. Otherwise C = base_cap.
2. one re-check of résumé weights, then H2H tau, then pool P: the best challenger by full objective is adopted
   only if it beats the current config by >= margin (ties keep current).
3. résumé/power weight w: leave-one-season-out over `ws` (ties -> nearest the current w, then lower w);
   the blend is adopted only if its pooled held-out objective beats the current config at w = 1 (résumé
   alone) by >= margin; the adopted w is the full-sample choice.

nested() reruns the whole pipeline on each fold's training seasons (inner leave-one-season-out inside steps 1
and 3) and scores the resulting config on the held-out season: these are the held-out numbers for claims.
"""

from dataclasses import dataclass, field, replace
from statistics import mean

from ncaa.analytics.power30_loso import TIE_EPS, objective

EPS = 1e-9


@dataclass(frozen=True)
class Config:
    w: float = 1.0
    weights: tuple = (0.35, 0.30, 0.35)   # SOR, WAB, GV
    tau: float = 0.0
    pool: int = 100
    cap: float = 15.0

    def label(self) -> str:
        sw = "/".join(f"{x:.3g}" for x in self.weights)
        return f"w {self.w:g} · {sw} · τ {self.tau:g} · P {self.pool} · C {self.cap:g}"


@dataclass(frozen=True)
class Spec:
    caps: tuple = (15.0, 20.0, 25.0, 30.0, 40.0, 1000.0)
    base_cap: float = 15.0
    weight_sets: tuple = (("current", (0.35, 0.30, 0.35)), ("equal", (1 / 3, 1 / 3, 1 / 3)),
                          ("WAB-heavy", (0.30, 0.40, 0.30)))
    taus: tuple = (0.0, 0.15, 0.30, 0.45)
    pools: tuple = (75, 100, 150)
    ws: tuple = tuple(round(0.40 + 0.05 * i, 2) for i in range(13))
    margin: float = 0.05


@dataclass
class Tables:
    """Objective helpers over evaluate(); memoizes nothing itself (the harness's evaluate does)."""
    evaluate: object
    extra: list = field(default_factory=list)

    def ss(self, cfg, y):
        return self.evaluate(cfg)["ss"][y]["line_mae"]

    def rv(self, cfg, y):
        return self.evaluate(cfg)["rv"][y]["line_mae"]

    def season(self, cfg, y):
        return 0.5 * self.ss(cfg, y) + 0.5 * self.rv(cfg, y)

    def full(self, cfg, seasons):
        return objective([self.ss(cfg, y) for y in seasons], [self.rv(cfg, y) for y in list(seasons) + self.extra])

    def held(self, cfg, seasons):
        return mean(self.season(cfg, y) for y in seasons)


def _pick(cands, score, tie):
    return min(cands, key=lambda c: (round(score(c) / TIE_EPS), tie(c)))


def loso_pick(tb: Tables, cands, folds, tie) -> list:
    """Each fold: the candidate with the lowest training objective on the other folds (+ extra reveals)."""
    if len(folds) < 2:
        raise ValueError("leave-one-season-out needs at least two folds")
    rows = []
    for y in folds:
        train = [f for f in folds if f != y]
        c = _pick(cands, lambda c: tb.full(c, train), tie)
        rows.append({"season": y, "cfg": c, "train": tb.full(c, train), "held": tb.season(c, y)})
    return rows


def step_cap(tb, cur, folds, spec):
    cands = [replace(cur, cap=float(c)) for c in spec.caps]
    tie = lambda c: c.cap  # noqa: E731
    rows = loso_pick(tb, cands, folds, tie)
    held = mean(r["held"] for r in rows)
    fixed = replace(cur, cap=float(spec.base_cap))
    fixed_held = tb.held(fixed, folds)
    adopted = fixed_held - held >= spec.margin - EPS
    chosen = _pick(cands, lambda c: tb.full(c, folds), tie) if adopted else fixed
    return chosen, {"cands": cands, "rows": rows, "held": held, "fixed": fixed, "fixed_held": fixed_held,
                    "adopted": adopted, "chosen": chosen}


def step_alternatives(tb, cur, alts, folds, margin):
    """Best challenger (first listed on ties) adopted only if it beats `cur` by >= margin on full objective."""
    alts = [a for a in alts if a != cur]
    if not alts:
        return cur, {"cands": [cur], "best": None, "gap": 0.0, "adopted": False, "chosen": cur, "held_rows": []}
    order = {a: i for i, a in enumerate(alts)}
    best = _pick(alts, lambda c: tb.full(c, folds), lambda c: order[c])
    gap = tb.full(cur, folds) - tb.full(best, folds)
    adopted = gap >= margin - EPS
    chosen = best if adopted else cur
    # held-out view of the same rule: apply it on each fold's training seasons, score the held-out season
    held_rows = []
    if len(folds) >= 2:
        for y in folds:
            train = [f for f in folds if f != y]
            b = _pick(alts, lambda c: tb.full(c, train), lambda c: order[c])
            pick = b if tb.full(cur, train) - tb.full(b, train) >= margin - EPS else cur
            held_rows.append({"season": y, "cfg": pick, "held": tb.season(pick, y)})
    return chosen, {"cands": [cur] + alts, "best": best, "gap": gap, "adopted": adopted, "chosen": chosen,
                    "held_rows": held_rows}


def step_w(tb, cur, folds, spec):
    base = replace(cur, w=1.0)
    cands = [replace(cur, w=float(w)) for w in spec.ws]
    tie = lambda c: (abs(c.w - cur.w), c.w)  # noqa: E731
    rows = loso_pick(tb, cands, folds, tie)
    held = mean(r["held"] for r in rows)
    alone_held = tb.held(base, folds)
    adopted = alone_held - held >= spec.margin - EPS
    chosen = _pick(cands, lambda c: tb.full(c, folds), tie) if adopted else base
    return chosen, {"cands": cands, "rows": rows, "held": held, "alone": base, "alone_held": alone_held,
                    "adopted": adopted, "chosen": chosen}


def recheck(tb, cur, folds, spec):
    steps = []
    weight_alts = [replace(cur, weights=tuple(ws)) for _, ws in spec.weight_sets]
    cur, info = step_alternatives(tb, cur, weight_alts, folds, spec.margin)
    steps.append(("weights", info))
    tau_alts = [replace(cur, tau=float(t)) for t in spec.taus]
    cur, info = step_alternatives(tb, cur, tau_alts, folds, spec.margin)
    steps.append(("tau", info))
    pool_alts = [replace(cur, pool=int(p)) for p in spec.pools]
    cur, info = step_alternatives(tb, cur, pool_alts, folds, spec.margin)
    steps.append(("pool", info))
    return cur, steps


def pipeline(tb, start, folds, spec):
    c1, s1 = step_cap(tb, start, folds, spec)
    c2, s2 = recheck(tb, c1, folds, spec)
    c3, s3 = step_w(tb, c2, folds, spec)
    return c3, {"cap": s1, "recheck": s2, "w": s3}


def nested(tb, start, folds, spec):
    """Rerun pipeline() on each fold's training seasons; score its config on the held-out season."""
    if len(folds) < 3:
        raise ValueError("nested leave-one-season-out needs at least three folds")
    rows = []
    for y in folds:
        train = [f for f in folds if f != y]
        cfg, trace = pipeline(tb, start, train, spec)
        rows.append({"season": y, "cfg": cfg, "held": tb.season(cfg, y), "trace": trace})
    return rows
