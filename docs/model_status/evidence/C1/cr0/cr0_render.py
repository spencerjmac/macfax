"""Render cr0_errors.md and cr0_data.md from cr0_report.json / cr0_census.json (stdlib only).
python cr0_render.py <dir with cr0_report.json, cr0_census.json, cr0_reconcile.json> <out dir>"""
import json
import sys
from pathlib import Path

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
R = json.load(open(SRC / "cr0_report.json"))
C = json.load(open(SRC / "cr0_census.json"))
SEAS = [str(y) for y in range(2014, 2026)]
COUNTED = [y for y in SEAS if y != "2020"]
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
NM = {"model": "L1 v0", "elo": "CFBD Elo", "last": "Last-season rating", "hfa": "HFA only", "line": "Closing line"}


def f2(x):
    return "–" if x is None else f"{x:.2f}"


def f3(x):
    return "–" if x is None else f"{x:.3f}"


def f4(x):
    return "–" if x is None else f"{x:.4f}"


def pc(x):
    return "–" if x is None else f"{100 * x:.1f}%"


def sgn(x, d=2):
    return "–" if x is None else f"{x:+.{d}f}"


def met_rows(blocks, keys=("model", "elo", "last", "hfa", "line")):
    L = ["| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |", "|---|---|---|---|---|---|---|---|"]
    for k in keys:
        m = blocks.get(k)
        if m:
            L.append(f"| {NM[k]} | {m['n']} | {f2(m['mae'])} | {f2(m['rmse'])} | {sgn(m['bias'])} | {pc(m['su'])} | {f4(m['brier'])} | {f4(m['logloss'])} |")
    return L


# ═══════════════════════════ cr0_errors.md ═══════════════════════════════════
L = ["# CR-0: CFB L1 v0 as-of errors, every week 2014-2025", "",
     "Branch `audit/cfb-rating`. Local DB read-only; CFBD cache only (0 network requests). v0 constants unchanged: "
     "`L1_V0` = cap 100 (uncapped), λ 3, κ 0.7, λ_fcs 2, applied to every season (no tuning). Script: "
     "`evidence/C1/cr0/cr0_errors.py`; per-game output `cr0_preds.npz`, `cr0_season_week.csv`, `cr0_report.json`.", "",
     "## Protocol", "",
     "- **Games:** every completed game of 2014-2025 with an FBS team: 10,373 (9,085 FBS-v-FBS, 1,288 FBS-v-FCS). "
     "V0-2 scored only the 3,717 FBS-v-FBS games of week ≥ 10, conference title games and postseason. This run scores all of them.",
     "- **As-of:** each game is predicted from the games dated (US Eastern) strictly before its Eastern date, plus the "
     "previous season's final rating as prior (`cfb/l1.py`, same code as V0-2; the V0-2 reproduction is exact: max |Δ| 0.0 "
     "against the stored predictions, see `cr0_runs.md`). Same-day games never inform each other.",
     "- **Pooled** = the 11 seasons 2014-2019 and 2021-2025. **2020 is reported apart** and is in no pooled figure.",
     "- **Bias** = mean(predicted home margin − actual home margin); positive = the model gave the home side too much. "
     "**Favourite bias** (buckets) = mean(sign(pred) · (actual − pred)); positive = favourites beat the prediction.",
     "- **Win probability** = Φ(pred / σ); σ = SD of the training seasons' residuals for that predictor (leave-one-season-out, 2020 never in training). "
     "Brier and log loss use it.",
     "- **Baselines**, each mapped to points on the training seasons' FBS-v-FBS games of all weeks (OLS, leave-one-season-out): "
     "CFBD pregame Elo (`margin = a·Δelo + h·home`), **last-season rating** (the model's own prior, `margin = a·Δprior + h·home`; "
     "a team with no prior counts 0), **HFA only** (`margin = h·home`). **Closing line** = −spread (CFBD `consensus`, else the median "
     "of providers; benchmark only), unmapped. Elo exists on every FBS-v-FBS game; it is missing on almost every FBS-v-FCS game "
     "(21 of 1,252 pooled), so FCS games have no Elo comparison.",
     "- Week = CFBD week (0-15). Phases: wk 0-2, 3-5, 6-9, 10+ (regular season, not a title game); CCG = conference title game; "
     "bowls = postseason non-playoff; CFP = playoff games.", ""]
