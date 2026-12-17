"""Render evidence/C1/cr2b2_results.md from cr2b2_report.json and cr2b2_preds.npz (both in evidence/C1/cr2b2/).

    python docs/model_status/evidence/C1/cr2b2/cr2b2_render.py
A few cells (D vs C on the same games, bias of D / D-s on their window) are computed here from the stored predictions.
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "cr2b2_report.json").read_text())
Z = np.load(HERE / "cr2b2_preds.npz")
m, s, fb, ph, wk = Z["margin"], Z["season"], Z["fbs_both"], Z["phase"], Z["week"]
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
WIN = [2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025]
WIN_D = [2021, 2022, 2023, 2024, 2025]
ORDER = ["A", "A-s", "B", "B-s", "C", "C-s"]
DV = ["D", "D-s"]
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
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:+.{d}f}" if sign else f"{x:.{d}f}")


def pr(a, b, mask):
    a, b = Z["pred_" + a.replace("|", "_")], Z["pred_" + b.replace("|", "_")]
    d = np.abs(m[mask] - a[mask]) - np.abs(m[mask] - b[mask])
    return {"d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(mask.sum())), "n": int(mask.sum())}


ru, rd = R["rule"], R["rule_D"]
wD = np.isin(s, WIN_D) & fb
dsc = pr("D-s", "C-s", wD)
dc = pr("D", "C", wD)
csd = pr("C-s", "MC", wD)
cand = R["candidate"]

w("# C1 CR-2b-2: does roster information improve the MC preseason prior?")
w()
w("Pre-registration: `docs/model_status/prereg/C1_CR2b2_roster.md` (commit `8f6d4e5`, before any result). Harness `evidence/C1/cr2b2/cr2b2_run.py` "
  "(runs the CR-2a harness unchanged, then fits the variants; read-only DB, CFBD cache only: **0 CFBD requests**); this file from `cr2b2_render.py`. "
  "Baseline = MC (CR-2a), reproduced to 2.6e-6; each variant at a = 1, other coefficients 0, reproduces MC. Features: CR-2b-1 `roster_features.csv`. "
  "Rule sample: FBS-v-FBS, as-of every game, 2017-2019 + 2021-2025 (8 seasons); D / D-s on 2021-2025 only (transfers). ± = paired game SE.")
w()
w("## Verdict")
w()
w(f"- **A, A-s, B, B-s, C, C-s: none passes.** Returning shares and the returning QB add nothing measurable on top of MC (A–B-s: −0.007 to −0.012 ± 0.010-0.012; "
  f"weeks 0-2 slightly worse). Adding talent + recruiting (C-s) gives **{pd(ru['C-s']['pooled'])}** pooled ({abs(ru['C-s']['pooled']['d_mae']) / ru['C-s']['pooled']['se']:.2f} SE: "
  f"short of > 2 SE), weeks 0-2 {pd(ru['C-s']['phase']['wk0-2'])}; 2026 {pd(ru['C-s']['c2026'])}.")
w(f"- **D-s passes on 2021-2025** ({pd(rd['D-s']['pooled'])}, {abs(rd['D-s']['pooled']['d_mae']) / rd['D-s']['pooled']['se']:.2f} SE; interior; 2026 {pd(rd['D-s']['c2026'])}); "
  f"D just misses ({pd(rd['D']['pooled'])}). By the pre-registered rule the **candidate is {cand}** (passes and beats MC on 2021-2025 by > 1 SE).")
w(f"- **But the transfers do not carry it.** On the same 2021-2025 games, D-s − C-s = **{pd(dsc)}** and D − C = {pd(dc)}; C-s alone, fit on 2017-2025, is "
  f"{pd(csd)} vs MC on 2021-2025. The leave-one-out refits put the gain on **recruiting** (the 4-class mean), then the returning offense share; transfer terms "
  "are each ≤ 0.006 of in-sample MAE. What passes is 'talent/recruiting in the portal era', measured on 5 seasons.")
w(f"- Without 2021 (stale rosters; excluded from fit and test): C-s {pd(R['rule_x21']['C-s']['pooled'])} (still short), D-s {pd(R['rule_D_x21']['D-s']['pooled'])} and "
  f"D {pd(R['rule_D_x21']['D']['pooled'])} (both pass). The D pass does not rest on 2021.")
w("- **Era check: the effects are not stable.** Talent and recruiting swap roles between 2017-2019 and 2021-2025 (talent +6.3 → −1.6, recruiting −2.3 → +6.5 points per SD, "
  "z = 2.6 / −2.7; within a season talent and the recruiting mean correlate 0.91-0.97, so their split is not identified), and the scale intercept a falls 1.31 → 0.64. A 2017-2019 fit applied to 2021-2025 is **worse than MC** there "
  "(12.715 vs 12.681). In the portal era the scale coefficients shift too (D-s, 2021-2023 vs 2024-2025: returning offense 0.96 → −0.02).")
g, gd = R["gap"]["pooled"], R["gap_D"]["pooled"]
w(f"- Share of the CR-2a oracle gap closed (2017-2025): MC {100 * g['MC']['total']:.1f}%, C-s {100 * g['C-s']['total']:.1f}% (+{100 * g['C-s']['over_MC']:.1f} over MC). "
  f"2021-2025: MC {100 * gd['MC']['total']:.1f}%, C-s {100 * gd['C-s']['total']:.1f}%, D-s {100 * gd['D-s']['total']:.1f}% (+{100 * gd['D-s']['over_MC']:.1f}).")
w()

w("## Rule by variant")
w()
rows = []
for v in ORDER:
    r = ru[v]
    rows.append([v, "2017-25", pd(r["pooled"]), f"{r['block']['mean']:+.3f} ± {r['block']['se']:.3f} ({r['block']['better']}/{r['block']['seasons']})", pd(r["phase"]["wk0-2"]),
                 ", ".join(r["phases_worse_1se"]) or "none", "yes" if r["interior"] else "no", pd(r["c2026"]), "**PASS**" if r["pass"] else "fail",
                 pd(R["rule_x21"][v]["pooled"]), "PASS" if R["rule_x21"][v]["pass"] else "fail"])
for v in DV:
    r = rd[v]
    rows.append([v, "2021-25", pd(r["pooled"]), f"{r['block']['mean']:+.3f} ± {r['block']['se']:.3f} ({r['block']['better']}/{r['block']['seasons']})", pd(r["phase"]["wk0-2"]),
                 ", ".join(r["phases_worse_1se"]) or "none", "yes" if r["interior"] else "no", pd(r["c2026"]), "**PASS**" if r["pass"] else "fail",
                 pd(R["rule_D_x21"][v]["pooled"]), "PASS" if R["rule_D_x21"][v]["pass"] else "fail"])
tbl(["variant", "window", "Δ MAE vs MC", "block (seasons better)", "wk0-2", "phases worse >1 SE", "interior", "2026", "result", "without 2021", "result"], rows)
w(f"D vs the A–C reference ({R['D_vs_ref']['ref']}, no A–C variant passed) on 2021-2025: D {pd(R['D_vs_ref']['D'])}, D-s {pd(R['D_vs_ref']['D-s'])}. "
  f"Same games, transfers' own increment: D-s − C-s {pd(dsc)}, D − C {pd(dc)}; 2026: D-s − C-s {pd(pr('D-s', 'C-s', (s == 2026) & fb))}.")
w()

w("## Fitted coefficients")
w()
w("Scale terms multiply the MC deviation D_t = μ_MC − mean (a = intercept); level terms (`d:`) are points per within-season SD. k = fade. Full-sample fit "
  "(2017-2025; D: 2021-2025); every fold and widening in `cr2b2_report.json`. No grid widened, no bound hit.")
w()
sel = R["selection"]
for v in ORDER + DV:
    nm = sel[v]["names"]
    full = sel[v]["picks"]["full"]
    folds = [p for y, p in sel[v]["picks"].items() if y != "full"]
    th = np.array([p["theta"] for p in folds])
    w(f"**{v}** (k {full['k']}; fold k: {sorted({p['k'] for p in folds})})")
    w()
    tbl(["", *nm], [["full sample", *[f(x, 3, True) for x in full["theta"]]], ["fold min", *[f(x, 3, True) for x in th.min(0)]],
                    ["fold max", *[f(x, 3, True) for x in th.max(0)]]])

w("## Which features carry the gain")
w()
lo = R["lofo"]
w("Leave-one-feature-out refits at the full-sample k (in-sample, labelled): increase in training MAE when the feature is dropped.")
w()
for v in ("C-s", "D-s"):
    x = lo[v]
    w(f"**{v}** (in-sample MAE {x['full_obj']:.3f}; MC on the same games {x['mc_obj']:.3f})")
    w()
    tbl(["dropped"] + list(x["drop"]), [["Δ MAE"] + [f(d, 4, True) for d in x["drop"].values()]])
w("Ladder (held-out, vs MC, 2017-2025): A " + pd(ru["A"]["pooled"]) + " → B " + pd(ru["B"]["pooled"]) + " → C " + pd(ru["C"]["pooled"]) +
  "; split forms: A-s " + pd(ru["A-s"]["pooled"]) + ", B-s " + pd(ru["B-s"]["pooled"]) + ", C-s " + pd(ru["C-s"]["pooled"]) +
  ". Talent/recruiting is the step that moves; splitting offense/defense adds ≤ 0.005. The returning-defense coefficient is negative in every full-sample split fit "
  "(full sample −0.43 ± 0.19 bootstrap): with offense in the model, more returning defensive production shrinks the prior slightly. Not interpreted further here.")
w()

w("## Era check (step 2)")
w()
for v, e in R["era"].items():
    nm = e["names"]
    eras = list(e["fits"])
    w(f"**{v}** at k {e['k']}; θ ± game-bootstrap SE (200 resamples); z = (first − second) / combined SE.")
    w()
    tbl(["era", "n", "in-sample MAE", *nm], [[er, e["fits"][er]["n"], f(e["fits"][er]["mae_in"]), *[f"{t:+.2f} ± {sd:.2f}" for t, sd in zip(e["fits"][er]["theta"], e["fits"][er]["se"])]] for er in eras] +
        [["z (first two)", "", "", *[f(e["z_diff"][n], 2, True) for n in nm]]])
    w("Cross-era MAE (in-sample where a fit is applied to its own era; 'MC' = θ = (1, 0, …) at this k): " + "; ".join(f"{k} {x:.3f}" for k, x in e["cross_mae"].items()) + ".")
    w()
fm = R["feature_means"]
w("Feature means by season (FBS teams, after mean fill):")
w()
yrs = sorted(fm, key=int)
tbl(["feature"] + yrs, [[k] + [f(fm[y][k]) for y in yrs] for k in ["ret_off", "ret_def", "ret_all", "qb", "tin_all", "tout_all"]] +
    [["talent (raw)"] + [f(R["feature_means_raw_tal_rec"][y]["tal"], 0) for y in yrs], ["recruiting (raw)"] + [f(R["feature_means_raw_tal_rec"][y]["rec"], 4) for y in yrs]])
w("Returning shares drop to about 0.4 from 2024 while the fitted scale coefficients move: a single pooled fit spans two regimes.")
w()

w("## MAE, bias, Brier (FBS-v-FBS)")
w()
K = ["base", "oracle", "MC"] + ORDER + ["line"]
P = R["pooled_fb_win"]
tbl(["2017-2025", "n", "MAE", "bias", "Brier", "wk0-2 MAE", "wk0-2 bias", "wk0-2 Brier"],
    [[k, P[k]["n"], f(P[k]["mae"]), f(P[k]["bias"], 2, True), f(P[k].get("brier"), 4), f(R["phase_fb_win"]["wk0-2"][k]["mae"]),
      f(R["phase_fb_win"]["wk0-2"][k]["bias"], 2, True), f(R["phase_fb_win"]["wk0-2"][k].get("brier"), 4)] for k in K])
PD = R["pooled_fb_winD"]
KD = ["base", "oracle", "MC", "C", "C-s", "D", "D-s", "line"]
tbl(["2021-2025", "n", "MAE", "bias", "Brier", "wk0-2 MAE", "wk0-2 bias", "wk0-2 Brier"],
    [[k, PD[k]["n"], f(PD[k]["mae"]), f(PD[k]["bias"], 2, True), f(PD[k].get("brier"), 4), f(R["phase_fb_winD"]["wk0-2"][k]["mae"]),
      f(R["phase_fb_winD"]["wk0-2"][k]["bias"], 2, True), f(R["phase_fb_winD"]["wk0-2"][k].get("brier"), 4)] for k in KD])
w("Bias by week, weeks 0-5 (predicted − actual; 2017-2025, D / D-s on 2021-2025):")
w()
bw = {k: v for k, v in R["bias_by_week"].items() if k not in DV}
for v in DV:
    bw[v] = {str(x): float(np.mean(Z["pred_" + v][wD & (wk == x)] - m[wD & (wk == x)])) for x in range(0, 6) if (wD & (wk == x)).any()}
bw["MC (2021-25)"] = {str(x): float(np.mean(Z["pred_MC"][wD & (wk == x)] - m[wD & (wk == x)])) for x in range(0, 6) if (wD & (wk == x)).any()}
wks = sorted(bw["MC"], key=int)
tbl(["predictor"] + [f"wk {x}" for x in wks], [[k] + [f(bw[k].get(x), 2, True) for x in wks] for k in bw])
w("**Phase, Δ MAE vs MC**")
w()
tbl(["variant"] + PH, [[v] + [pd(ru[v]["phase"][p]) for p in PH] for v in ORDER] + [[v + " (21-25)"] + [pd(rd[v]["phase"][p]) for p in PH] for v in DV])
w("**Phase MAE / Brier (2017-2025)**")
w()
tbl(["predictor"] + [f"{p} MAE" for p in PH], [[k] + [f(R["phase_fb_win"][p][k]["mae"]) if R["phase_fb_win"][p][k] else "–" for p in PH] for k in ["MC", "C", "C-s"]])
tbl(["predictor"] + [f"{p} Brier" for p in PH], [[k] + [f(R["phase_fb_win"][p][k].get("brier"), 4) if R["phase_fb_win"][p][k] else "–" for p in PH] for k in ["MC", "C", "C-s"]])
w("**By season** (Δ MAE vs MC; 2020 and 2026 apart)")
w()
SS = R["season_fb"]
rows = []
for y in sorted(SS, key=int):
    rows.append([y, SS[y]["MC"]["n"], f(SS[y]["MC"]["mae"]), f(SS[y]["MC"]["bias"], 2, True), f(SS[y]["MC"]["brier"], 4)] +
                [pd(ru[v]["season"][y]) for v in ("A-s", "B-s", "C-s")] + [pd(rd[v]["season"].get(y)) for v in DV])
tbl(["season", "n", "MC MAE", "MC bias", "MC Brier", "A-s", "B-s", "C-s", "D", "D-s"], rows)

w("## 2026 confirmation and FBS-v-FCS")
w()
c = R["c2026"]
w(f"{R['n2026']['fb']} FBS-v-FBS games, last {R['n2026']['last']}. Constants from all rule-sample seasons (D: 2021-2025).")
w()
tbl(["predictor", "FBS-v-FBS MAE", "bias", "Brier", "Δ vs MC", "FBS-v-FCS MAE"],
    [[k, f(c["fb"][k]["mae"]), f(c["fb"][k]["bias"], 2, True), f(c["fb"][k].get("brier"), 4),
      pd((ru.get(k) or rd.get(k) or {}).get("c2026")) if k in ORDER + DV else "", f(c["fcs"][k]["mae"])] for k in ["base", "oracle", "MC"] + ORDER + DV + ["line"]])
w("FBS-v-FCS held-out Δ vs MC (not in the rule): " + "; ".join(f"{v} {pd(x)}" for v, x in R["fcs_paired"].items()) + ".")
w()
w("## Checks and data")
w()
w(f"- MC reproduced from CR-2a's constants: max {R['mc_reproduction']:.1e} (CR-2a stored float32). θ = (1, 0, …) reproduces MC: max {R['theta_identity']:.1e}. CFBD requests: {R['requests']}.")
mi = R["missing"]
w("- Missing features filled with the season FBS mean (teams up from FCS; 2025 talent for Air Force and Navy): " +
  "; ".join(f"{y}: {mi[y]['ret_all']} ret, {mi[y]['tal']} talent" for y in sorted(mi, key=int) if mi[y]["ret_all"] or mi[y]["tal"]) + ". Every FBS team is in the CSV.")
w("- Fitting: least absolute deviations (HiGHS LP) of the as-of predictions, affine in θ; k from CR-2a's grid. Bounds a ∈ [−2, 4], scale slopes ∈ [−4, 4], levels ∈ [−20, 20]; none hit.")
w()
w("## Not decided here")
w()
w("Nothing in `L1_V0`, `cfb_rate_l1` or the site changed. The rule names D-s; the evidence says its gain is recruiting/talent in 2021-2025, not transfers, and the "
  "coefficients are not stable across eras. A ruling is needed.")

(HERE.parent / "cr2b2_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
