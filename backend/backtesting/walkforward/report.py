"""Markdown report for the N1 walk-forward (task 1b-3)."""

from __future__ import annotations

import math

from backtesting.walkforward.evaluate import FORECASTERS, MONTH_NAME, MONTHS

NAMES = {"model": "Model (as-of)", "home": "Home court only", "last": "Last season's rating",
         "proj": "Preseason projection (rebuilt 2026-04-29)", "flat": "Flat-prior ablation"}


def f(x, nd=3):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    if isinstance(x, float) and math.isinf(x):
        return "∞"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def criteria_md(c: dict) -> list[str]:
    L = ["| # | Criterion | Numbers | Result |", "|---|---|---|---|"]
    a = c["1"]
    L.append(f"| 1 | MAE beats last season by > 2·max(SE), ≥ 9 of 12 seasons; home court loses every season | "
             f"Δ {f(a['delta_mae_vs_last'])} (game SE {f(a['se_game'])}, block SE {f(a['se_block'])}, needs < {f(a['threshold'])}); "
             f"{a['season_wins']}/{a['of']} seasons; home court loses {a['home_season_losses']}/{a['of']} | "
             f"{'PASS' if a['pass'] else 'FAIL'} |")
    a = c["2"]
    L.append(f"| 2 | Brier beats last season pooled, ≥ 9 of 12 | Δ {f(a['delta_brier_vs_last'], 4)} (game SE "
             f"{f(a['se_game'], 4)}, block SE {f(a['se_block'], 4)}); {a['season_wins']}/{a['of']} | "
             f"{'PASS' if a['pass'] else 'FAIL'} |")
    a = c["3"]
    L.append(f"| 3 | Projection seasons: MAE beats projection by > 2 paired SE; Brier beats it | MAE Δ "
             f"{f(a['delta_mae_vs_proj'])} (needs < {f(a['threshold'])}); Brier Δ {f(a['delta_brier_vs_proj'], 4)}; "
             f"{a['n']} games; season wins MAE {a['season_wins_mae']}/6, Brier {a['season_wins_brier']}/6 | "
             f"{'PASS' if a['pass'] else 'FAIL'} |")
    a = c["4"]
    L.append(f"| 4 | Calibration: bins ≥ 500 games within ±3 pts | {a['bins_judged']} bins judged; worst gap "
             f"{f(a['worst_gap_pts'], 2)} pts | {'PASS' if a['pass'] else 'FAIL'} |")
    a = c["5"]
    L.append(f"| 5 | Totals: bias within ±1.0; MAE below constant in ≥ 9 of 12 | bias {f(a['bias'], 2)}; MAE "
             f"{f(a['mae'], 2)} vs constant {f(a['const_mae'], 2)}; {a['season_wins']}/{a['of']} | "
             f"{'PASS' if a['pass'] else 'FAIL'} |")
    L.append(f"| 6 | Closure | {c['6']['note']} | {'PASS' if c['6']['pass'] else 'FAIL'} |")
    if any(c[k].get("grid_edge") for k in "12345"):
        L.append("\nGrid edge: criteria that would pass are not a pass (pre-registration).")
    return L


def season_table(t: dict, seasons) -> list[str]:
    L = ["| Season | Games | Model MAE | RMSE | Bias | SU % | Brier | Log loss | Home MAE | Last MAE | Proj MAE | Flat MAE | "
         "Δ MAE vs last (SE) | Δ Brier vs last (SE) | Δ MAE vs proj (SE) | Totals MAE / const | Totals bias |",
         "|" + "---|" * 17]
    for r in t["per_season"]:
        if r["season"] not in seasons:
            continue
        m = r["model"]
        vl, vp = r["vs_last"], r["vs_proj"]
        L.append(
            f"| {r['season']} | {m['n']} | {f(m['mae'])} | {f(m['rmse'])} | {f(m['bias'], 2)} | {f(100 * m['su'], 1)} | "
            f"{f(m['brier'], 4)} | {f(m['logloss'], 4)} | {f(r['home'].get('mae'))} | {f(r['last'].get('mae'))} | "
            f"{f(r['proj'].get('mae'))} | {f(r['flat'].get('mae'))} | "
            f"{f(vl['d_mae']) + ' (' + f(vl['se_mae']) + ')' if vl else '—'} | "
            f"{f(vl['d_brier'], 4) + ' (' + f(vl['se_brier'], 4) + ')' if vl else '—'} | "
            f"{f(vp['d_mae']) + ' (' + f(vp['se_mae']) + ')' if vp else '—'} | "
            f"{f(r['totals']['mae'], 2)} / {f(r['totals']['const_mae'], 2)} | {f(r['totals']['bias'], 2)} |")
    return L