P = R["pooled"]
# ---- findings (numbers computed from the report) ----
def _cnt(phase, a, b):
    return sum(1 for y in COUNTED if R["season_phase_mae"][y][phase] and R["season_phase_mae_elo"][y][phase]
               and R["season_phase_mae"][y][phase]["mae"] > R["season_phase_mae_elo"][y][phase]["mae"])
ph, pl = R["phase"], R["phase"]
gap = {p: ph[p]["model"]["mae"] - ph[p]["line"]["mae"] for p in PH}
sd = R["site"]
F = ["## Findings (diagnosis; observed patterns, no model change tested)", "",
     f"1. **All weeks, pooled:** L1 v0 MAE {P['model']['mae']:.2f}, Elo {P['elo']['mae']:.2f} (L1 minus Elo {R['paired_common']['model-elo']['d_mae']:+.3f} ± {R['paired_common']['model-elo']['se_mae']:.3f}), "
     f"closing line {P['line']['mae']:.2f} (L1 minus line {R['paired_common']['model-line']['d_mae']:+.3f} ± {R['paired_common']['model-line']['se_mae']:.3f}). L1 has lower MAE than Elo in {len(R['season_wins_mae']['elo'])} of 11 seasons and than the line in {len(R['season_wins_mae']['line'])}. "
     "The 12.82 (committed constants applied to all 11 seasons) and 12.87 (held-out constants) of the V0-2 reports are the same model on 3,413 late-season games only (see `cr0_runs.md`).",
     f"2. **The gap to the line is largest early:** L1 minus line by phase: " + ", ".join(f"{p} {gap[p]:+.2f}" for p in PH) + ".",
     f"3. **Weeks 0-2 are the weak spot.** L1 {ph['wk0-2']['model']['mae']:.2f} vs Elo {ph['wk0-2']['elo']['mae']:.2f} vs last-season rating {ph['wk0-2']['last']['mae']:.2f} (two fitted numbers on L1's own prior) vs line {ph['wk0-2']['line']['mae']:.2f}. "
     f"L1 is worse than Elo in wk 0-2 in {_cnt('wk0-2', 0, 0)} of 11 seasons. With neither team having played, L1 {R['depth']['0-0']['model']['mae']:.2f}, Elo {R['depth']['0-0']['elo']['mae']:.2f}, last-season {R['depth']['0-0']['last']['mae']:.2f}. "
     "From week 3 on L1 is at or below Elo in every phase except the conference title games (+0.01).",
     f"4. **Home field is fitted from whatever games exist, unshrunk.** The HFA the solver used on campus games averaged {R['hfa_by_phase']['wk0-2']['hfa_used_mean']:.1f} in wk 0-2 and {R['hfa_by_phase']['wk3-5']['hfa_used_mean']:.1f} in wk 3-5 against {R['hfa_by_phase']['wk10+']['hfa_used_mean']:.1f} in wk 10+ (week 2 alone {R['hfa_by_week']['2']:.1f}); "
     f"it is exactly 0 on the first day of a season. Campus-game bias: wk 0-2 {R['hfa_by_phase']['wk0-2']['campus_bias']:+.2f}, wk 3-5 {R['hfa_by_phase']['wk3-5']['campus_bias']:+.2f}, wk 10+ {R['hfa_by_phase']['wk10+']['campus_bias']:+.2f}; all weeks {sd['campus']['bias']:+.2f}. "
     f"Predicting the same games with the previous season's final HFA (ratings not refit) gives bias {R['hfa_swap']['all']['bias_prev']:+.2f} and MAE {R['hfa_swap']['all']['mae_prev_season_hfa']:.2f} vs {R['hfa_swap']['all']['mae_fitted']:.2f}; in wk 0-2 {R['hfa_swap']['wk0-2']['mae_prev_season_hfa']:.2f} vs {R['hfa_swap']['wk0-2']['mae_fitted']:.2f}. This is an approximation, not a tested fix.",
     f"5. **FBS-v-FCS is the worst-served slice.** {R['pooled_fcs']['model']['n']} pooled games: L1 MAE {R['pooled_fcs']['model']['mae']:.2f} vs closing line {R['pooled_fcs']['line']['mae']:.2f}, bias {R['pooled_fcs']['model']['bias']:+.2f} (L1 under-predicts FBS margins; week 1 {R['fcs_week']['1']['bias']:+.1f}), "
     f"straight-up {100 * R['pooled_fcs']['model']['su']:.1f}% vs {100 * R['pooled_fcs']['line']['su']:.1f}%. {sum(R['fcs_week'][w]['n'] for w in ('1', '2', '3'))} of {R['pooled_fcs']['model']['n']} are in weeks 1-3, when the shared FCS level is fitted from few or no FCS games (it is 0 = an average FBS team on the first day). Plausible mechanism; not isolated here.",
     f"6. **Probabilities:** L1's Brier edge over Elo ({R['decomp_common']['model']['brier'] - R['decomp_common']['elo']['brier']:+.4f}) is resolution (RES {R['decomp_common']['model']['res'] - R['decomp_common']['elo']['res']:+.4f}); reliability is marginally worse (REL {R['decomp_common']['model']['rel'] - R['decomp_common']['elo']['rel']:+.4f}). "
     "One σ for every game: early-season (wk 0-5) deciles are off by up to 0.07 (both tails less extreme than the outcomes), late-season by up to 0.05.",
     "7. **Constants were tuned on late-season games only.** V0-2's objective is MAE on wk ≥ 10, title and postseason games (3,413 games in the pooled set); the 5,138 earlier-week games here were not in any tuning objective. The grid is flat at the top: the 8 best grid points span 12.819-12.824 (`cr0_runs.md`).", ""]
