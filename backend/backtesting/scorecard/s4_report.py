"""S4 reports. See s4.py."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from backtesting.scorecard import s4

LABEL = {"adj": "Adjusted Net (re-centred engine)", "prod": "Adjusted Net (prod engine, un-centred)",
         "raw": "Raw net rating", "last": "Last season's rating", "home": "Home court only (total: league average)",
         "elo": "538 Elo (margin = diff/28)", "elof": "538 Elo frozen at our weekly cutoff",
         "elofit": "538 Elo, margin scale fitted"}


def _j(o):
    if isinstance(o, dict):
        return {str(k): _j(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_j(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not math.isfinite(float(o)) else round(float(o), 6)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def f(v, d=3):
    return "—" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v:.{d}f}"


def sg(v, d=3):
    return "—" if v is None or not math.isfinite(v) else f"{v:+.{d}f}"


def _table(res: dict, keys: list[str]) -> list[str]:
    out = ["| Forecaster | Games | Margin MAE | RMSE | Bias | SU % | Brier | Log loss | Total MAE | Total bias |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for k in keys:
        s = res["forecasters"][k]
        br = f(s["brier"], 4)
        ll = f(s["logloss"], 4)
        if "brier_native" in s:
            br += f" ({f(s['brier_native'], 4)} 538's own)"
            ll += f" ({f(s['logloss_native'], 4)})"
        out.append(f"| {LABEL[k]} | {s['n']} | {f(s['mae'])} | {f(s['rmse'])} | {sg(s['bias'], 2)} | "
                   f"{100 * s['su']:.1f} | {br} | {ll} | {f(s.get('total_mae'))} | {sg(s.get('total_bias'), 2) if 'total_bias' in s else '—'} |")
    return out


def _paired_table(res: dict, keys: list[str]) -> list[str]:
    out = ["| Adjusted Net (re-centred) minus | Games | Δ margin MAE (game SE, block SE) | Seasons better | "
           "Δ Brier (game SE, block SE) | Seasons better | Δ total MAE (block SE) | Seasons better |",
           "|---|---|---|---|---|---|---|---|"]
    for k in keys:
        p = res["paired"][k]
        m, b, t = p["mae"], p["brier"], p["total_mae"]
        tt = "—" if not t else f"{sg(t['delta'])} ({f(t['se_block'])})"
        tw = "—" if not t else f"{t['season_wins']}/{t['of']}"
        out.append(f"| {LABEL[k]} | {m['n']} | {sg(m['delta'])} ({f(m['se_game'])}, {f(m['se_block'])}) | "
                   f"{m['season_wins']}/{m['of']} | {sg(b['delta'], 4)} ({f(b['se_game'], 4)}, {f(b['se_block'], 4)}) | "
                   f"{b['season_wins']}/{b['of']} | {tt} | {tw} |")
    return out


def md_matchup(mu: dict, meta: dict) -> str:
    c = mu["centring"]
    j = meta["elo_join"]
    out = ["# S4 (1): NBA Adjusted Net and the matchup forecast, walk-forward 2005–2026", "",
           f"Run {meta['started_utc']} at {meta['commit']}, local DB, read-only session. Same games and method as the "
           "2026-11-28 centring follow-up (`evidence/B1/followup_notes.md`): counted regular-season games, a snapshot "
           "21 days after opening night then weekly, ratings from games before the cutoff, next 7 days predicted "
           "through `api.matchup_engine.forecast_game` (the function the NBA matchup view calls), HCA = previous "
           "season's mean home margin (2005: the season's own games before the cutoff), no OLS scale, pace = mean "
           "possessions to date. 23,142 games, reproducing that run's margin MAE and total bias exactly.", "",
           "- **Forecasters.** Adjusted Net: `iterative_adjust` then re-centred as `aa10c6f` does (not on main); "
           "prod: the same without re-centring. Raw net: unadjusted points per 100 to date, same forecast path. "
           "Last season's rating: the previous season's full re-centred solve and pace (none for 2005). Home court "
           "only: margin = HCA; total = league average to date.",
           "- **Brier and log loss** use σ fitted per forecaster on the other seasons (leave-one-season-out), so the "
           "comparison does not hinge on the production σ = 12; the σ = 12 figures are below.",
           "- **Not reproduced here:** the live matchup page uses `NBAModelCalibration` HCA, σ and OLS scale "
           "(fit on the same season) and full-season ratings; injury adjustments are not scored.", "",
           "## Margins before and after re-centring", "",
           f"Not identical game by game: the forecast is multiplicative (offense × defense ÷ league average), so a "
           f"uniform shift moves margins slightly. Over {c['games']} games, mean |difference| "
           f"{c['mean_abs_margin_diff']:.3f} points, maximum {c['max_abs_margin_diff']:.1f}; margin MAE is equal to "
           f"three decimals ({f(mu['all']['forecasters']['adj']['mae'])} vs "
           f"{f(mu['all']['forecasters']['prod']['mae'])}). Totals move by {c['mean_total_diff']:+.2f} points on average: "
           f"**prod's totals are biased {mu['all']['forecasters']['prod']['total_bias']:+.2f}** "
           f"(MAE {f(mu['all']['forecasters']['prod']['total_mae'])}); re-centred "
           f"{mu['all']['forecasters']['adj']['total_bias']:+.2f} "
           f"(MAE {f(mu['all']['forecasters']['adj']['total_mae'])}).", "",
           "## Pooled, 2005–2026", ""]
    out += _table(mu["all"], ["adj", "prod", "raw", "last", "home"])
    out += ["", "Negative Δ: Adjusted Net is better. Block SE clusters by season.", ""]
    out += _paired_table(mu["all"], ["prod", "raw", "last", "home"])
    pr = mu["all"]["forecasters"]
    out += ["", "Production's fixed σ = 12 (`forecast_game`'s probability), for reference: Brier "
            + ", ".join(f"{LABEL[k].split(' (')[0] if k != 'prod' else 'prod'} {f(pr[k]['brier_sigma12'], 4)}"
                        for k in ("adj", "raw", "last", "home")) + ".", "",
            "## 2005–2015: against 538 Elo (matched games)", "",
            f"538's `nbaallelo.csv` (GitHub `fivethirtyeight/data`, CC BY 4.0) ends with the 2014-15 season. "
            f"`nba-forecasts/` in the same repo holds only a README linking to projects.fivethirtyeight.com, which "
            f"is not GitHub, so **no later seasons were used**. Matched {j['matched']} of {j['candidates']} predicted "
            f"games ({j['unmatched']} unmatched). 538's forecast reproduces 1/(1+10^(−(Elo diff + 100)/400)) to "
            f"{j['max_forecast_formula_error']:.0e}; its margin here is that Elo difference ÷ 28 (538's rule of thumb, "
            "not a stored forecast). Elo updates after every game; our ratings update weekly, so the frozen row "
            "uses each team's Elo at our cutoff.", ""]
    out += _table(mu["elo_overlap"], ["adj", "prod", "raw", "last", "home", "elo", "elof", "elofit"])
    out += [""]
    out += _paired_table(mu["elo_overlap"], ["elo", "elof", "elofit", "raw", "last", "home"])
    out += ["", "## Per season", "",
            "| Season | Games | Margin MAE adj / raw / last / home / Elo / Elo frozen | Brier adj / raw / Elo | "
            "Total MAE adj / prod / raw / last | Total bias adj / prod |", "|---|---|---|---|---|---|"]
    al, el = mu["all"]["per_season"], mu["elo_overlap"]["per_season"]
    for y in s4.SEASONS:
        def g(src, k, m="mae", d=3):
            return f(src[k][y][m], d) if y in src.get(k, {}) else "—"
        out.append(f"| {y} | {al['adj'][y]['n']} | {g(al,'adj')} / {g(al,'raw')} / {g(al,'last')} / {g(al,'home')} / "
                   f"{g(el,'elo')} / {g(el,'elof')} | {g(al,'adj','brier',4)} / {g(al,'raw','brier',4)} / "
                   f"{g(el,'elo','brier',4)} | {g(al,'adj','total_mae')} / {g(al,'prod','total_mae')} / "
                   f"{g(al,'raw','total_mae')} / {g(al,'last','total_mae')} | "
                   f"{sg(al['adj'][y]['total_bias'],2)} / {sg(al['prod'][y]['total_bias'],2)} |")
    out += ["", "Elo per-season values are over the matched 2005–2015 games, the others over all predicted games.", ""]
    return "\n".join(out) + "\n"


def md_ffi(F: dict, meta: dict) -> str:
    names = {"ours": "Site FFI (0.48 / 0.34 / 0.12 / 0.06)", "oliver": "Oliver (0.40 / 0.25 / 0.20 / 0.15)",
             "fitted": "Four margins, weights fitted", "adjnet": "Adjusted Net difference (reference)"}
    out = ["# S4 (2): NBA Four Factor Index vs Oliver's weights", "",
           f"Run {meta['started_utc']} at {meta['commit']}. Walk-forward games and cutoffs of (1). Each team's eFG margin, "
           "turnover edge, offensive-rebound edge and FT-rate margin from games before the cutoff, z-scored across "
           "the 30 teams (as `nba_compute_ratings`); game margin = a + b × (weighted z difference), fitted on every "
           "other season. All rows are fit the same way; only the weights differ. The site's weights were derived "
           "on 2016–2026 (`ratings_config.py`), so **2005–2015 is out of sample** for them and 2016–2026 is not.", ""]
    for split, sp in F["splits"].items():
        out += [f"## {split}: {sp['n']} games", "", "| Forecaster | Margin MAE | RMSE | SU % | Brier | Log loss |",
                "|---|---|---|---|---|---|"]
        for k, n in names.items():
            s = sp["forecasters"][k]
            out.append(f"| {n} | {f(s['mae'])} | {f(s['rmse'])} | {100*s['su']:.1f} | {f(s['brier'],4)} | {f(s['logloss'],4)} |")
        out += ["", "| Difference (negative: first is better) | Δ MAE (game SE, block SE) | Seasons better | "
                "Δ Brier (block SE) | Seasons better |", "|---|---|---|---|---|"]
        for key, p in sp["paired"].items():
            a, b = key.split("-")
            m, br = p["mae"], p["brier"]
            out.append(f"| {names[a].split(' (')[0]} − {names[b].split(' (')[0]} | {sg(m['delta'])} ({f(m['se_game'])}, "
                       f"{f(m['se_block'])}) | {m['season_wins']}/{m['of']} | {sg(br['delta'],4)} ({f(br['se_block'],4)}) | "
                       f"{br['season_wins']}/{br['of']} |")
        out.append("")
    sh, lo, hi = F["fitted_share_mean"], *F["fitted_share_range"]
    out += ["Fitted weight shares (eFG / TOV / OREB / FTr), mean across folds: "
            + " / ".join(f"{v:.2f}" for v in sh) + " (range " +
            ", ".join(f"{a:.2f}–{b:.2f}" for a, b in zip(lo, hi)) + ").", ""]
    return "\n".join(out) + "\n"


def _repro_line(C: dict) -> str:
    diff = [f"{k} {C['reproduced_2016_2025'][k]} (shipped {C['shipped'][k]})" for k in C["shipped"]
            if C["shipped"][k] != C["reproduced_2016_2025"][k]]
    if not diff:
        return "Running the selection rule on 2016–2025 here gives the shipped thresholds."
    mpr = ", ".join(f"{c['season']} {c['champion']} {c['best_mpr']:.2f}" for c in C["champions"] if c["best_mpr"] is not None)
    return ("Running the selection rule on 2016–2025 here gives the shipped thresholds except " + ", ".join(diff)
            + ". MPR was recomputed after the thresholds were set (local values dated 2026-11-18); champions' best "
            "roster MPR now: " + mpr + ".")


def md_cb(C: dict, meta: dict) -> str:
    out = ["# S4 (3): NBA Crystal Ball, leave-one-champion-out", "",
           f"Run {meta['started_utc']} at {meta['commit']}. Seasons 2016–2026 (11 champions; seeds and playoff finishes "
           "exist only from 2016). Ratings are the local re-centred rows (ranks and z-scores are unaffected by "
           "centring); MPR is the local database's. **Leave-one-out**: every threshold is refit on the other 10 "
           "seasons by `backtest_nba_checklist`'s own rule and grids (most champions captured, then fewest "
           "team-seasons passing). **Shipped**: the thresholds in the code, derived on 2016–2025, so 2026 is the only "
           "season they never saw. FFI weights (derived on 2016–2026) are not refit.", "",
           _repro_line(C),
           "", "## Where the champion ranks in its season", "",
           "Teams ordered by criteria passed (ties by net rating, as the page sorts), vs by record and by adjusted "
           "net rating.", "", "| Ordering | Mean rank | Median | #1 | Top 3 | Top 5 | Worst |", "|---|---|---|---|---|---|---|"]
    for name, r in C["ranks"].items():
        out.append(f"| {name} | {r['mean']:.2f} | {r['median']:.0f} | {r['top1']}/11 | {r['top3']}/11 | {r['top5']}/11 | {r['worst']} |")
    out += ["", "## Flagged sets of the same size", "",
            "A team is flagged when it passes at least k of the 10 criteria. The two simple rules flag the same "
            "number of teams in each season: best regular-season record, and top adjusted net rating.", "",
            "| Thresholds | k | Rule | Champions | Flagged per season (min–max) | Title rate | Finals rate | Conf. finals rate |",
            "|---|---|---|---|---|---|---|---|"]
    mlab = {"loco": "leave-one-out", "shipped": "shipped (in-sample through 2025)"}
    rlab = {"checklist": "Crystal Ball", "best_record": "Best record", "top_net": "Top net rating"}
    for key, v in C["rules"].items():
        mode, k, rule = key.split("|")
        out.append(f"| {mlab[mode]} | ≥{k} | {rlab[rule]} | {v['champions']}/{v['of']} | {v['per_season']:.2f} "
                   f"({v['min']}–{v['max']}) | {f(v['title_rate'])} | {f(v['finals_rate'])} | {f(v['conf_finals_rate'])} |")
    out += ["", "## Per champion", "",
            "| Season | Champion | Record rank | Net rank | Passed, leave-one-out (rank) | Failed when held out | Passed, shipped (rank) |",
            "|---|---|---|---|---|---|---|"]
    for c in C["champions"]:
        out.append(f"| {c['season']} | {c['champion']} | {c['record_rank']} | {c['net_rank']} | {c['loco_passed']}/10 ({c['loco_rank']}) | "
                   f"{', '.join(c['loco_failed']) or '—'} | {c['shipped_passed']}/10 ({c['shipped_rank']}) |")
    changed = {}
    for y, th in C["folds"].items():
        d = {k: v for k, v in th.items() if v != C["shipped"][k]}
        if d:
            changed[y] = d
    out += ["", "## Thresholds that change when a season is left out", "",
            "Shipped: " + ", ".join(f"{k} {v}" for k, v in C["shipped"].items()) + ".", "",
            "| Held out | Refit differs from shipped |", "|---|---|"]
    for y in s4.CB_SEASONS:
        out.append(f"| {y} | {', '.join(f'{k} → {v}' for k, v in changed.get(y, {}).items()) or '—'} |")
    out.append("")
    return "\n".join(out) + "\n"


def write(out: Path, meta: dict, mu: dict, ffi: dict, cb: dict) -> None:
    (out / "matchup.md").write_text(md_matchup(mu, meta))
    (out / "ffi.md").write_text(md_ffi(ffi, meta))
    (out / "crystal_ball.md").write_text(md_cb(cb, meta))
    (out / "summary.json").write_text(json.dumps(_j({"meta": meta, "matchup": mu, "ffi": ffi, "crystal_ball": cb}), indent=1))
