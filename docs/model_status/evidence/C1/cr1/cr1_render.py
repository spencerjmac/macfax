"""Render cr1_results.md from cr1_report.json (stdlib only). python cr1_render.py <dir with cr1_report.json> <out dir>"""
import json
import sys
from pathlib import Path

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
R = json.load(open(SRC / "cr1_report.json"))
SEAS = [str(y) for y in range(2014, 2026)]
COUNTED = [y for y in SEAS if y != "2020"]
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
NM = {"v0": "v0 committed", "v0_tuned": "v0 re-tuned (all weeks)", "hfa": "HFA only", "last": "Last-season rating + HFA",
      "srs": "SRS", "elo_own": "Elo (own)", "elo_cfbd": "CFBD Elo", "line_med": "Line (median)", "line_cons": "Line (consensus)"}
ORDER = list(NM)
SHORT = {"v0": "v0", "v0_tuned": "v0 tuned", "hfa": "HFA", "last": "Last+HFA", "srs": "SRS", "elo_own": "Elo own",
         "elo_cfbd": "CFBD Elo", "line_med": "Line", "line_cons": "Line cons."}


def f2(x): return "–" if x is None else f"{x:.2f}"
def f3(x): return "–" if x is None else f"{x:.3f}"
def f4(x): return "–" if x is None else f"{x:.4f}"
def pc(x): return "–" if x is None else f"{100 * x:.1f}%"
def sg(x, d=3): return "–" if x is None else f"{x:+.{d}f}"


def pe(p, key="mae", d=3):
    """'+0.123 ± 0.045' from a paired dict."""
    if not p or f"d_{key}" not in p:
        return "–"
    dd = 4 if key == "brier" else d
    return f"{p[f'd_{key}']:+.{dd}f} ± {p[f'se_{key}']:.{dd}f}"


def mae(c, k): return None if not c.get(k) else c[k]["mae"]


L = ["# CR-1: v0 re-tuned and in-house baselines, as-of, every week 2014-2025", "",
     "Branch `audit/cfb-rating-cr1` (main `8c6d7a9`). Read-only DB, CFBD cache only (0 network requests), committed v0 constants unchanged. "
     "Pre-registered bar text: `prereg/C1_overall_bar.md` (committed before any result here). Run: `evidence/C1/cr1/cr1_run.py`; outputs `cr1_report.json`, `cr1_preds.npz`. "
     "Protocol, phases, bias sign and 2020 handling are those of `cr0_errors.md`: every completed game with an FBS team, each predicted from games dated strictly before its Eastern date; "
     "pooled = the 11 seasons 2014-2019 and 2021-2025, FBS-v-FBS; **2020 apart**; FBS-v-FCS apart. ± is 1 SE per game on paired differences "
     "(negative = the first predictor is better).", ""]