L += F
L += ["## 1. Headline: FBS-v-FBS, all weeks, 11 seasons", ""] + met_rows(P)
pc_ = R["paired_common"]
L += ["", "Paired per-game differences (same 8,551 games; ± is 1 SE per game; negative MAE/Brier = L1 better):", "",
      "| L1 v0 minus | MAE | Brier |", "|---|---|---|"]
for k in ("elo", "last", "hfa", "line"):
    d = pc_[f"model-{k}"]
    L.append(f"| {NM[k]} | {sgn(d['d_mae'], 3)} ± {d['se_mae']:.3f} | {sgn(d['d_brier'], 4)} ± {d['se_brier']:.4f} |")
sw = R["season_wins_mae"]
L += ["", f"Seasons (of 11) where L1 v0 has lower MAE than: Elo {len(sw['elo'])} ({', '.join(map(str, sw['elo']))}); "
      f"last-season rating {len(sw['last'])}; HFA only {len(sw['hfa'])}; closing line {len(sw['line'])}.", "",
      "**2020 alone** (FBS-v-FBS, not pooled):", ""] + met_rows({k: R["per_season"]["2020"][k] for k in NM})
w20 = R["pooled_with_2020"]
L += ["", f"With 2020 added to the pool: L1 v0 MAE {f2(w20['model']['mae'])}, Elo {f2(w20['elo']['mae'])}, closing line {f2(w20['line']['mae'])}.", ""]

L += ["## 2. By season (FBS-v-FBS, all weeks)", "",
      "| Season | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | RMSE L1 | Bias L1 | SU L1 | SU line | Brier L1 | Brier Elo | Brier line |",
      "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for y in SEAS:
    b = R["per_season"][y]
    nm = y + (" (apart)" if y == "2020" else "")
    L.append(f"| {nm} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['elo']['mae'])} | {f2(b['last']['mae'])} | {f2(b['hfa']['mae'])} | "
             f"{f2(b['line']['mae'])} | {f2(b['model']['rmse'])} | {sgn(b['model']['bias'])} | {pc(b['model']['su'])} | {pc(b['line']['su'])} | "
             f"{f4(b['model']['brier'])} | {f4(b['elo']['brier'])} | {f4(b['line']['brier'])} |")
L.append(f"| **Pooled (11)** | {P['model']['n']} | {f2(P['model']['mae'])} | {f2(P['elo']['mae'])} | {f2(P['last']['mae'])} | {f2(P['hfa']['mae'])} | "
         f"{f2(P['line']['mae'])} | {f2(P['model']['rmse'])} | {sgn(P['model']['bias'])} | {pc(P['model']['su'])} | {pc(P['line']['su'])} | "
         f"{f4(P['model']['brier'])} | {f4(P['elo']['brier'])} | {f4(P['line']['brier'])} |")
L.append("")

PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
L += ["## 3. By phase (FBS-v-FBS)", "", "Pooled 11 seasons. MAE per predictor; bias, SU and Brier for L1 v0.", "",
      "| Phase | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | RMSE L1 | Bias L1 | SU L1 | SU Elo | SU line | Brier L1 | Brier Elo | Brier line |",
      "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for p in PH:
    b = R["phase"][p]
    L.append(f"| {p} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['elo']['mae'])} | {f2(b['last']['mae'])} | {f2(b['hfa']['mae'])} | {f2(b['line']['mae'])} | "
             f"{f2(b['model']['rmse'])} | {sgn(b['model']['bias'])} | {pc(b['model']['su'])} | {pc(b['elo']['su'])} | {pc(b['line']['su'])} | "
             f"{f4(b['model']['brier'])} | {f4(b['elo']['brier'])} | {f4(b['line']['brier'])} |")
L += ["", "2020 alone:", "",
      "| Phase | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | Bias L1 | SU L1 |", "|---|---|---|---|---|---|---|---|---|"]
for p in PH:
    b = R["phase_2020"][p]
    if b["model"]:
        L.append(f"| {p} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['elo']['mae'])} | {f2(b['last']['mae'])} | {f2(b['hfa']['mae'])} | {f2(b['line']['mae'])} | {sgn(b['model']['bias'])} | {pc(b['model']['su'])} |")
L += ["", "Model MAE by season and phase (n in brackets); Elo MAE in the second table. Per-season-by-week figures: `cr0_season_week.csv`.", "",
      "| Season | " + " | ".join(PH) + " |", "|---|" + "---|" * len(PH)]
for y in SEAS:
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | " + " | ".join(
        "–" if R["season_phase_mae"][y][p] is None else f"{R['season_phase_mae'][y][p]['mae']:.2f} ({R['season_phase_mae'][y][p]['n']})" for p in PH) + " |")
