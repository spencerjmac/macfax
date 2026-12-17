"""
cfb_backtest_l1: leave-one-season-out backtest of L1 v0 against CFBD's pregame Elo and the closing line.

    python manage.py cfb_backtest_l1 --out ~/macfax-runs/cfb-v0/backtest

Read-only on the database. Rules are in ~/macfax-runs/cfb-v0/v0-2_preregistration.md:
- eval games: completed FBS-vs-FBS, regular season week >= 10, conference title games, bowls and CFP;
- each eval game predicted from games dated (Eastern) before its date;
- constants chosen per held-out season on the other non-2020 seasons (pooled margin MAE); 2020 reported alone;
- Elo benchmark: pregame Elo on each game row, mapped to points in-fold; line: CFBD closing spread.
CFBD calls: 2013 games (prior seed) and /lines for each season, cached after the first run.
Writes report.json, report.md and preds.npz to --out.
"""

import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand

from cfb.ingest import parse_game
from cfb.l1 import GRID, build_season, deciles, grid_points, metrics, run_chain, win_prob
from cfb.models import CFBGame
from cfb.providers.cfbd import CFBDClient

SEASONS = list(range(2014, 2026))
EXCLUDED = 2020
PHASES = ("wk10", "title", "bowl", "cfp")


def load_games(cfbd: CFBDClient, with_benchmarks: bool = True, seasons=None) -> dict[int, list[dict]]:
    """Completed games by season (+ the 2013 seed). with_benchmarks=True (backtests) also reads CFBD's pregame Elo
    from the benchmark table; model code (ratings, projections) must pass False so no benchmark table is read.
    seasons: the seasons read from the database (default SEASONS, 2014-2025; CR-3c-2 adds 2026)."""
    by_season = defaultdict(list)
    related = ("home_team", "away_team", "cfbd_elo") if with_benchmarks else ("home_team", "away_team")
    qs = (CFBGame.objects.filter(season__in=seasons or SEASONS, completed=True, home_points__isnull=False,
                                 away_points__isnull=False)
          .select_related(*related))
    for g in qs:
        elo = getattr(g, "cfbd_elo", None) if with_benchmarks else None
        by_season[g.season].append({
            "espn_id": g.espn_id, "season": g.season, "week": g.week, "season_type": g.season_type,
            "home_id": g.home_team.espn_id, "away_id": g.away_team.espn_id,
            "home_level": g.home_level, "away_level": g.away_level, "is_neutral": g.is_neutral,
            "home_points": g.home_points, "away_points": g.away_points, "start_date": g.start_date,
            "is_conference_title": g.is_conference_title,
            **({"elo_h": elo.home_pregame_elo if elo else None, "elo_a": elo.away_pregame_elo if elo else None}
               if with_benchmarks else {}),
        })
    # 2013: prior seed only (not stored; raw CFBD response, cached)
    for row in cfbd.games(2013):
        p = parse_game(row)
        if p["completed"] and p["home_points"] is not None and p["away_points"] is not None \
                and "fbs" in (p["home_level"], p["away_level"]):
            p["is_conference_title"] = False
            if not with_benchmarks:
                p.pop("elo", None)
            by_season[2013].append(p)
    return by_season


def playoff_flags(cfbd: CFBDClient) -> set[int]:
    ids = set()
    for season in SEASONS:
        ids |= {int(r["id"]) for r in cfbd.games(season) if r.get("playoff")}
    return ids


def closing_spreads(cfbd: CFBDClient) -> dict[int, float]:
    """espn id -> home spread (negative = home favoured): 'consensus' when present, else the provider median."""
    out = {}
    for season in SEASONS:
        for row in cfbd.get("/lines", {"year": season, "seasonType": "both"}):
            lines = [ln for ln in row.get("lines") or [] if ln.get("spread") is not None]
            if not lines:
                continue
            consensus = [float(ln["spread"]) for ln in lines if (ln.get("provider") or "").lower() == "consensus"]
            out[int(row["id"])] = consensus[0] if consensus else float(np.median([float(ln["spread"]) for ln in lines]))
    return out