# ── summary ────────────────────────────────────────────────────────────────────────────────
P = R["pooled"]
pv, gl = R["paired_v0_pooled"], R["gap_line_pooled"]
T = R["tuning"]
L += ["## Summary", "",
      f"- **Pooled, all weeks, {P['v0']['n']} FBS-v-FBS games:** MAE v0 {f2(P['v0']['mae'])}; v0 re-tuned on all weeks {f2(P['v0_tuned']['mae'])} "
      f"({pe(pv['v0_tuned'])} vs v0, held-out constants); CFBD Elo {f2(P['elo_cfbd']['mae'])}; own Elo {f2(P['elo_own']['mae'])}; last-season rating {f2(P['last']['mae'])}; SRS {f2(P['srs']['mae'])}; HFA only {f2(P['hfa']['mae'])}; closing line (median of providers) {f2(P['line_med']['mae'])}.",
      f"- **Gap to the line (MAE − line MAE, same games):** v0 {pe(gl['v0'])}; v0 re-tuned {pe(gl['v0_tuned'])}. The plan's target is ≤ 0.25 pooled (reported, not a bar). Neither is close.",
      f"- **Re-tuning on every week** moves the full-sample pick to λ {T['full_pick']['lam']:g}, κ {T['full_pick']['kappa']:g}, cap {T['full_pick']['cap']:g}, λ_fcs {T['full_pick']['lam_fcs']:g} (all interior after widening the grid once, §8): in-sample all-weeks MAE {f3(T['full_pick_pooled_mae_allweeks'])} vs {f3(T['committed_pooled_mae_allweeks'])} for the committed constants (rank {T.get('committed_rank')} of {T['grid_size']}). Held-out the gain is {pe(pv['v0_tuned'])}, better than v0 in {len(R['wins_mae']['v0_tuned>v0'])} of 11 seasons.",
      f"- **Beats naive baselines:** v0 beats last-season rating (that minus v0: {pe(pv['last'])}), HFA only and SRS in all 11 seasons; own Elo in {len(R['wins_mae']['v0>elo_own'])} of 11; CFBD Elo in {len(R['wins_mae']['v0>elo_cfbd'])} of 11 ({pe(pv['elo_cfbd'])} for CFBD Elo minus v0).",
      f"- **Weeks 0-2 (MAE, ± paired SE):** v0 {f2(mae(R['phase']['wk0-2'], 'v0'))} is worse than last-season rating {f2(mae(R['phase']['wk0-2'], 'last'))} (v0 − last {pe(R['paired_v0_phase_vs']['wk0-2']['last'])}) and than CFBD Elo {f2(mae(R['phase']['wk0-2'], 'elo_cfbd'))} (v0 − Elo {pe(R['paired_v0_phase_vs']['wk0-2']['elo_cfbd'])}). Re-tuned on all weeks it is {f2(mae(R['phase']['wk0-2'], 'v0_tuned'))}: v0 tuned − last {pe(R['paired_tuned_phase']['wk0-2']['last'])}, v0 tuned − CFBD Elo {pe(R['paired_tuned_phase']['wk0-2']['elo_cfbd'])}, v0 tuned − own Elo {pe(R['paired_tuned_phase']['wk0-2']['elo_own'])} (own Elo, {f2(mae(R['phase']['wk0-2'], 'elo_own'))}, is the best model in weeks 0-2).",
      f"- **FBS-v-FCS:** v0 MAE {f2(R['fcs_pooled']['v0']['mae'])}, re-tuned {f2(R['fcs_pooled']['v0_tuned']['mae'])} (re-tuned minus v0 {pe(R['paired_v0_fcs_pooled']['v0_tuned'])}: tuning on FBS-v-FBS games made FCS games worse), closing line {f2(R['fcs_pooled']['line_med']['mae'])} (§7).",
      "- **σ:** the win-probability σ is the per-fold SD of the training seasons' residuals (`cfb_backtest_l1.py:173`); the 16.28 constant is never read (§1).",
      "- **Closing line:** one rule (median across providers) for every season changes the pooled line MAE from "
      f"{f3(R['line_rule_pooled']['mae_old_rule'])} (consensus-else-median) to {f3(R['line_rule_pooled']['mae_median'])} (§2).",
      f"- **Isolation test** (`cfb/tests/test_no_benchmark_inputs.py`): passes; `cfb_rate_l1` read the Elo table through `load_games`, now `with_benchmarks=False` (ratings identical, max |Δ| {R['loader_isolation']['max_abs_rating_diff']:.1e}) (§11).", ""]

# ── 1. sigma ───────────────────────────────────────────────────────────────────────────────
sg_v0 = R["tuning"]["sigma_v0_by_fold"]
L += ["## 1. The σ the win probability uses", "",
      "`L1_V0_SIGMA = 16.28` (`backend/cfb/l1.py:43`) is referenced nowhere: `grep -rn L1_V0_SIGMA backend web` finds only its definition (the name also appears in the C1/C2 cards' text as 'σ 16.28'). "
      "The win probability anywhere in the repo is computed in one place:", "",
      "| Step | Where |", "|---|---|",
      "| `win_prob(pred, sigma) = Φ(pred / σ)` | `backend/cfb/l1.py:187-188` |",
      "| σ = SD of (actual − predicted) over the **training seasons'** eval games, for the grid point chosen for the held-out season | `backend/cfb/management/commands/cfb_backtest_l1.py:173` (`sigma = float(np.std(margin[tmask] - preds[best, tmask]))`) |",
      "| applied to the held-out season's predictions | `cfb_backtest_l1.py:176` (`model_prob[m] = win_prob(preds[best, m], sigma)`) |",
      "| Elo and line σ the same way (their own residuals) | `cfb_backtest_l1.py:178-186` |",
      "| 16.28 | `cfb_backtest_l1.py:244` (`full_sigma`, the full-sample σ printed as 'proposed'); copied by hand into `l1.py:43` and the C2 card |", "",
      "So the Brier scores in the C2 card (0.1853 vs Elo 0.1862) use per-fold σ of 16.08-16.40 (V0-2), not 16.28. No live page or API computes a CFB win probability (`ratings_table.py` and `cfp.py` state 'no win probabilities'). "
      "In this run each predictor's σ is the SD of its own residuals on the other 10 counted seasons' FBS-v-FBS games, all weeks:", "",
      "| Held-out season | " + " | ".join(SEAS) + " |", "|---|" + "---|" * len(SEAS),
      "| σ, v0 committed | " + " | ".join(f"{sg_v0[y]:.2f}" for y in SEAS) + " |",
      "| σ, v0 re-tuned | " + " | ".join(f"{R['tuning']['sigma_tuned_by_fold'][y]:.2f}" for y in SEAS) + " |", "",
      "σ is the same number for every game of a season (not by week, margin, FCS or site); the residual RMSE it stands for is 16.1 in wk 10+ and 18.1 in wk 0-2 (`cr0_errors.md` §3).", ""]