L += ["", "Model MAE minus Elo MAE (negative = L1 better):", "", "| Season | " + " | ".join(PH) + " |", "|---|" + "---|" * len(PH)]
for y in SEAS:
    cells = []
    for p in PH:
        a, e = R["season_phase_mae"][y][p], R["season_phase_mae_elo"][y][p]
        cells.append("–" if a is None or e is None else f"{a['mae'] - e['mae']:+.2f}")
    L.append(f"| {y}{' (apart)' if y == '2020' else ''} | " + " | ".join(cells) + " |")

L += ["", "## 4. By week (regular season; 99 = postseason), pooled 11 seasons, FBS-v-FBS", "",
      "| Week | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | Bias L1 | SU L1 | Mean HFA the fit used on campus games |", "|---|---|---|---|---|---|---|---|---|---|"]
for w, b in R["week"].items():
    L.append(f"| {w} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['elo']['mae'])} | {f2(b['last']['mae'])} | {f2(b['hfa']['mae'])} | {f2(b['line']['mae'])} | "
             f"{sgn(b['model']['bias'])} | {pc(b['model']['su'])} | {('%.2f' % R['hfa_by_week'][w]) if w in R['hfa_by_week'] else '–'} |")
L += ["", "Final-season HFA of each season's fit (what `CFBTeamRating.hfa` stores): " + ", ".join(f"{y} {v:.2f}" for y, v in R["hfa_final"].items()) + ".", ""]

L += ["### By number of games the two teams had played (min of the two; FBS-v-FBS, pooled)", "",
      "| Games played before | n | MAE L1 | MAE Elo | MAE last-season | MAE line |", "|---|---|---|---|---|---|"]
for k, b in R["depth"].items():
    L.append(f"| {k} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['elo']['mae'])} | {f2(b['last']['mae'])} | {f2(b['line']['mae'])} |")

L += ["", "## 5. By |predicted margin| bucket (pooled, FBS-v-FBS)", "",
      "Favourite bias = mean(sign(pred)·(actual − pred)); positive = favourites did better than the model said.", "",
      "| |pred| | n | MAE L1 | MAE line (same games with a line) | Favourite bias | Favourite wins | Mean |actual| |", "|---|---|---|---|---|---|---|"]
for k, b in R["bucket"].items():
    L.append(f"| {k} | {b['n']} | {f2(b['mae'])} | {f2(b['mae_line'])} | {sgn(b['fav_bias'])} | {pc(b['su'])} | {f2(b['mean_abs_actual'])} |")

L += ["", "## 6. FBS-v-FCS, apart", "",
      f"{R['pooled_fcs']['model']['n']} pooled games (home side is FBS in all but 3 of all 1,415 FBS-v-FCS rows). No Elo mapping (Elo present on 21). "
      "Win probabilities here are not comparable to the FBS-v-FBS ones (almost every game is a ~97% favourite).", ""]