def is_eval(g: dict) -> bool:
    if g["home_level"] != "fbs" or g["away_level"] != "fbs":
        return False
    return (g["season_type"] == "regular" and (g["week"] >= 10 or g["is_conference_title"])) \
        or g["season_type"] == "postseason"


class Command(BaseCommand):
    help = "LOYO backtest of the CFB L1 v0 margin rating vs CFBD pregame Elo and the closing line."

    def add_arguments(self, parser):
        parser.add_argument("--out", required=True)
        parser.add_argument("--max-calls", type=int, default=20)
        parser.add_argument("--grid", default="", help='Override grid values, e.g. "kappa=0.7,0.85,1.0;lam=1,2,4"')

    def handle(self, *args, **o):
        out = Path(o["out"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        cfbd = CFBDClient(max_calls=o["max_calls"])
        t0 = time.time()
        games = load_games(cfbd)
        playoff = playoff_flags(cfbd)
        spreads = closing_spreads(cfbd)
        self.stdout.write(f"Loaded {sum(map(len, games.values()))} games; {len(spreads)} spreads; "
                          f"CFBD requests {cfbd.requests_made} (cache hits {cfbd.cache_hits})")

        seasons = [build_season(y, games[y], is_eval if y in SEASONS else None) for y in [2013] + SEASONS]
        ev = self._eval_table(seasons, playoff, spreads)
        n_by = {y: int((ev["season"] == y).sum()) for y in SEASONS}
        self.stdout.write(f"Eval games per season: {n_by}")

        for part in filter(None, o["grid"].split(";")):
            key, values = part.split("=")
            GRID[key.strip()] = [float(v) for v in values.split(",")]
        grid = grid_points()
        preds = np.zeros((len(grid), len(ev["season"])))
        hfa_final = np.zeros((len(grid), len(SEASONS)))
        fcs_final = np.zeros((len(grid), len(SEASONS)))
        for i, params in enumerate(grid):
            chain = run_chain(seasons, params)
            preds[i] = np.concatenate([chain[y]["pred"] for y in SEASONS])
            hfa_final[i] = [chain[y]["hfa"] for y in SEASONS]
            fcs_final[i] = [chain[y]["fcs"] for y in SEASONS]
            if i % 60 == 0:
                self.stdout.write(f"  grid {i + 1}/{len(grid)} ({time.time() - t0:.0f}s)")
        np.savez_compressed(out / "preds.npz", preds=preds, hfa_final=hfa_final, fcs_final=fcs_final,
                            **{k: v for k, v in ev.items() if v.dtype != object})

        report = self._evaluate(ev, preds, hfa_final, fcs_final, grid)
        np.savez_compressed(out / "eval_preds.npz", season=ev["season"], game=ev["game"], margin=ev["margin"],
                            phase=ev["phase"].astype(str), **self.arrays)
        (out / "report.json").write_text(json.dumps(report, indent=1, default=float))
        (out / "report.md").write_text(self._markdown(report))
        self.stdout.write(self._markdown(report))
        self.stdout.write(f"\nDone in {time.time() - t0:.0f}s. CFBD requests {cfbd.requests_made}. Report: {out}")

    # ── Eval table ───────────────────────────────────────────────────────────
    @staticmethod
    def _eval_table(seasons, playoff, spreads) -> dict:
        rows = []
        for s in seasons:
            if s.year not in SEASONS:
                continue
            for r in s.eval_rows:
                g = s.games[r]
                phase = ("title" if g["is_conference_title"] else
                         "cfp" if g["espn_id"] in playoff else
                         "bowl" if g["season_type"] == "postseason" else "wk10")
                rows.append((s.year, g["espn_id"], g["home_points"] - g["away_points"], phase,
                             (g["elo_h"] - g["elo_a"]) if g["elo_h"] is not None and g["elo_a"] is not None else np.nan,
                             0.0 if g["is_neutral"] else 1.0, spreads.get(g["espn_id"], np.nan)))
        cols = list(zip(*rows))
        return {"season": np.array(cols[0]), "game": np.array(cols[1], np.int64), "margin": np.array(cols[2], float),
                "phase": np.array(cols[3]), "elo_diff": np.array(cols[4], float), "home": np.array(cols[5]),
                "spread": np.array(cols[6], float)}

    # ── Folds and metrics ────────────────────────────────────────────────────
    def _evaluate(self, ev, preds, hfa_final, fcs_final, grid) -> dict:
        season, margin = ev["season"], ev["margin"]
        counted = [y for y in SEASONS if y != EXCLUDED]
        mae_by_combo_season = {y: np.abs(margin[season == y][None, :] - preds[:, season == y]).sum(axis=1)
                               for y in SEASONS}
        n_season = {y: int((season == y).sum()) for y in SEASONS}

        model_pred = np.zeros_like(margin)
        model_prob = np.zeros_like(margin)
        elo_pred = np.zeros_like(margin)
        elo_prob = np.zeros_like(margin)
        line_prob = np.full_like(margin, np.nan)
        folds = {}
        for y in SEASONS:
            train = [t for t in counted if t != y]
            tmask = np.isin(season, train)
            total = sum(mae_by_combo_season[t] for t in train) / sum(n_season[t] for t in train)
            best = int(np.argmin(total))
            sigma = float(np.std(margin[tmask] - preds[best, tmask]))
            m = season == y
            model_pred[m] = preds[best, m]
            model_prob[m] = win_prob(preds[best, m], sigma)
            # Elo mapped to points on the training seasons
            X = np.column_stack([ev["elo_diff"][tmask], ev["home"][tmask]])
            coef, *_ = np.linalg.lstsq(X, margin[tmask], rcond=None)
            sig_elo = float(np.std(margin[tmask] - X @ coef))
            elo_pred[m] = np.column_stack([ev["elo_diff"][m], ev["home"][m]]) @ coef
            elo_prob[m] = win_prob(elo_pred[m], sig_elo)
            lm = tmask & ~np.isnan(ev["spread"])
            sig_line = float(np.std(margin[lm] + ev["spread"][lm]))
            hm = m & ~np.isnan(ev["spread"])
            line_prob[hm] = win_prob(-ev["spread"][hm], sig_line)
            folds[y] = {"params": grid[best], "sigma": sigma, "hfa_final": float(hfa_final[best, SEASONS.index(y)]),
                        "fcs_level": float(fcs_final[best, SEASONS.index(y)]),
                        "train_mae": float(total[best]), "elo_coef": coef.tolist(), "elo_sigma": sig_elo,
                        "line_sigma": sig_line}
        elo_raw = 1.0 / (1.0 + 10 ** (-ev["elo_diff"] / 400.0))

        def block(mask) -> dict:
            lm = mask & ~np.isnan(ev["spread"])
            return {
                "model": metrics(model_pred[mask], margin[mask], model_prob[mask]),
                "elo": metrics(elo_pred[mask], margin[mask], elo_prob[mask]),
                "elo_raw_brier": float(np.mean((elo_raw[mask] - (margin[mask] > 0)) ** 2)),
                "line_subset": {"n": int(lm.sum()),
                                "model": metrics(model_pred[lm], margin[lm], model_prob[lm]),
                                "line": metrics(-ev["spread"][lm], margin[lm], line_prob[lm])},
            }

        won = (margin > 0).astype(float)

        def paired(mask, a_pred, a_prob, b_pred, b_prob) -> dict:
            d_ae = np.abs(margin[mask] - a_pred[mask]) - np.abs(margin[mask] - b_pred[mask])
            d_br = (a_prob[mask] - won[mask]) ** 2 - (b_prob[mask] - won[mask]) ** 2
            n = int(mask.sum())
            return {"n": n, "d_mae": float(d_ae.mean()), "se_mae": float(d_ae.std(ddof=1) / np.sqrt(n)),
                    "d_brier": float(d_br.mean()), "se_brier": float(d_br.std(ddof=1) / np.sqrt(n))}

        cm0 = np.isin(season, counted)
        lm0 = cm0 & ~np.isnan(ev["spread"])
        paired_stats = {"model_minus_elo": paired(cm0, model_pred, model_prob, elo_pred, elo_prob),
                        "model_minus_line": paired(lm0, model_pred, model_prob, -np.nan_to_num(ev["spread"]),
                                                   np.nan_to_num(line_prob))}
        self.arrays = {"model_pred": model_pred, "model_prob": model_prob, "elo_pred": elo_pred,
                       "elo_prob": elo_prob, "line_prob": line_prob}
        per_season = {y: block(season == y) for y in SEASONS}
        overall = block(np.isin(season, counted))
        with_2020 = block(np.isin(season, SEASONS))
        phases = {p: block(np.isin(season, counted) & (ev["phase"] == p)) for p in PHASES}
        cm = np.isin(season, counted)
        calib = {"equal_count": deciles(model_prob[cm], margin[cm], True),
                 "fixed_width": deciles(model_prob[cm], margin[cm], False)}
        elo_calib = deciles(elo_prob[cm], margin[cm], True)

        wins_mae = [y for y in counted if per_season[y]["model"]["mae"] < per_season[y]["elo"]["mae"]]
        wins_brier = [y for y in counted if per_season[y]["model"]["brier"] < per_season[y]["elo"]["brier"]]
        cal_ok = all(abs(r["gap"]) <= 0.05 for r in calib["equal_count"] if r["n"])
        bar = {
            "overall_mae": overall["model"]["mae"] < overall["elo"]["mae"],
            "overall_brier": overall["model"]["brier"] < overall["elo"]["brier"],
            "seasons_mae": f"{len(wins_mae)}/{len(counted)}", "seasons_mae_ok": len(wins_mae) >= 8,
            "seasons_brier": f"{len(wins_brier)}/{len(counted)}", "seasons_brier_ok": len(wins_brier) >= 8,
            "calibration_ok": cal_ok,
        }
        bar["pass"] = all(v for k, v in bar.items() if k.endswith("_ok") or k.startswith("overall"))

        # Full-sample constants (proposed, for approval): best pooled MAE over the 11 counted seasons
        total = sum(mae_by_combo_season[t] for t in counted) / sum(n_season[t] for t in counted)
        best = int(np.argmin(total))
        full_sigma = float(np.std(margin[cm] - preds[best, cm]))
        top = np.argsort(total)[:8]
        proposed = {"params": grid[best], "sigma": full_sigma, "pooled_mae": float(total[best]),
                    "hfa_final_by_season": dict(zip(SEASONS, hfa_final[best].round(2).tolist())),
                    "fcs_level_by_season": dict(zip(SEASONS, fcs_final[best].round(2).tolist())),
                    "next_best": [{"params": grid[i], "pooled_mae": float(total[i])} for i in top[1:]]}
        return {"bar": bar, "overall": overall, "with_2020": with_2020, "season_2020": per_season[EXCLUDED],
                "per_season": per_season, "phases": phases, "calibration": calib, "elo_calibration": elo_calib,
                "folds": folds, "proposed": proposed, "wins_mae": wins_mae, "wins_brier": wins_brier,
                "paired": paired_stats, "grid": {k: list(v) for k, v in GRID.items()}}

    # ── Markdown ─────────────────────────────────────────────────────────────
    @staticmethod
    def _markdown(r) -> str:
        L = ["# CFB L1 v0 backtest (LOYO, as-of)", ""]
        b = r["bar"]
        L += [f"**Bar: {'PASS' if b['pass'] else 'FAIL'}** — overall MAE {b['overall_mae']}, overall Brier "
              f"{b['overall_brier']}, seasons MAE {b['seasons_mae']}, seasons Brier {b['seasons_brier']}, "
              f"calibration {b['calibration_ok']}", ""]
        L += ["| Season | n | MAE model | MAE Elo | Brier model | Brier Elo | Brier Elo raw | SU model | SU Elo | "
              "line n | MAE line | MAE model (line games) | Brier line | σ | HFA | params |", "|" + "---|" * 16]

        def row(name, blk, f=None):
            m, e, ls = blk["model"], blk["elo"], blk["line_subset"]
            params = "" if f is None else "C{cap:g} λ{lam:g} κ{kappa:g} λf{lam_fcs:g}".format(**f["params"])
            return (f"| {name} | {m['n']} | {m['mae']:.2f} | {e['mae']:.2f} | {m['brier']:.4f} | {e['brier']:.4f} | "
                    f"{blk['elo_raw_brier']:.4f} | {m['su']:.3f} | {e['su']:.3f} | {ls['n']} | {ls['line']['mae']:.2f} | "
                    f"{ls['model']['mae']:.2f} | {ls['line']['brier']:.4f} | "
                    f"{'' if f is None else format(f['sigma'], '.2f')} | {'' if f is None else format(f['hfa_final'], '.2f')} | {params} |")

        for y, blk in r["per_season"].items():
            L.append(row(str(y) + (" (excluded)" if int(y) == EXCLUDED else ""), blk, r["folds"][y]))
        L.append(row("**Overall (11)**", r["overall"]))
        L.append(row("With 2020", r["with_2020"]))
        L += ["", "| Phase (11 seasons) | n | MAE model | MAE Elo | Brier model | Brier Elo | MAE line | MAE model (line games) |",
              "|---|---|---|---|---|---|---|---|"]
        for p, blk in r["phases"].items():
            L.append(f"| {p} | {blk['model']['n']} | {blk['model']['mae']:.2f} | {blk['elo']['mae']:.2f} | "
                     f"{blk['model']['brier']:.4f} | {blk['elo']['brier']:.4f} | {blk['line_subset']['line']['mae']:.2f} | "
                     f"{blk['line_subset']['model']['mae']:.2f} |")
        L += ["", "Calibration, equal-count deciles of P(home win), 11 seasons:", "",
              "| Decile | n | predicted | observed | gap |", "|---|---|---|---|---|"]
        for i, d in enumerate(r["calibration"]["equal_count"], 1):
            L.append(f"| {i} | {d['n']} | {d['pred']:.3f} | {d['obs']:.3f} | {d['gap']:+.3f} |")
        pm, pl = r["paired"]["model_minus_elo"], r["paired"]["model_minus_line"]
        L += ["", f"Paired, 11 seasons: model − Elo MAE {pm['d_mae']:+.3f} ± {pm['se_mae']:.3f}, Brier "
              f"{pm['d_brier']:+.4f} ± {pm['se_brier']:.4f}; model − line MAE {pl['d_mae']:+.3f} ± {pl['se_mae']:.3f}, "
              f"Brier {pl['d_brier']:+.4f} ± {pl['se_brier']:.4f} (± = 1 SE, per game)",
              f"Seasons model beats Elo: MAE {r['wins_mae']}; Brier {r['wins_brier']}", f"Grid: {r['grid']}"]
        p = r["proposed"]
        L += ["", f"Proposed constants (full sample, NOT committed): {p['params']}, σ {p['sigma']:.2f}, "
              f"pooled MAE {p['pooled_mae']:.3f}", f"HFA by season: {p['hfa_final_by_season']}",
              f"FCS level by season: {p['fcs_level_by_season']}"]
        return "\n".join(L) + "\n"