# ── 2. line rule ──────────────────────────────────────────────────────────────────────────
LR = R["line_rule"]
L += ["## 2. Closing line: one rule for every season", "",
      "**Rule:** the closing spread is the **median over providers** of CFBD's `/lines` `spread` (providers with a spread; at least one), for every season; predicted home margin = −spread. "
      "The consensus provider's own spread is shown beside it where CFBD returns one. (V0-2 and CR-0 used consensus when present, else the median: 'consensus' exists for 2014-2022 and for 29 games in 2023, none after, so the line changed definition between 2022 and 2024.) "
      "Every FBS-v-FBS game in 2014-2025 has a median line (8,551 of 8,551 pooled).", "",
      "| Season | FBS-v-FBS | With consensus | Mean providers | MAE median (the rule) | MAE old rule | MAE consensus (own games) | MAE median on those games | Games whose line changed | Mean |median − consensus| |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for y in SEAS:
    v = LR[y]
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | {v['n']} | {v['with_consensus']} | {f2(v['mean_providers'])} | {f3(v['mae_median'])} | {f3(v['mae_old_rule'])} | {f3(v['mae_consensus'])} | {f3(v['mae_median_on_consensus_games'])} | {v['rule_changed_games']} | {f2(v['mean_abs_med_minus_cons'])} |")
L += ["", f"Pooled 11 seasons: MAE {f3(R['line_rule_pooled']['mae_median'])} (median rule) vs {f3(R['line_rule_pooled']['mae_old_rule'])} (old rule). "
      "In 2014-2016 the consensus spread is on average 2 points away from the provider median (about 0.1-0.2 in 2017-2022) and scores 0.1-0.3 MAE worse than the median on the same games, so the old rule's early seasons were a looser line. "
      "Which of CFBD's values is the last pre-kickoff number was not checked (fields are CFBD's `spread` per provider). All later tables use the median line.", ""]

# ── 3. protocol ───────────────────────────────────────────────────────────────────────────
L += ["## 3. Predictors", "",
      "All as-of: a game is predicted from games dated strictly before its Eastern date. Mapped predictors use constants fitted on the other 10 counted seasons' FBS-v-FBS games (all weeks), never the held-out season.", "",
      "| Predictor | What it is |", "|---|---|",
      "| v0 committed | `cfb.l1` with `L1_V0` (cap 100, λ 3, κ 0.7, λ_fcs 2), unchanged |",
      "| v0 re-tuned | Same model; for each held-out season the grid point with the lowest pooled MAE on the other counted seasons' FBS-v-FBS games of **all weeks** (nested leave-one-season-out), §8 |",
      "| HFA only | `margin = h·home` |",
      "| Last-season rating + HFA | `margin = a·(last season's v0 final rating, home − away) + h·home`; no prior = 0 |",
      "| SRS | The L1 solve with no cap, no prior, ridge 1e-3: uncapped least squares on the season's games so far (`cfb.baselines.SRS`) |",
      f"| Elo (own) | `cfb.baselines.elo_run`: 538-style Elo, margin multiplier ln(|m|+1)·2.2/(0.001·winner's edge+2.2), home field 65 Elo, FBS base 1500, FCS base 1000, season rollover r ← carry·r + (1−carry)·base; K and carryover tuned in nested LOSO ({R['elo_tuning']['full_pick']['K']:g}, {R['elo_tuning']['full_pick']['carry']:g} full-sample, §8); difference mapped to points by `a·Δ + h·home` |",
      "| CFBD Elo | CFBD pregame Elo from the game row, same mapping (benchmark table; reference only) |",
      "| Line (median) | −median provider spread |", ""]

# ── 4. pooled ─────────────────────────────────────────────────────────────────────────────
def pooled_table(blocks, keys=ORDER):
    t = ["| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |", "|---|---|---|---|---|---|---|---|"]
    for k in keys:
        m = blocks.get(k)
        if m:
            t.append(f"| {NM[k]} | {m['n']} | {f2(m['mae'])} | {f2(m['rmse'])} | {sg(m['bias'], 2)} | {pc(m['su'])} | {f4(m.get('brier'))} | {f4(m.get('logloss'))} |")
    return t


L += ["## 4. Pooled, FBS-v-FBS, all weeks, 11 seasons", ""] + pooled_table(P)
L += ["", f"The consensus line has {P['line_cons']['n']} games (2014-2022 plus 29 in 2023); its row is on those games only. All other rows are on the {P['v0']['n']} games.", "",
      "Paired differences against v0 committed and against the median line (game SE; negative = better than the comparator). Block SE = SD across the 11 season means / √11.", "",
      "| Predictor | MAE − v0 MAE | Brier − v0 Brier | Seasons with lower MAE than v0 | MAE − line MAE (the gap) | Brier − line Brier | Block SE of MAE − v0 | Block SE of the gap |", "|---|---|---|---|---|---|---|---|"]
for k in ORDER:
    if k == "v0":
        L.append(f"| {NM[k]} | – | – | – | {pe(gl['v0'])} | {pe(gl['v0'], 'brier')} | – | {sg(R['gap_line_block']['v0']['mean'])} ± {R['gap_line_block']['v0']['se']:.3f} |")
        continue
    w = R["wins_mae"].get(f"{k}>v0")
    wn = "–" if w is None else f"{len(w)}/11"
    gp = gl.get(k)
    bv, bg = R["paired_v0_block"].get(k), R["gap_line_block"].get(k)
    L.append(f"| {NM[k]} | {pe(pv.get(k))} | {pe(pv.get(k), 'brier')} | {wn} | {pe(gp) if k != 'line_med' else '–'} | {pe(gp, 'brier') if k != 'line_med' else '–'} | "
             f"{('%+.3f ± %.3f' % (bv['mean'], bv['se'])) if bv else '–'} | {('%+.3f ± %.3f' % (bg['mean'], bg['se'])) if bg and k != 'line_med' else '–'} |")
W = R["wins_mae"]
L += ["", "Seasons (of 11, MAE) in which each row's **first** predictor beats the second:", "",
      "| | v0 | v0 re-tuned | own Elo |", "|---|---|---|---|"]
for b, nm in (("elo_cfbd", "CFBD Elo"), ("elo_own", "own Elo"), ("last", "last-season + HFA"), ("hfa", "HFA only"), ("srs", "SRS"), ("line_med", "line (median)"), ("v0", "v0 committed")):
    cells = []
    for a in ("v0", "v0_tuned", "elo_own"):
        w = W.get(f"{a}>{b}")
        cells.append("–" if w is None else f"{len(w)}/11")
    L.append(f"| beats {nm} | " + " | ".join(cells) + " |")
L += ["", "**2020 alone** (not pooled):", ""] + pooled_table(R["y2020"], ["v0", "v0_tuned", "hfa", "last", "srs", "elo_own", "elo_cfbd", "line_med"])
L += ["", "Paired vs v0 in 2020: " + "; ".join(f"{NM[k]} {pe(R['paired_v0_y2020'].get(k))}" for k in ("v0_tuned", "elo_own", "elo_cfbd", "line_med")) + ".", ""]

# ── 5. by season ──────────────────────────────────────────────────────────────────────────
L += ["## 5. By season (FBS-v-FBS, all weeks)", "", "MAE.", "",
      "| Season | n | " + " | ".join(SHORT[k] for k in ORDER if k != "line_cons") + " |", "|---|---|" + "---|" * (len(ORDER) - 1)]
for y in SEAS:
    c = R["per_season"][y]
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | {c['v0']['n']} | " + " | ".join(f2(mae(c, k)) for k in ORDER if k != "line_cons") + " |")
L.append(f"| **Pooled (11)** | {P['v0']['n']} | " + " | ".join(f2(mae(P, k)) for k in ORDER if k != "line_cons") + " |")
L += ["", "Paired difference vs v0 committed (± game SE) and gap to the median line (± game SE), by season:", "",
      "| Season | v0 tuned − v0 | Own Elo − v0 | CFBD Elo − v0 | v0 − line | v0 tuned − line | Own Elo − line | CFBD Elo − line |", "|---|---|---|---|---|---|---|---|"]
for y in SEAS:
    a, g = R["paired_v0_season"][y], R["gap_line_season"][y]
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | {pe(a['v0_tuned'])} | {pe(a['elo_own'])} | {pe(a['elo_cfbd'])} | {pe(g['v0'])} | {pe(g['v0_tuned'])} | {pe(g['elo_own'])} | {pe(g['elo_cfbd'])} |")
L.append(f"| **Pooled (11)** | {pe(pv['v0_tuned'])} | {pe(pv['elo_own'])} | {pe(pv['elo_cfbd'])} | {pe(gl['v0'])} | {pe(gl['v0_tuned'])} | {pe(gl['elo_own'])} | {pe(gl['elo_cfbd'])} |")

# ── 6. by phase ───────────────────────────────────────────────────────────────────────────
L += ["", "## 6. By phase (FBS-v-FBS)", "", "MAE, pooled 11 seasons.", "",
      "| Phase | n | " + " | ".join(SHORT[k] for k in ORDER if k != "line_cons") + " |", "|---|---|" + "---|" * (len(ORDER) - 1)]
for p in PH:
    c = R["phase"][p]
    L.append(f"| {p} | {c['v0']['n']} | " + " | ".join(f2(mae(c, k)) for k in ORDER if k != "line_cons") + " |")
L += ["", "Paired difference vs v0 committed, by phase (negative = better than v0; ± 1 game SE):", "",
      "| Phase | v0 tuned | HFA only | Last+HFA | SRS | Own Elo | CFBD Elo | Line |", "|---|---|---|---|---|---|---|---|"]
for p in PH:
    a = R["paired_v0_phase"][p]
    L.append(f"| {p} | " + " | ".join(pe(a.get(k)) for k in ("v0_tuned", "hfa", "last", "srs", "elo_own", "elo_cfbd", "line_med")) + " |")
L += ["", "v0 re-tuned against the others, by phase (MAE difference ± 1 game SE; negative = re-tuned v0 is better):", "",
      "| Phase | v0 tuned − Last+HFA | v0 tuned − CFBD Elo | v0 tuned − own Elo | v0 − Last+HFA | v0 − CFBD Elo | v0 − own Elo |", "|---|---|---|---|---|---|---|"]
for p in PH:
    a, b = R["paired_tuned_phase"][p], R["paired_v0_phase_vs"][p]
    L.append(f"| {p} | {pe(a['last'])} | {pe(a['elo_cfbd'])} | {pe(a['elo_own'])} | {pe(b['last'])} | {pe(b['elo_cfbd'])} | {pe(b['elo_own'])} |")
L += ["", "Gap to the median line (MAE − line MAE, ± 1 game SE), by phase:", "",
      "| Phase | v0 | v0 tuned | Own Elo | CFBD Elo | Last+HFA | Bias v0 | Bias v0 tuned |", "|---|---|---|---|---|---|---|---|"]
for p in PH:
    g = R["gap_line_phase"][p]
    L.append(f"| {p} | {pe(g['v0'])} | {pe(g['v0_tuned'])} | {pe(g['elo_own'])} | {pe(g['elo_cfbd'])} | {pe(g['last'])} | {sg(R['phase'][p]['v0']['bias'], 2)} | {sg(R['phase'][p]['v0_tuned']['bias'], 2)} |")
L.append(f"| **All weeks** | {pe(gl['v0'])} | {pe(gl['v0_tuned'])} | {pe(gl['elo_own'])} | {pe(gl['elo_cfbd'])} | {pe(gl['last'])} | {sg(P['v0']['bias'], 2)} | {sg(P['v0_tuned']['bias'], 2)} |")
L += ["", "2020 alone, by phase: MAE and gap to the line.", "",
      "| Phase | n | v0 | v0 tuned | Own Elo | CFBD Elo | Last+HFA | Line | v0 − line | v0 tuned − line |", "|---|---|---|---|---|---|---|---|---|---|"]
for p in PH:
    c, g = R["phase_2020"][p], R["gap_line_phase_2020"][p]
    if c["v0"]:
        L.append(f"| {p} | {c['v0']['n']} | {f2(mae(c, 'v0'))} | {f2(mae(c, 'v0_tuned'))} | {f2(mae(c, 'elo_own'))} | {f2(mae(c, 'elo_cfbd'))} | {f2(mae(c, 'last'))} | {f2(mae(c, 'line_med'))} | {pe(g['v0'])} | {pe(g['v0_tuned'])} |")
L += ["", "v0 tuned − line by season and phase (MAE difference; n per cell is 3-290, so no SE shown; the paired SE by phase is above):", "",
      "| Season | " + " | ".join(PH) + " |", "|---|" + "---|" * len(PH)]
for y in SEAS:
    cells = []
    for p in PH:
        c = R["season_phase"][y][p]
        a, b = (c.get("v0_tuned"), c.get("line_med")) if c else (None, None)
        cells.append("–" if not a or not b else f"{a['mae'] - b['mae']:+.2f}")
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | " + " | ".join(cells) + " |")
L += ["", "By week (regular season; 99 = postseason), MAE, pooled:", "",
      "| Week | n | " + " | ".join(SHORT[k] for k in ORDER if k != "line_cons") + " |", "|---|---|" + "---|" * (len(ORDER) - 1)]
for w, c in R["week"].items():
    L.append(f"| {w} | {c['v0']['n']} | " + " | ".join(f2(mae(c, k)) for k in ORDER if k != "line_cons") + " |")

# buckets
L += ["", "### By |predicted margin| bucket (CR-0 buckets), pooled, FBS-v-FBS", "",
      "Favourite bias = mean(sign(pred)·(actual − pred)); positive = favourites beat the prediction. 'Line' columns use only games that have a line (all of them here).", "",
      "| |pred| | n (v0) | MAE v0 | Fav. bias v0 | Fav. wins v0 | n (tuned) | MAE tuned | Fav. bias tuned | Fav. wins tuned | MAE line on v0's games |", "|---|---|---|---|---|---|---|---|---|---|"]
for k, a in R["bucket"]["v0"]["fbs"].items():
    b = R["bucket"]["v0_tuned"]["fbs"].get(k)
    L.append(f"| {k} | {a['n']} | {f2(a['mae'])} | {sg(a['fav_bias'], 2)} | {pc(a['su'])} | {b['n'] if b else '–'} | {f2(b['mae']) if b else '–'} | {sg(b['fav_bias'], 2) if b else '–'} | {pc(b['su']) if b else '–'} | {f2(a['mae_line'])} |")

# ── 7. FCS ────────────────────────────────────────────────────────────────────────────────
F = R["fcs_pooled"]
L += ["", "## 7. FBS-v-FCS, apart", "",
      f"{F['v0']['n']} pooled games. CFBD Elo exists on {F['elo_cfbd']['n'] if F.get('elo_cfbd') else 0} of them; own Elo and SRS rate FCS teams (own Elo's mapping is the FBS-v-FBS one). "
      "Win probabilities are not comparable with the FBS-v-FBS ones (almost every game is a heavy favourite).", ""]
L += pooled_table(F, ["v0", "v0_tuned", "hfa", "last", "srs", "elo_own", "elo_cfbd", "line_med"])
gf, pf = R["gap_line_fcs_pooled"], R["paired_v0_fcs_pooled"]
L += ["", f"Gap to the line: v0 {pe(gf['v0'])}; v0 tuned {pe(gf['v0_tuned'])}; own Elo {pe(gf['elo_own'])}; last+HFA {pe(gf['last'])}. v0 tuned − v0: {pe(pf['v0_tuned'])}.", "",
      "By phase (MAE; FCS games are 91% weeks 0-5):", "",
      "| Phase | n | v0 | v0 tuned | Own Elo | Last+HFA | SRS | Line | v0 − line | v0 tuned − line |", "|---|---|---|---|---|---|---|---|---|---|"]
for p in PH:
    c, g = R["fcs_phase"][p], R["gap_line_fcs_phase"][p]
    if c["v0"]:
        L.append(f"| {p} | {c['v0']['n']} | {f2(mae(c, 'v0'))} | {f2(mae(c, 'v0_tuned'))} | {f2(mae(c, 'elo_own'))} | {f2(mae(c, 'last'))} | {f2(mae(c, 'srs'))} | {f2(mae(c, 'line_med'))} | {pe(g['v0'])} | {pe(g['v0_tuned'])} |")
L += ["", "By week (weeks 0-6): MAE and signed bias (pred − actual).", "",
      "| Week | n | MAE v0 | MAE v0 tuned | MAE own Elo | MAE line | Bias v0 | Bias v0 tuned | Bias own Elo |", "|---|---|---|---|---|---|---|---|---|"]
for w, c in R["fcs_week"].items():
    if c["v0"]:
        L.append(f"| {w} | {c['v0']['n']} | {f2(mae(c, 'v0'))} | {f2(mae(c, 'v0_tuned'))} | {f2(mae(c, 'elo_own'))} | {f2(mae(c, 'line_med'))} | {sg(c['v0']['bias'], 1)} | {sg(c['v0_tuned']['bias'], 1)} | {sg(c['elo_own']['bias'], 1)} |")
L += ["", "By season (MAE; gap to the line ± game SE):", "",
      "| Season | n | v0 | v0 tuned | Line | v0 − line | v0 tuned − line |", "|---|---|---|---|---|---|---|"]
for y in SEAS:
    c, g = R["fcs_season"][y], R["gap_line_fcs_season"][y]
    if c["v0"]:
        L.append(f"| {y}{' (apart)' if y == '2020' else ''} | {c['v0']['n']} | {f2(mae(c, 'v0'))} | {f2(mae(c, 'v0_tuned'))} | {f2(mae(c, 'line_med'))} | {pe(g['v0'])} | {pe(g['v0_tuned'])} |")
L += ["", "By |predicted margin| bucket, pooled FBS-v-FCS:", "",
      "| |pred| | n (v0) | MAE v0 | Fav. bias v0 | n (tuned) | MAE tuned | Fav. bias tuned | MAE line |", "|---|---|---|---|---|---|---|---|"]
for k, a in R["bucket"]["v0"]["fcs"].items():
    b = R["bucket"]["v0_tuned"]["fcs"].get(k)
    L.append(f"| {k} | {a['n']} | {f2(a['mae'])} | {sg(a['fav_bias'], 2)} | {b['n'] if b else '–'} | {f2(b['mae']) if b else '–'} | {sg(b['fav_bias'], 2) if b else '–'} | {f2(a['mae_line'])} |")

# ── 8. tuning ─────────────────────────────────────────────────────────────────────────────
dims = T["dims_final"]
L += ["", "## 8. Re-tuning on every week (nested LOSO)", "",
      "Objective: pooled MAE on FBS-v-FBS games of **all weeks** over the training seasons (the other counted seasons; 2020 never in training; 2020 held out with all 11). "
      "V0-2's objective used only week ≥ 10, title and postseason games. Constants for the held-out season come from that argmin; its predictions, σ and Brier use those constants.", "",
      f"**Final grid ({T['grid_size']} points):** λ {dims['lam']}; κ {dims['kappa']}; cap {dims['cap']} (100 = no cap: the largest margin in the data is 79, so 100 is the limit, not an edge); λ_fcs {dims['lam_fcs']}.", "",
      "| Round | Grid change | Pick (full sample) | Dimensions with a pick on the edge |", "|---|---|---|---|"]
prev = None
for r in T["rounds"]:
    d = r["dims"]
    chg = "initial grid" if prev is None else ", ".join(f"{k} + {sorted(set(d[k]) - set(prev[k]))}" for k in d if set(d[k]) != set(prev[k])) or "none"
    prev = d
    pk = r["full"]
    L.append(f"| {r['round']} | {chg} | λ {pk['lam']:g}, κ {pk['kappa']:g}, cap {pk['cap']:g}, λ_fcs {pk['lam_fcs']:g} | {', '.join(r['edge_dims']) or 'none'} |")
L += ["", f"Round 0's λ_fcs 0.5 was the grid's lower edge, so 0.125 was added; the pick stayed 0.5, which is now interior. **Constants are interior to the grid** (every fold pick and the full-sample pick: λ, κ, λ_fcs and cap strictly inside their ranges, cap 100 aside).", "",
      "Held-out fold picks:", "", "| Season | λ | κ | cap | λ_fcs |", "|---|---|---|---|---|"]
for y in SEAS:
    p = T["fold_picks"][y]
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | {p['lam']:g} | {p['kappa']:g} | {p['cap']:g} | {p['lam_fcs']:g} |")
L += ["", f"Eleven of 12 folds pick the full-sample point (2017 differs). The committed constants (λ 3, κ 0.7, cap 100, λ_fcs 2) score {f3(T['committed_pooled_mae_allweeks'])} on the all-weeks objective, rank {T.get('committed_rank')} of {T['grid_size']}; the best point scores {f3(T['full_pick_pooled_mae_allweeks'])}. "
      "In-sample numbers; the held-out comparison is in §4.", "", "Top 15 grid points, all-weeks objective (11 counted seasons):", "",
      "| λ | κ | cap | λ_fcs | pooled MAE |", "|---|---|---|---|---|"]
for t in T["top15"]:
    p = t["params"]
    L.append(f"| {p['lam']:g} | {p['kappa']:g} | {p['cap']:g} | {p['lam_fcs']:g} | {t['pooled_mae']:.4f} |")
et = R["elo_tuning"]
L += ["", f"**Own Elo** (K × carryover, nested LOSO, mapping a·Δ + h·home refit per fold, home field fixed at {et['hfa_elo']:g} Elo): final grid K {et['rounds'][-1]['K']}, carryover {et['rounds'][-1]['C']}; "
      f"full-sample pick K {et['full_pick']['K']:g}, carryover {et['full_pick']['carry']:g}; fold picks " + ", ".join(f"{y}: {v['K']:g}/{v['carry']:g}" for y, v in et["fold_picks"].items()) +
      ". K is interior. Carryover 1.0 means no regression to the base between seasons, the upper limit of the parameter (a value above 1 has no meaning), so that pick sits at the limit of its range rather than at an edge that could be widened. In-sample pooled MAE (after mapping), K × carryover:", ""]
Ks, Cs = et["rounds"][-1]["K"], et["rounds"][-1]["C"]
L += ["| K \\ carryover | " + " | ".join(f"{c:g}" for c in Cs) + " |", "|---|" + "---|" * len(Cs)]
for K in Ks:
    L.append(f"| {K:g} | " + " | ".join(f"{et['grid_mae'][f'{K:g}|{c:g}']:.3f}" for c in Cs) + " |")
L += [""]

# ── 9/10. probabilities ────────────────────────────────────────────────────────────────────
Wb = R["wins_brier"]
L += ["## 9. Win probability: Brier and calibration (FBS-v-FBS, pooled, all weeks)", "",
      "| | Brier | Brier − CFBD Elo (± SE) | Seasons with lower Brier than CFBD Elo | Brier − line (± SE) |", "|---|---|---|---|---|"]
for k in ("v0", "v0_tuned", "elo_own", "elo_cfbd", "line_med"):
    wb = Wb.get(f"{k}>elo_cfbd")
    L.append(f"| {NM[k]} | {f4(P[k]['brier'])} | {pe(R['paired_elo_pooled'].get(k), 'brier') if 'paired_elo_pooled' in R else '–'} | {'–' if wb is None else str(len(wb)) + '/11'} | {pe(gl.get(k), 'brier') if k != 'line_med' else '–'} |")
L += ["", "Calibration, equal-count deciles of P(home win) (≈855 games each, all ≥ 200). Gap = observed − predicted; ✓ if |gap| ≤ 0.03.", "",
      "| Decile | v0 pred / obs / gap | v0 tuned pred / obs / gap | Own Elo gap | CFBD Elo gap | Line gap |", "|---|---|---|---|---|---|"]
C = R["calibration"]
nbad = {k: 0 for k in C}
for i in range(10):
    cells = []
    for k in ("v0", "v0_tuned"):
        d = C[k][i]
        ok = abs(d["gap"]) <= 0.03
        nbad[k] += not ok
        cells.append(f"{d['pred']:.3f} / {d['obs']:.3f} / {d['gap']:+.3f} {'✓' if ok else '✗'}")
    for k in ("elo_own", "elo_cfbd", "line_med"):
        d = C[k][i]
        ok = abs(d["gap"]) <= 0.03
        nbad[k] += not ok
        cells.append(f"{d['gap']:+.3f} {'✓' if ok else '✗'}")
    L.append(f"| {i + 1} (n {C['v0'][i]['n']}) | " + " | ".join(cells) + " |")
L += ["", "Deciles outside ±3 points: " + ", ".join(f"{NM[k]} {nbad[k]}" for k in C) + ".", "",
      "Brier = REL − RES + UNC + WITHIN on 10 equal-count bins (common set, 8,551 games with every predictor):", "",
      "| Predictor | Brier | REL | RES | UNC | WITHIN |", "|---|---|---|---|---|---|"]
for k in ORDER:
    d = R["decomp"].get(k)
    if d and k != "line_cons":
        L.append(f"| {NM[k]} | {d['brier']:.4f} | {d['rel']:.4f} | {d['res']:.4f} | {d['unc']:.4f} | {d['within']:.4f} |")

# ── C3 read-across ─────────────────────────────────────────────────────────────────────────
ph = R["phase"]
L += ["", "## 10. What the C3 bar would compare a published rating against (reference values only)", "",
      "The bar (`prereg/C1_overall_bar.md`) is for a published rating (L4) against v0; no L4 exists, so nothing is judged here. These are the v0 values its clauses compare with, on this harness:", "",
      f"1. Pooled MAE v0 {f3(P['v0']['mae'])} (v0 re-tuned {f3(P['v0_tuned']['mae'])}); an L4 would need to beat v0 by more than 2 paired SE and in ≥ 9 of 11 seasons. For scale: v0 tuned − v0 is {pe(R['paired_v0_pooled']['v0_tuned'])} pooled with {len(R['wins_mae']['v0_tuned>v0'])} of 11 seasons; own Elo − v0 {pe(R['paired_v0_pooled']['elo_own'])}.",
      "2. Weeks 0-2 (MAE): " + ", ".join(f"{NM[k]} {f2(mae(ph['wk0-2'], k))}" for k in ("v0", "v0_tuned", "last", "elo_cfbd", "elo_own", "line_med")) + f". v0 {'beats' if mae(ph['wk0-2'], 'v0') < min(mae(ph['wk0-2'], 'last'), mae(ph['wk0-2'], 'elo_cfbd')) else 'does not beat'} both last-season rating and CFBD Elo there; v0 tuned has {'a lower MAE than' if mae(ph['wk0-2'], 'v0_tuned') < min(mae(ph['wk0-2'], 'last'), mae(ph['wk0-2'], 'elo_cfbd')) else 'no lower MAE than'} both, within 1.7 paired SE (paired: vs last {pe(R['paired_tuned_phase']['wk0-2']['last'])}, vs CFBD Elo {pe(R['paired_tuned_phase']['wk0-2']['elo_cfbd'])}).",
      f"3. Brier: v0 {f4(P['v0']['brier'])}, v0 tuned {f4(P['v0_tuned']['brier'])}, CFBD Elo {f4(P['elo_cfbd']['brier'])}; seasons v0 tuned beats CFBD Elo on Brier {len(Wb['v0_tuned>elo_cfbd'])}/11 (v0: {len(Wb['v0>elo_cfbd'])}/11). Deciles outside ±3 points: v0 {nbad['v0']}, v0 tuned {nbad['v0_tuned']} of 10.",
      "4. Constants interior to the grid: v0 re-tuned yes (§8); the committed v0 constants are inside the grid at rank " + str(T.get('committed_rank')) + ".",
      f"5. Gap to the closing line (target ≤ 0.25 pooled): v0 {pe(gl['v0'])}, v0 tuned {pe(gl['v0_tuned'])}; by season and phase in §5, §6.", ""]

L += ["## 11. Isolation test", "",
      "`backend/cfb/tests/test_no_benchmark_inputs.py` (SimpleTestCase, no database): (a) an AST scan of the model modules (`l1.py`, `cfp.py`, `bracket.py`, `ratings_table.py`, `cfb_rate_l1`, `cfb_cfp_project`, `cfb_render_cfp`, `cfb_build_cfp_tiles`, `api/cfb_views.py`) finds no reference to CFBDGameElo, CFBDEloWeekly, CFBGameLine, `cfbd_elo`, Elo fields, spreads or the `lines` relation; the scanner is itself tested on a planted reference; "
      "(b) every `load_games` call in a model module passes `with_benchmarks=False`; (c) `load_games(with_benchmarks=False)` does not select `cfbd_elo` and returns no Elo fields; (d) a fit with poisoned Elo/spread fields on the game rows is bit-identical. "
      "**The test found one real read:** `cfb_rate_l1` (the command that writes the published ratings) called `load_games`, which joined the Elo table into every game row (not used by the solver, but read). It now passes `with_benchmarks=False`. "
      f"Check on the real data: ratings from the benchmark-free loader and the normal loader differ by at most {R['loader_isolation']['max_abs_rating_diff']:.1e} (2025 final fit); Elo keys present in the benchmark-free rows: {R['loader_isolation']['elo_keys_in_nb']}. "
      "The backtest harness and this run still read the Elo table, as benchmarks.", ""]
(OUT / "cr1_results.md").write_text("\n".join(L) + "\n")
print("rendered", len(L))