L += met_rows(R["pooled_fcs"], ("model", "last", "hfa", "line"))
L += ["", "By phase:", "", "| Phase | n | MAE L1 | MAE last-season | MAE line | Bias L1 | SU L1 |", "|---|---|---|---|---|---|---|"]
for p in PH:
    b = R["phase_fcs"][p]
    if b["model"]:
        L.append(f"| {p} | {b['model']['n']} | {f2(b['model']['mae'])} | {f2(b['last']['mae'])} | {f2(b['line']['mae'])} | {sgn(b['model']['bias'])} | {pc(b['model']['su'])} |")
L += ["", "By week:", "", "| Week | n | Mean predicted FBS margin | Mean actual | Bias | MAE L1 | MAE line (n) |", "|---|---|---|---|---|---|---|"]
for w, b in R["fcs_week"].items():
    L.append(f"| {w} | {b['n']} | {b['pred_mean']:.1f} | {b['actual_mean']:.1f} | {sgn(b['bias'], 1)} | {b['mae']:.1f} | {f2(b['line_mae'])} ({b['line_n']}) |")
L += ["", "By |predicted margin| bucket:", "", "| |pred| | n | MAE L1 | MAE line | Favourite bias | Favourite wins | Mean |actual| |", "|---|---|---|---|---|---|---|"]
for k, b in R["bucket_fcs"].items():
    L.append(f"| {k} | {b['n']} | {f2(b['mae'])} | {f2(b['mae_line'])} | {sgn(b['fav_bias'])} | {pc(b['su'])} | {f2(b['mean_abs_actual'])} |")
L += ["", "Per season (FBS-v-FCS): " + "; ".join(f"{y}: n {R['per_season_fcs'][y]['model']['n']}, MAE {f2(R['per_season_fcs'][y]['model']['mae'])} (line {f2(R['per_season_fcs'][y]['line']['mae'])}), bias {sgn(R['per_season_fcs'][y]['model']['bias'], 1)}" for y in SEAS if R['per_season_fcs'][y]['model']) + ".", ""]

L += ["## 7. Calibration (Φ(pred/σ), equal-count deciles of P(home win), pooled FBS-v-FBS)", "",
      "| Decile | L1 pred | L1 obs | L1 gap | Elo pred | Elo obs | Elo gap | Line pred | Line obs | Line gap |", "|---|---|---|---|---|---|---|---|---|---|"]
for i in range(10):
    m, e, l = R["calibration"]["model"][i], R["calibration"]["elo"][i], R["calibration"]["line"][i]
    L.append(f"| {i + 1} | {m['pred']:.3f} | {m['obs']:.3f} | {m['gap']:+.3f} | {e['pred']:.3f} | {e['obs']:.3f} | {e['gap']:+.3f} | {l['pred']:.3f} | {l['obs']:.3f} | {l['gap']:+.3f} |")
L += ["", "L1 v0 by period (deciles within each group, same σ): early = wk 0-5, late = wk 10+, CCG, bowls, CFP.", "",
      "| Decile | Early pred | Early obs | Early gap | Late pred | Late obs | Late gap |", "|---|---|---|---|---|---|---|"]
for i in range(10):
    a, b = R["calibration_early"][i], R["calibration_late"][i]
    L.append(f"| {i + 1} | {a['pred']:.3f} | {a['obs']:.3f} | {a['gap']:+.3f} | {b['pred']:.3f} | {b['obs']:.3f} | {b['gap']:+.3f} |")

D = R["decomp_common"]
L += ["", "## 8. Brier: reliability and resolution (pooled 8,551 FBS-v-FBS games with Elo and a line)", "",
      "Murphy decomposition on 10 equal-count bins of the forecast: **Brier = REL − RES + UNC + WITHIN**, where REL (reliability, lower is better) is "
      "the squared gap between forecast and observed frequency, RES (resolution, higher is better) is how far the bins' observed frequencies "
      "spread from the base rate, UNC is the base-rate variance (same for every predictor), WITHIN is the forecast variance inside bins "
      "(the binning remainder). The identity holds exactly for the binned forecast; the column `Brier` is the unbinned score.", "",
      "| Predictor | Brier | REL | RES | UNC | WITHIN | REL − RES |", "|---|---|---|---|---|---|---|"]
for k in ("model", "elo", "elo_raw", "line", "last", "hfa"):
    d = D[k]
    nm = {"elo_raw": "Elo, own logistic (unmapped)"}.get(k, NM.get(k, k))
    L.append(f"| {nm} | {d['brier']:.4f} | {d['rel']:.4f} | {d['res']:.4f} | {d['unc']:.4f} | {d['within']:.4f} | {d['rel'] - d['res']:+.4f} |")
