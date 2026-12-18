"""Render evidence/C1/cr2b3_results.md from cr2b3_report.json (in evidence/C1/cr2b3/).

    python docs/model_status/evidence/C1/cr2b3/cr2b3_render.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "cr2b3_report.json").read_text())
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
L = []


def w(x=""):
    L.append(x)


def tbl(head, rows):
    w("| " + " | ".join(str(h) for h in head) + " |")
    w("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        w("| " + " | ".join(str(c) for c in r) + " |")
    w()


def pd(p, d=3):
    return "–" if not p else f"{p['d_mae']:+.{d}f} ± {p['se']:.{d}f}"


def f(x, d=3, sign=False):
    return "–" if x is None else (f"{x:+.{d}f}" if sign else f"{x:.{d}f}")


def cell(m, key, d=3, sign=False):
    return f(m.get(key), d, sign) if m else "–"


r = R["rule"]
fit = R["fit"]["rec"]
fitT = R["fit"]["tal"]
g = R["gap"]
T = R["sens_talent"]
TESTS = [2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025]
P = R["pooled_fb"]

w("# C1 CR-2b-3: a recruiting level term on the MC prior, walk-forward (post-hoc)")
w()
w("Pre-registration: `docs/model_status/prereg/C1_CR2b3_recruiting.md` (commit `1b5caa6`, before any result). **Post-hoc**: the term was chosen after CR-2b-2 "
  "showed that recruiting carried D-s's gain; the 2014-2025 walk-forward is not an independent test, 2026 is. Harness `evidence/C1/cr2b3/cr2b3_run.py` "
  "(runs the CR-2a harness unchanged; read-only DB, CFBD cache only: **0 CFBD requests**); this file from `cr2b3_render.py`. Baseline = MC (CR-2a). "
  f"γ = 0 reproduces CR-2a's `pred_MC` (max {R['gamma0_vs_mc']:.1e}); the recomputed recruiting feature matches CR-2b-1's CSV (max {R['csv_check']:.0e}, the CSV's rounding). "
  "Rule sample: FBS-v-FBS, as-of every game, walk-forward tests 2017-2019 + 2021-2025 (γ fit on earlier counted seasons only, first fit 2014-2016); "
  "2020 apart; 2026 confirmation. ± = paired game SE.")
w()
w("## Verdict")
w()
w(f"- **R passes the pre-registered rule, narrowly, on the pooled clause.** Prior = MC + γ·z (z = within-season z-score of the 4-class recruiting mean), "
  f"γ ≈ **{fit['full']['gamma']:.2f}** rating points per SD. Walk-forward pooled ΔMAE vs MC **{pd(r['pooled'])}** ({abs(r['pooled']['d_mae']) / r['pooled']['se']:.2f} SE; "
  f"block {r['block']['mean']:+.3f} ± {r['block']['se']:.3f}, better in {r['block']['better']}/{r['block']['seasons']} seasons). MAE {f(P['MC']['mae'])} → {f(P['R']['mae'])}; "
  f"Brier {f(P['MC']['brier'], 4)} → {f(P['R']['brier'], 4)} ({pd(r['pooled'])[:0]}{r['pooled'].get('d_brier', 0):+.5f} ± {r['pooled'].get('se_brier', 0):.5f}).")
w(f"- γ is **interior** in every fit (full sample {fit['full']['gamma']}, walk-forward folds {min(p['gamma'] for p in fit['wf'].values())}-{max(p['gamma'] for p in fit['wf'].values())}, "
  f"LOSO folds {min(p['gamma'] for p in fit['loso'].values())}-{max(p['gamma'] for p in fit['loso'].values())}; grid {fit['grid'][0]} to {fit['grid'][1]}, not widened).")
w(f"- **2026 confirmed**: {pd(r['c2026'])} vs MC (rule: ≤ +1 SE), 775 FBS-v-FBS games through {R['n2026']['last']}.")
w(f"- The weeks 0-2 clause fails (weeks 0-2 {pd(r['phase']['wk0-2'])} is a 2.9 SE gain, but **{', '.join(r['phases_worse_1se'])}** are worse by > 1 SE); the pass rests on the pooled clause.")
w(f"- **Where it works:** weeks 0-2 MAE {f(R['phase_fb']['wk0-2']['MC']['mae'])} → {f(R['phase_fb']['wk0-2']['R']['mae'])}, week-1 bias {R['bias_by_week']['MC']['1']:+.2f} → {R['bias_by_week']['R']['1']:+.2f} "
  f"(oracle {R['bias_by_week']['oracle']['1']:+.2f}), week 2 {R['bias_by_week']['MC']['2']:+.2f} → {R['bias_by_week']['R']['2']:+.2f}.")
w(f"- **Where it does not:** bowl {pd(r['phase']['bowl'])} (2.0 SE worse), weeks 6-9 {pd(r['phase']['wk6-9'])}; 2020 {pd(R['season_paired']['2020'])} (worse); FBS-v-FCS "
  f"{pd(R['fcs_paired'])}; and the gain fades: by season {', '.join(f'{y} {R['season_paired'][str(y)]['d_mae']:+.3f}' for y in (2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025))}. "
  f"Each season's own best γ (descriptive) falls to {fit['own']['2024']} (2024) and {fit['own']['2025']} (2025) from about 2 earlier; the walk-forward γ drifts up to 1.75 in 2024-2025 on older data.")
w(f"- **Oracle gap closed** (2017-2025 walk-forward, FBS-v-FBS): MC {100 * g['pooled']['MC']['total']:.1f}% → R {100 * g['pooled']['R']['total']:.1f}% (+{100 * g['pooled']['R']['over_MC']:.1f}); "
  f"weeks 0-2 {100 * g['wk0-2']['MC']['total']:.1f}% → {100 * g['wk0-2']['R']['total']:.1f}% (+{100 * g['wk0-2']['R']['over_MC']:.1f}); 2026 {100 * R['gap_2026']['pooled']['MC']['total']:.1f}% → "
  f"{100 * R['gap_2026']['pooled']['R']['total']:.1f}% (+{100 * R['gap_2026']['pooled']['R']['over_MC']:.1f}). Small beside the oracle's {pd(R['c2026_paired']['fb']['oracle'])[:0]}-0.83 on 2026.")
w(f"- **Talent instead of recruiting** (sensitivity, no choosing): same shape, slightly weaker: on 2018-2025 T {pd(T['T_vs_MC'])} vs R {pd(T['R_vs_MC'])} on the same games "
  f"(T − R {pd(T['T_vs_R'])}); 2026 T {pd(T['T26'])}. Within a season the two z-scores correlate {min(T['corr_z'].values()):.2f}-{max(T['corr_z'].values()):.2f}, so they are one signal here.")
w()

w("## Rule")
w()
tbl(["clause", "result"], [
    ["pooled walk-forward ΔMAE vs MC (> 2 SE better)", f"{pd(r['pooled'])} → {'yes' if r['pooled_gt_2se'] else 'no'} ({abs(r['pooled']['d_mae']) / r['pooled']['se']:.2f} SE)"],
    ["weeks 0-2 > 2 SE better, no phase worse > 1 SE", f"{pd(r['phase']['wk0-2'])}; worse: {', '.join(r['phases_worse_1se']) or 'none'} → {'yes' if r['wk02_clause'] else 'no'}"],
    ["γ interior (full, walk-forward, LOSO)", "yes" if r["interior"] else f"no: {r['edge'] if 'edge' in r else ''}"],
    ["2026 R − MC ≤ +1 SE", f"{pd(r['c2026'])} → {'yes' if r['c2026_ok'] else 'no'}"],
    ["**pass**", "**yes**" if r["pass"] else "no"]])
w("Paired ΔMAE vs MC by phase (walk-forward tests): " + "; ".join(f"{p} {pd(r['phase'][p])}" for p in PH) + ".")
w()

w("## γ (rating points per SD of recruiting)")
w()
rows = []
for y in [2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]:
    s = str(y)
    rows.append([y, fit["wf"].get(s, {}).get("gamma", "–"), "+".join(str(t)[2:] for t in fit["wf"][s]["fit"]) if s in fit["wf"] else "–",
                 fit["loso"].get(s, {}).get("gamma", "–"), fit["own"].get(s, "–"), pd(R["season_paired"].get(s)), pd(R["season_paired_loso"].get(s))])
tbl(["season", "walk-forward γ", "fit seasons", "LOSO γ", "own best γ (in-sample)", "R_wf − MC", "R_loso − MC"], rows)
w(f"Full sample (11 counted seasons): γ = {fit['full']['gamma']}. 2020 and 2026 are fit on all counted seasons before them (2026: all 11). Own best γ is that single season's optimum, descriptive only.")
w()
w(f"Nested LOSO (comparison): 8 test seasons {pd(R['loso_tests8']['R_loso_vs_MC'])}; all 11 counted seasons {pd(R['loso_counted11']['R_loso_vs_MC'])} "
  f"(block {R['loso_counted11']['block']['mean']:+.3f} ± {R['loso_counted11']['block']['se']:.3f}, {R['loso_counted11']['block']['better']}/11 better). "
  f"LOSO vs walk-forward on the 8 tests: {pd(R['loso_vs_wf_tests8'], 4)}: using future seasons in the fit buys nothing, because γ is nearly constant across folds.")
w()

w("## MAE, bias, Brier (FBS-v-FBS)")
w()
K = ["base", "oracle", "MC", "R", "R_loso", "T", "line"]
NAME = {"base": "baseline (CR-2a)", "oracle": "oracle (leaky)", "MC": "MC", "R": "R walk-forward", "R_loso": "R nested LOSO", "T": "T talent (sens.)", "line": "closing line"}
tbl(["2017-2025 tests", "n", "MAE", "bias", "Brier", "wk0-2 MAE", "wk0-2 bias", "wk0-2 Brier"],
    [[NAME[k], P[k]["n"], f(P[k]["mae"]), f(P[k]["bias"], 2, True), cell(P[k], "brier", 4), f(R["phase_fb"]["wk0-2"][k]["mae"]),
      f(R["phase_fb"]["wk0-2"][k]["bias"], 2, True), cell(R["phase_fb"]["wk0-2"][k], "brier", 4)] for k in K])
w("T's rows cover 2018-2025 only (2017 has no talent walk-forward), so its pooled numbers are on fewer games than the others; the like-for-like comparison is in the sensitivity section.")
w()
for metric, key, d, sg in (("MAE", "mae", 3, False), ("bias", "bias", 2, True), ("Brier", "brier", 4, False)):
    w(f"**By phase: {metric}**")
    w()
    tbl(["predictor"] + PH, [[NAME[k]] + [cell(R["phase_fb"][p][k], key, d, sg) for p in PH] for k in ["base", "oracle", "MC", "R", "R_loso", "line"] if not (key == "brier" and k in ("base", "oracle", "line"))])
w("**By season (MAE | bias | Brier; 2014-2016 are fit-only, no walk-forward R; 2020 and 2026 apart)**")
w()
SS = R["season_fb"]
rows = []
for y in ["2014", "2015", "2016"] + [str(x) for x in TESTS] + ["2020", "2026"]:
    s = SS[y]
    rows.append([y, s["MC"]["n"], f(s["MC"]["mae"]), cell(s["R"], "mae"), f(s["oracle"]["mae"]), cell(s["MC"], "bias", 2, True), cell(s["R"], "bias", 2, True),
                 cell(s["MC"], "brier", 4), cell(s["R"], "brier", 4), pd(R["season_paired"].get(y)) if y in R["season_paired"] else "–"])
tbl(["season", "n", "MC MAE", "R MAE", "oracle MAE", "MC bias", "R bias", "MC Brier", "R Brier", "R − MC"], rows)
w("**Bias by week, weeks 0-5 (predicted − actual; 2017-2025 tests)**")
w()
bw = R["bias_by_week"]
wks = sorted(bw["MC"], key=int)
tbl(["predictor"] + [f"wk {x}" for x in wks], [[NAME[k]] + [f(bw[k][x], 2, True) for x in wks] for k in ["base", "oracle", "MC", "R", "R_loso"]])
w("**By phase, R − MC:**")
w()
tbl(["phase", "n", "ΔMAE ± SE", "ΔBrier ± SE"], [[p, r["phase"][p]["n"], pd(r["phase"][p]), f"{r['phase'][p].get('d_brier', 0):+.5f} ± {r['phase'][p].get('se_brier', 0):.5f}"] for p in PH])

w("## 2026 confirmation and FBS-v-FCS")
w()
c = R["c2026"]
tbl(["2026", "FBS-v-FBS MAE", "bias", "Brier", "R/T − MC", "FBS-v-FCS MAE"],
    [[NAME[k], f(c["fb"][k]["mae"]), f(c["fb"][k]["bias"], 2, True), cell(c["fb"][k], "brier", 4), pd(R["c2026_paired"]["fb"].get(k)) if k in ("R", "T", "oracle") else "", f(c["fcs"][k]["mae"])] for k in ["base", "oracle", "MC", "R", "T", "line"]])
w("2026 by phase, R − MC: " + "; ".join(f"{p} {pd(R['c2026_phase'][p])}" for p in PH[:5]) + ". 2026 weeks 0-5 bias: " +
  "; ".join(f"{k} " + "/".join(f"{v:+.2f}" for v in R["bias_by_week_2026"][k].values()) for k in ["MC", "R", "oracle"]) + ".")
w()
w(f"FBS-v-FCS walk-forward, R − MC: {pd(R['fcs_paired'])} (not in the rule). 2020 FBS-v-FBS MAE: MC {f(R['y2020']['fb']['MC']['mae'])}, R {f(R['y2020']['fb']['R']['mae'])}. "
  f"Gap to the closing line (positive = worse than the line): MC {pd(R['gap_line']['MC']['wf'])} → R {pd(R['gap_line']['R']['wf'])}; weeks 0-2 {pd(R['gap_line']['MC']['wk02'])} → {pd(R['gap_line']['R']['wk02'])}; 2026 {pd(R['gap_line']['MC']['2026'])} → {pd(R['gap_line']['R']['2026'])}.")
w()

w("## Sensitivity: talent composite instead of recruiting (not a candidate)")
w()
tbl(["2018-2025 tests (same games)", "n", "MAE", "bias", "ΔMAE vs MC", "oracle gap closed", "+ over MC"],
    [[NAME[k], T["pooled"][k]["n"], f(T["pooled"][k]["mae"]), f(T["pooled"][k]["bias"], 2, True), pd(T[f"{k}_vs_MC"]) if k in ("R", "T") else "",
      f"{100 * T['gap']['pooled'][k]['total']:.1f}%" if k in T["gap"]["pooled"] else "", f"{100 * T['gap']['pooled'][k]['over_MC']:.1f}%" if k in T["gap"]["pooled"] else ""] for k in ["base", "oracle", "MC", "R", "T"]])
w(f"T walk-forward γ_T: full {fitT['full']['gamma']}, folds " + ", ".join(f"{y}: {p['gamma']}" for y, p in fitT["wf"].items()) + f" (interior: {fitT['interior']}). Talent has no 2014 rows, so its first fit is 2015-2017 and its first test 2018. "
  f"T by phase vs MC: " + "; ".join(f"{p} {pd(T['phase_T_vs_MC'][p])}" for p in PH) + ".")
w()

w("## Checks and coverage")
w()
cov = R["coverage"]
w("- FBS teams without any rated recruit in the 4 classes (z set to 0): " + (", ".join(f"{y}: {v['no_recruit_rating']}" for y, v in cov.items() if v["no_recruit_rating"]) or "none, every FBS team-season 2014-2026 has recruits") +
  ". Talent missing: " + ", ".join(f"{y}: {v['no_talent']}" for y, v in cov.items() if v["no_talent"]) + " (2014: no talent data at all; 2025: Air Force, Navy).")
w("- Brier σ per test season = SD of that predictor's residuals on its fit seasons (same game class), so no test-season information enters it; MC uses the same fit seasons.")
w("- MC's per-fold constants come from CR-2a's nested LOSO (they used later seasons); they are nearly constant across folds and held fixed for both MC and R, so the comparison isolates γ.")
w(f"- CFBD requests: {R['requests']}.")
w()
w("## Not decided here")
w()
w("Nothing in `L1_V0`, `cfb_rate_l1` or the site changed. R passes a pre-registered rule at 2.15 SE on a post-hoc, partly in-sample question, with a gain that is largest early in the "
  "window and near zero in 2024-2025. A ruling is needed.")

(HERE.parent / "cr2b3_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