def pooled_table(t: dict) -> list[str]:
    p = t["pooled"]
    L = ["| Forecaster | Games | MAE | RMSE | Bias | SU % | Brier | Log loss |", "|---|---|---|---|---|---|---|---|"]
    for k in FORECASTERS:
        s = p[k]
        if not s.get("n"):
            continue
        scope = " (projection seasons only)" if k == "proj" else ""
        L.append(f"| {NAMES[k]}{scope} | {s['n']} | {f(s['mae'])} | {f(s['rmse'])} | {f(s['bias'], 2)} | "
                 f"{f(100 * s['su'], 1)} | {f(s['brier'], 4)} | {f(s['logloss'], 4)} |")
    L += ["", "| Model minus | Games | Δ MAE | game SE | block SE | season wins | Δ Brier | game SE | block SE | season wins |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for k in ("last", "home", "proj", "flat"):
        c = p[f"vs_{k}"]
        a, b = c["mae"], c["brier"]
        if not a.get("n"):
            continue
        L.append(f"| {NAMES[k]} | {a['n']} | {f(a['delta'])} | {f(a['se_game'])} | {f(a['se_block'])} | "
                 f"{a['season_wins']} | {f(b['delta'], 4)} | {f(b['se_game'], 4)} | {f(b['se_block'], 4)} | {b['season_wins']} |")
    tt = p["totals"]
    L += ["", f"Totals, pooled: model MAE {f(tt['mae'], 2)}, bias {f(tt['bias'], 2)}; constant MAE "
              f"{f(tt['const_mae'], 2)}, bias {f(tt['const_bias'], 2)} ({tt['n']} games)."]
    ps = p["proj_seasons"]
    L += ["", f"On the projection seasons' games the projection covers: model MAE {f(ps['model'].get('mae'))}, "
              f"projection MAE {f(ps['proj'].get('mae'))} ({ps['proj'].get('n')} games)."]
    return L


def month_table(t: dict) -> list[str]:
    L = ["| Month | Games | Model MAE | Home | Last | Proj (proj seasons) | Flat | Model Brier | Last Brier |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in t["by_month"]:
        L.append(f"| {r['month']} | {r['model']['n']} | {f(r['model']['mae'])} | {f(r['home']['mae'])} | "
                 f"{f(r['last']['mae'])} | {f(r['proj']['mae'])} | {f(r['flat']['mae'])} | {f(r['model']['brier'], 4)} | "
                 f"{f(r['last']['brier'], 4)} |")
    return L


def calib_table(t: dict) -> list[str]:
    L = ["| P(home win) | Games | Mean forecast | Observed | Gap (pts) |", "|---|---|---|---|---|"]
    for b in t["calibration"]:
        L.append(f"| {b['bin']} | {b['n']} | {f(b['mean_p'])} | {f(b['observed'])} | {f(b['gap_pts'], 2)} |")
    return L


def folds_table(choices: dict, sigmas: dict, seasons) -> list[str]:
    L = ["| Held out | Trained on | s | λ | Prior fade | HCA PRIOR_GAMES | Train MAE | σ model | σ home | σ last | σ proj | σ flat |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for y in seasons:
        c = choices[y]
        s = sigmas[y]
        L.append(f"| {y} | {'other 11 counted' if c.get('fold') == 'loso' else 'all 12 counted'} | {f(c['s'], 3)} | "
                 f"{f(c['lam'], 3)} | {f(c['fade'], 0)} | {f(c['pg'], 0)} | {f(c.get('train_mae'))} | "
                 f"{f(s['model'], 2)} | {f(s['home'], 2)} | {f(s['last'], 2)} | {f(s['proj'], 2)} | {f(s['flat'], 2)} |")
    return L


def hca_table(rows: list[dict]) -> list[str]:
    L = ["| Season | " + " | ".join(MONTH_NAME[m] for m in MONTHS) + " | Mean of days | Last day | Stored HCA | Prior (3 seasons) |",
         "|" + "---|" * (len(MONTHS) + 5)]
    for r in rows:
        L.append(f"| {r['season']} | " + " | ".join(f(r[MONTH_NAME[m]], 2) for m in MONTHS) +
                 f" | {f(r['season_mean_daily'], 2)} | {f(r['last_day'], 2)} | {f(r['stored_hca'], 2)} | {f(r['prior_hca'], 2)} |")
    return L