dm, de, dl = D["model"], D["elo"], D["line"]
L += ["", f"L1 v0 minus Elo: Brier {dm['brier'] - de['brier']:+.4f}; REL {dm['rel'] - de['rel']:+.4f} (L1 slightly less reliable); RES {dm['res'] - de['res']:+.4f} (L1 more resolving). "
      f"L1 v0 minus closing line: Brier {dm['brier'] - dl['brier']:+.4f}; REL {dm['rel'] - dl['rel']:+.4f}; RES {dm['res'] - dl['res']:+.4f}.", ""]

L += ["## 9. Home field, early-season fit, prior and OT diagnostics", "",
      "**HFA the solver used on campus games vs the outcome, by phase** (pooled, FBS-v-FBS campus games). The solver fits HFA by least "
      "squares, unpenalised, on the games before the cutoff; with no games it is exactly 0. 'Swap' replaces it by the previous season's "
      "final fitted HFA in the prediction only (ratings not refit, so approximate).", "",
      "| Phase | campus n | mean HFA used | bias, fitted HFA | bias, prev-season HFA | MAE, fitted HFA | MAE, prev-season HFA |", "|---|---|---|---|---|---|---|"]
for p in PH + ["all"]:
    h = R["hfa_swap"][p]
    used = R["hfa_by_phase"][p]["hfa_used_mean"] if p in R["hfa_by_phase"] else None
    L.append(f"| {p} | {h['n']} | {f2(used)} | {sgn(h['bias_fitted'])} | {sgn(h['bias_prev'])} | {f2(h['mae_fitted'])} | {f2(h['mae_prev_season_hfa'])} |")
L += ["", f"Site: campus games bias {sgn(R['site']['campus']['bias'])} (n {R['site']['campus']['n']}, MAE {f2(R['site']['campus']['mae'])}); "
      f"neutral-site games bias {sgn(R['site']['neutral']['bias'])} (n {R['site']['neutral']['n']}, MAE {f2(R['site']['neutral']['mae'])}; the 'home' label is arbitrary there). "
      f"Overtime games (FBS-v-FBS, pooled): {R['ot']['ot_games_fbs']} of {R['ot']['n']}, L1 MAE {f2(R['ot']['mae_ot'])} (OT margins are the final score).", "",
      "**Prior coverage** (FBS-v-FBS games where a team has no previous-season rating row; its prior is 0 = an average FBS team):", "",
      "| Season | games | both teams had a prior | games with a no-prior team | FBS teams promoted from FCS | FBS teams absent last season | promoted teams: mean (actual − pred) from their side, games vs FBS (n) |", "|---|---|---|---|---|---|---|"]
for y in SEAS:
    pr, po = R["prior"][y], R["promoted"][y]
    L.append(f"| {y} | {pr['games']} | {pr['both_have_prior']} | {pr['no_prior_side_games']} | {po['promoted_from_fcs']} | {po['fbs_without_any_prior_row']} | "
             f"{'–' if po['promoted_mean_resid'] is None else sgn(po['promoted_mean_resid'], 1)} ({po['promoted_games_vs_fbs']}) |")
L += ["", "Baseline mappings (in-fold OLS coefficients, e.g. held-out 2023) are in `cr0_baseline_coefs.json`.", ""]
(OUT / "cr0_errors.md").write_text("\n".join(L) + "\n")

# ═══════════════════════════ cr0_data.md ═══════════════════════════════════
YRS = list(range(2005, 2027))
G, GC = C["games"], C["games_cols"]


def row(d, y, i, default="–"):
    v = d.get(str(y))
    return default if v is None or i >= len(v) or v[i] is None else str(v[i])


M = ["# CR-0: CFB data inventory, per season 2005-2026", "",
     "Source: local macfax Postgres (read-only) and the CFBD raw cache `~/.cache/macfax/cfb/cfbd/`; script `evidence/C1/cr0/cr0_census.py`, "
     "output `cr0_census.json`. The local DB is not prod. **2005-2013: nothing is stored; the only pre-2014 object anywhere is the raw CFBD "
     "`/games` response for 2013 (848 FBS-involved games, used as the 2014 prior seed and never written to the DB).** `–` = none. Season = start year.", "",
     "## 1. Games", "",
     "| Season | Games | Completed | FBS-v-FBS | FBS-v-FCS | Neutral | OT | Conf. title | Postseason | Completed w/o score | Not completed |",
     "|---|---|---|---|---|---|---|---|---|---|---|"]
for y in YRS:
    if str(y) in G:
        v = G[str(y)]
        M.append(f"| {y} | {v[0]} | {v[1]} | {v[2]} | {v[3]} | {v[4]} | {v[5]} | {v[6]} | {v[7]} | {v[9]} | {v[10]} |")
    else:
        M.append(f"| {y} | " + " | ".join(["–"] * 10) + " |")
M += ["", "Teams per season with a level (`CFBTeamSeason`): " + "; ".join(f"{y}: {C['teams'][str(y)][0]} FBS, {C['teams'][str(y)][1]} FCS" for y in YRS if str(y) in C["teams"]) +
      ". FCS rows exist only for teams that played an FBS team (no FCS-v-FCS games are stored). 2020 stores 16 FCS teams (most FCS schools did not play fall 2020); 2026 is in progress (40 games not completed at the census date). 2024 has 1 game not completed.", ""]
M += ["## 2. Plays, drives and the play-by-play integrity check", "",
      "`CFBGamePlayCheck` derives each game's score from its plays and compares it with the final (`matches_final`); a game that fails is **flagged** and its cause stored. "
      "Source is CFBD plays unless CFBD fails the check and ESPN's feed is used.", "",
      "| Season | Games with plays | Plays | Drives | Check rows | Match final | Flagged | CFBD-sourced | ESPN-sourced | FBS-v-FBS completed with no check row |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for y in YRS:
    s = str(y)
    if s in C["plays"]:
        ck = C["checks"][s]
        M.append(f"| {y} | {C['plays'][s][0]} | {C['plays'][s][1]} | {C['drives'][s][0]} | {ck[0]} | {ck[1]} | {ck[2]} | {ck[3]} | {ck[4]} | {C['fbs_games_without_check'].get(s, ['0'])[0]} |")
    else:
        M.append(f"| {y} | " + " | ".join(["–"] * 9) + " |")
causes = sorted({c for v in C["flag_causes"].values() for c in v})
short = {c: c.replace("source: ", "") for c in causes}
M += ["", "Flagged games by cause:", "", "| Season | " + " | ".join(short[c] for c in causes) + " |", "|---|" + "---|" * len(causes)]
tot = {c: 0 for c in causes}
for y in YRS:
    s = str(y)
    if s in C["flag_causes"]:
        M.append(f"| {y} | " + " | ".join(str(C["flag_causes"][s].get(c, 0)) for c in causes) + " |")
        for c in causes:
            tot[c] += C["flag_causes"][s].get(c, 0)
M.append("| **Total** | " + " | ".join(str(tot[c]) for c in causes) + " |")
M += ["", "## 3. Lines (closing coverage)", "",
      "`CFBGameLine`: one row per (game, provider). `consensus` is a CFBD provider name; the V0-2 harness takes `consensus` when present and otherwise the **median across providers**, "
      "so the 'closing line' is a different thing before and after 2022 (see the consensus column).", "",
      "| Season | Games with any line | With spread | With `consensus` spread | With over/under | Completed FBS-v-FBS with spread | Providers |", "|---|---|---|---|---|---|---|"]
for y in YRS:
    s = str(y)
    if s in C["lines"]:
        v = C["lines"][s]
        M.append(f"| {y} | {v[0]} | {v[1]} | {v[2]} | {v[3]} | {v[4]} | {v[5]} |")
    else:
        M.append(f"| {y} | " + " | ".join(["–"] * 6) + " |")
M += ["", "The harness (`closing_spreads`) reads the same data from the CFBD cache, not the table; for the 11 pooled seasons every FBS-v-FBS game has a spread (8,551 of 8,551 in `cr0_errors.md`). "
      "The table stores whatever CFBD returned (openers and closes are separate columns; which is the close is CFBD's labelling, not verified here).", ""]
M += ["## 4. CFBD Elo", "",
      "Weekly: `CFBDEloWeekly` (team, season, season type, week, elo), regular-season weeks 0-15 (16 in 2014, 2020, 2024, 2025) plus one postseason snapshot, i.e. weekly. What week 0 means (preseason or the first week) was not checked. "
      "Per game: `CFBDGameElo` pregame and postgame Elo on the game row.", "",
      "| Season | Weekly rows | Distinct (type, week) | Teams | Regular weeks | Games with both pregame Elo | Completed FBS-v-FBS with Elo | Completed FBS-v-FCS with any Elo |", "|---|---|---|---|---|---|---|---|"]
for y in YRS:
    s = str(y)
    if s in C["elo_weekly"]:
        w, g = C["elo_weekly"][s], C["elo_game"].get(s, ["–", "–", "–"])
        M.append(f"| {y} | {w[0]} | {w[1]} | {w[2]} | {w[3]}-{w[4]} | {g[0]} | {g[1]} | {g[2]} |")
    else:
        M.append(f"| {y} | " + " | ".join(["–"] * 7) + " |")
M += ["", "## 5. Team inputs: recruiting, talent, returning production, transfers, rosters", "",
      "`recruits` are keyed by signing class (`year`), not by season; the recruit counts below are the class of that year. Talent rows (`CFBTeamTalent`, CFBD `/talent`): none for 2014, 157 rows for 2017, and only 134-138 rows from 2024 on (FBS teams only; earlier seasons list 217-233 teams). "
      "Returning production is CFBD's (PPA-based), cross-check only. Transfers (portal) start 2021. Rosters are `CFBRosterEntry` (player-season).", "",
      "| Season | Team recruiting rows | Recruits in class (with team / with athlete id) | Talent rows | Returning production rows | Transfers (with destination team) | Roster rows (teams) |", "|---|---|---|---|---|---|---|"]
for y in YRS:
    s = str(y)
    rc, tl, rp = C["recruits"].get(s), C["talent"].get(s), C["returning"].get(s)
    tr, ro, rt = C["transfers"].get(s), C["roster"].get(s), C["recruiting_team"].get(s)
    M.append(f"| {y} | {rt[0] if rt else '–'} | {(str(rc[0]) + ' (' + str(rc[1]) + ' / ' + str(rc[2]) + ')') if rc else '–'} | {tl[0] if tl else '–'} | "
             f"{rp[0] if rp else '–'} | {(str(tr[0]) + ' (' + str(tr[1]) + ')') if tr else '–'} | {(str(ro[0]) + ' (' + str(ro[1]) + ')') if ro else '–'} |")
M += ["", "## 6. Game-level stats, polls, coaches", "",
      "| Season | Player game-stat rows (games) | Team game-stat rows (games) | Poll rows (weeks, polls) |", "|---|---|---|---|"]
for y in YRS:
    s = str(y)
    ps, ts, po = C["player_stats"].get(s), C["team_stats"].get(s), C["polls"].get(s)
    M.append(f"| {y} | {(str(ps[0]) + ' (' + str(ps[1]) + ')') if ps else '–'} | {(str(ts[0]) + ' (' + str(ts[1]) + ')') if ts else '–'} | {(str(po[0]) + ' (' + str(po[1]) + ', ' + str(po[2]) + ')') if po else '–'} |")
M += ["", f"**Coaches: none.** No coach table or model exists (`cfb_*` tables with 'coach' in the name: {C['coach_tables'] or 'none'}), and no `/coaches` response is in the CFBD cache. "
      "Cached endpoints (all 2014-2026 unless noted): " + ", ".join(f"`{k}`" + (" (2013-2026)" if k == "games" else "" if len(v) > 1 else " (no year)") for k, v in C["cache"].items()) + ".", ""]
M += ["## 7. Venues: coordinates and elevation", "",
      "`CFBVenue` has latitude, longitude, elevation, timezone, dome and grass. Columns: completed games, with a venue row, with latitude/longitude, with elevation, with a timezone.", "",
      "| Season | Completed games | With venue | With lat/lon | With elevation | With timezone |", "|---|---|---|---|---|---|"]
for y in YRS:
    s = str(y)
    v = C["venues"].get(s)
    M.append(f"| {y} | " + (" | ".join(str(x) for x in v) if v else " | ".join(["–"] * 5)) + " |")
vt = C["venue_totals"]
M += ["", f"Venue table: {vt[0]} venues; {vt[1]} with coordinates, {vt[2]} with elevation, {vt[3]} with a timezone, {vt[4]} with a dome flag. "
      "Elevation is 'as CFBD reports it'. It is present for under half of all venue rows, but the venues that host games carry it: 99% or more of completed games each season have a venue with coordinates and with elevation (99.2% to 100% by season).", ""]
M += ["## 8. Stored ratings", "", "`CFBTeamRating`: " + ", ".join(f"{y}: {v[0]} rows" for y, v in C["team_rating_rows"].items()) +
      ". Backtest ratings are computed in memory; only 2026 ratings are stored (model `l1-v0`, two as-of dates: 2026-12-08 and 2026-12-15, 238 teams each).", ""]
(OUT / "cr0_data.md").write_text("\n".join(M) + "\n")
print("rendered")
