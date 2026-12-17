"""Render cr3c_results.md from cr3c_report.json.   python cr3c_render.py cr3c_dir OUT_DIR"""
import json
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
R = json.load(open(D / "cr3c_report.json"))
SEAS = list(range(2014, 2026))
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
NM = {"v0": "v0 (free HFA)", "base": "baseline (v0 + HFA prior a)", "a": "(a) level from last season, k tuned",
      "b": "(b) (a) + FCS team priors", "c": "(c) one pooled FCS team", "d": "(d) best of a-c, FCS weight", "line": "closing line"}
f2 = lambda x: f"{x:.2f}"  # noqa: E731
f3 = lambda x: f"{x:.3f}"  # noqa: E731
f4 = lambda x: f"{x:.4f}"  # noqa: E731
sg = lambda x, n=2: f"{x:+.{n}f}"  # noqa: E731
pe = lambda d, n=3: "n/a" if not d else f"{d['d_mae']:+.{n}f} ± {d['se']:.{n}f}"  # noqa: E731
pz = lambda d: "" if not d else f"{d['d_mae'] / d['se']:+.1f}"  # noqa: E731
L = []


def table(head, rows):
    L.append("| " + " | ".join(head) + " |")
    L.append("|" + "---|" * len(head))
    for r in rows:
        L.append("| " + " | ".join(str(x) for x in r) + " |")
    L.append("")


def cell(m, brier=True):
    if not m:
        return ""
    return f"{f2(m['mae'])} / {sg(m['bias'])}" + (f" / {f4(m['brier'])}" if brier and "brier" in m else "")


V, P, PW = R["verdict"], R["pooled"], R["paired"]
kk, ww = R["k"], R["w"]
dec = R["decomp"]
VARS = ["a", "b", "c", "d"]
w1 = dec["v0"]["week1"]["all"]
w1b = dec["base"]["week1"]["all"]

L += ["# CR-3c: FCS handling for L1, as-of, every week 2014-2025", ""]
L += [f"Branch `audit/cfb-rating-cr3c` (main `0a4acbe`, CR-3a merged). Pre-registration: `prereg/C1_CR3c_fcs.md` (committed before any result here). Read-only DB, CFBD cache only ({R['requests']} network requests), committed v0 constants unchanged, no benchmark table loaded. "
      "Run: `evidence/C1/cr3c/cr3c_run.py`; outputs `cr3c_report.json`, `cr3c_preds.npz`. Baseline = v0 + HFA prior (a) of CR-3a (`hfa_mode='last'`, k = infinity); every variant includes it. "
      "FBS-v-FCS = eval games with one FBS and one FCS team, 11 counted seasons (1,252 games, of which about 835 are in weeks 0-2); FBS-v-FBS = the CR-3a pooled set (8,551 games). 2020 apart. "
      "Cells are MAE / bias (pred - actual home margin) / Brier unless stated. Paired SE = game SE; negative difference = first-named better.", ""]

# ── summary ──
L += ["## Summary", ""]
L += [f"- **Replication:** v0 reproduces CR-1 ({R['replication']['v0']:.1e}); the baseline reproduces CR-3a (a) ({R['replication']['base_vs_cr3a']:.1e}). The new `l1.py` FCS options are off by default."]
L += [f"- **Week-1 FBS-v-FCS bias reproduces CR-0's -5.0** ({R['week1_cr0_check']['n']} games, {sg(R['week1_cr0_check']['v0_bias'])}). Decomposed against a hindsight full-season fit (§2): the shared FCS level term is **{sg(w1['level'])}** of the {sg(w1['bias'])}; HFA {sg(w1['hfa'])}, home FBS rating {sg(w1['home'])}, the opponent's deviation {sg(w1['dev'])}, hindsight residual {sg(w1['hind'])}. "
      f"On the first day of a season (n = {dec['v0']['week1']['bins']['first day (no game before)']['n']}, level 0 = an average FBS team) the bias is {sg(dec['v0']['week1']['bins']['first day (no game before)']['bias'], 1)}; for the games with 1-30 earlier games (n = {dec['v0']['week1']['bins']['1-30 games before']['n']}, a level fitted from a handful of games) it is {sg(dec['v0']['week1']['bins']['1-30 games before']['bias'])}."]
L += [f"- **Baseline vs v0 on FBS-v-FCS:** {f2(P['fcs']['base']['mae'])} vs {f2(P['fcs']['v0']['mae'])} (HFA prior alone does nothing here); bias {sg(P['fcs']['base']['bias'])}; gap to the line {pe(R['gap_line']['base']['fcs'])}."]
for v in "abcd":
    x = V[v]
    ex = []
    if not x["fcs_gt_2se"]:
        ex.append("FBS-v-FCS not better by > 2 SE")
    if not x["fb_pooled_ok"]:
        ex.append(f"FBS-v-FBS pooled worse by > 1 SE ({pz(x['fb'])} SE)")
    if x["fb_phases_worse"]:
        ex.append("FBS-v-FBS phases worse by > 1 SE: " + ", ".join(x["fb_phases_worse"]))
    if not x["interior"]:
        ex.append("constant not interior")
    L += [f"- **{NM[v]}:** FBS-v-FCS {f2(P['fcs'][v]['mae'])} vs {f2(P['fcs']['base']['mae'])} ({pe(x['fcs'])}, {pz(x['fcs'])} SE; better in {PW[v]['fcs_block']['better']} of 11 seasons); FBS-v-FBS {f3(P['fb'][v]['mae'])} vs {f3(P['fb']['base']['mae'])} ({pe(x['fb'])}). "
          f"**{'PASS' if x['pass'] else 'FAIL'}**" + (f" ({'; '.join(ex)})" if ex else "") + "."]
L += [f"- **Verdict (pre-registered): no variant passes; there is no candidate.** The cause for (a), (b) and (d) is the interior clause only: the FBS-v-FCS-optimal k is the largest value at every widening (800, 1600, ... 102,400: MAE falls monotonically with k, §3), "
      "i.e. holding the level at last season's value all season beats any in-season shrinkage, and the 'tuned constant' sits at the limit of its range. (c) fails the FBS-v-FBS clauses: a single pooled FCS team without individual deviations distorts the FBS ratings. "
      f"(d): the best FCS-game weight is w = 1 (no down-weighting), every fold; its base is (b), chosen by the fallback rule (none of a-c passed), so (d) = (b)."]
L += [f"- **What the data say (not a pass):** (b) is the large effect: FBS-v-FCS MAE {f2(P['fcs']['b']['mae'])} vs {f2(P['fcs']['base']['mae'])} ({pe(V['b']['fcs'])}, better in every season), bias {sg(P['fcs']['b']['bias'])} vs {sg(P['fcs']['base']['bias'])}, "
      f"and FBS-v-FBS slightly better too ({pe(V['b']['fb'])}, no phase worse). Gap to the line on FBS-v-FCS: {pe(R['gap_line']['base']['fcs'])} to {pe(R['gap_line']['b']['fcs'])}. "
      "A restatement without the tuned k (level held all season, individual FCS priors) is the k = infinity limit of (b) and would satisfy the interior clause trivially; it was not modified or re-run here (pre-registration: a failing variant is not re-run in this task). It needs a new pre-registration."]
L += [f"- **Weeks 0-2 bias, FBS-v-FCS:** v0 {sg(R['phase_fcs']['wk0-2']['v0']['bias'])}, baseline {sg(R['phase_fcs']['wk0-2']['base']['bias'])}, (a) {sg(R['phase_fcs']['wk0-2']['a']['bias'])}, (b) {sg(R['phase_fcs']['wk0-2']['b']['bias'])}, (c) {sg(R['phase_fcs']['wk0-2']['c']['bias'])}; "
      f"FBS-v-FBS weeks 0-2 bias is unchanged by (a) and (b) ({sg(R['phase_fb']['wk0-2']['base']['bias'])} baseline, {sg(R['phase_fb']['wk0-2']['b']['bias'])} (b))."]
L += [f"- **2014 flag:** the 2014 prior comes from 2013 (level {R['lvl_final']['2013']['free_final']:.1f}). Without 2014, (b) FBS-v-FCS {pe(PW['b']['fcs_ex2014'])}, FBS-v-FBS {pe(PW['b']['fb_ex2014'])}.", ""]

# ── 1 as-is ──
L += ["## 1. As-is: how v0 sets the FCS level and FCS ratings", "", "File:line is `backend/cfb/l1.py` at main `0a4acbe` (the lines have moved on this branch by the added options).", ""]
table(["Piece", "What it does", "Where"], [
    ["Who is FCS", "A team's level is the level of its first game row in the season; anything other than `fbs` is FCS. The games table holds no FCS-v-FCS games.", "`build_season` 103-104, 110"],
    ["Design", "Column 0 = non-neutral (HFA); column 1 = is_fcs(home) - is_fcs(away) (the shared FCS level: +1 FCS home, -1 FCS away, 0 for FBS-v-FBS); columns 2+ = team ratings (+1 home, -1 away).", "`Season.design` 75-83, line 80"],
    ["Penalties", "FBS team rating: `lam * (r - kappa * last season's final rating)^2`. FCS team: `lam_fcs * d^2` on its deviation from the shared level, **no prior**. HFA and the shared level: `TINY = 1e-6` ridge, i.e. unpenalised.", "`solve_season` 134-139; `TINY` line 28"],
    ["Solve", "One ridge solve per cutoff over games dated before it: `(X'X + diag(L)) beta = X'y + L mu`.", "`solve_season` 145 (normal matrices `prepare` 94)"],
    ["FCS rating", "`level + d_t`, applied the same way in the prediction (home and away) and in the centred ratings.", "`predict_eval` 169-170; `effective` 160"],
    ["No FCS game yet", "With no FBS-v-FCS game before the cutoff the level column has no data and the ridge gives 0: an unseen FCS team is predicted equal to an average FBS team, about 27 points too strong. With a few games the unpenalised level is fitted from them alone.", "same solve; `TINY` 28"],
    ["Carried forward", "Only FBS ratings (and promoted teams' last rating) carry as the next season's prior; the FCS level and the FCS deviations are discarded each season. The final level is reported (`final_ratings` 175-180) but never used.", "`final_ratings` 179-180; `run_chain` 203"],
    ["Weights", "Every row weighs 1: FCS games inform the FBS ratings, the HFA and the level like any game, with no cap (cap 100 never binds).", "`prepare` 94; `L1_V0` line 42"]])
lf = R["lvl_final"]
L += ["Season-final free level vs the FBS mean: " + ", ".join(f"{y}: {lf[str(y)]['free_final']:.1f}" for y in [2013] + SEAS) + ". The year-to-year change has SD about " +
      f"{(sum((lf[str(y)]['free_final'] - lf[str(y - 1)]['free_final']) ** 2 for y in SEAS) / len(SEAS)) ** 0.5:.1f} points, against a first-week error of 6-7 from fitting it afresh.", ""]

# ── 2 decomposition ──
L += ["## 2. The week-1 FBS-v-FCS bias, decomposed", ""]
L += ["Week 1, FBS home v FCS away, 11 counted seasons (matches CR-0's week-1 row: 499 games, predicted FBS margin 23.2 vs actual 28.3). Each term is the mean of (value used at the cutoff minus the hindsight value) in the prediction `r_home - (level + d_away) + HFA*home`; "
      "the hindsight values are v0's final-cutoff fit of the same season (a diagnostic reference that includes these games, **not a model input**). The terms add up to the bias exactly (checked in the run). 'FBS-FCS gap' = home + level + deviation terms (the part that does not depend on the rating frame).", ""]


def drow(nm, d, lab):
    return [nm, lab, d["n"], f2(d["actual"]), f2(d["pred"]), sg(d["bias"]), sg(d["hfa"]), sg(d["home"]), sg(d["level"]), sg(d["dev"]), sg(d["gap"]), sg(d["hind"])]


rows = []
for nm in ("v0", "base"):
    rows.append(drow(NM[nm], dec[nm]["week1"]["all"], "week 1, all"))
    for b, d in dec[nm]["week1"]["bins"].items():
        if d:
            rows.append(drow("", d, b))
table(["predictor", "games", "n", "actual", "predicted", "bias", "HFA", "home FBS rating", "FCS level", "FCS deviation", "FBS-FCS gap", "hindsight resid."], rows)
rows = []
for nm in ("v0", "base"):
    rows.append(drow(NM[nm], dec[nm]["wk0-2"]["all"], "wk0-2 FBS-v-FCS"))
    rows.append(drow("", dec[nm]["all_fcs"]["all"], "all FBS-v-FCS"))
table(["predictor", "games", "n", "actual", "predicted", "bias", "HFA", "home FBS rating", "FCS level", "FCS deviation", "FBS-FCS gap", "hindsight resid."], rows)
fl = R["lvl_path"]["v0"]["used"]
L += [f"Reading: the level used is {fl['1']:.1f} on average in week 1 (week 2: {fl['2']:.1f}, week 4: {fl['4']:.1f}; hindsight about -27), so the FCS side is rated about {abs(w1['level']):.1f} points too strong in week 1: that is the {sg(w1['level'])} term, larger than the whole bias ({sg(w1['bias'])}); the other terms net to {sg(w1['bias'] - w1['level'])} (HFA {sg(w1['hfa'])}, home rating {sg(w1['home'])}, deviation {sg(w1['dev'])}, hindsight {sg(w1['hind'])}). "
      f"The bias is not the level at 0 on the first day (only {dec['v0']['week1']['bins']['first day (no game before)']['n']} of 499 games): most week-1 games follow a few earlier games, and an unpenalised level from that few games is still far from -27. "
      "The HFA prior does not touch this (baseline row). With the level from last season the term shrinks to about 0 (variants, §8).", ""]

# ── 3 tuning ──
L += ["## 3. Tuning (nested LOSO on pooled FBS-v-FCS all-weeks MAE)", ""]
rk = kk["rounds"][-1]
grid = rk["grid"]
sel = [g for g in grid if g in (0, 5, 10, 25, 50, 100, 200, 400, 800, 1600, 6400, 25600, 102400)]
table(["k (FBS-v-FCS games)"] + [f"{g:g}" for g in sel], [["(a) in-sample FBS-v-FCS MAE, 11 seasons"] + [f3(rk["mae_full"][str(g)]) for g in sel]])
L += [f"Initial grid {', '.join(f'{g:g}' for g in kk['rounds'][0]['grid'])}; the pick was the largest k in the grid at every round (full-sample and every fold), so the grid was widened by doubling {len(kk['rounds']) - 1} times to the stop (k = 102,400, where it is the held-level limit). "
      f"Final picks: full sample {kk['full']:g}; folds {sorted(set(kk['fold'].values()))}. MAE falls monotonically in k (the last doublings change it by < 0.001): the in-season FBS-v-FCS games add nothing to the level once last season's level is known. **Not interior** by the pre-registered rule.", ""]
rw = ww["rounds"][-1]
table(["w (FCS-game weight, on base " + R["d_base"] + ")"] + [f"{g:g}" for g in rw["grid"]], [["in-sample FBS-v-FCS MAE"] + [f3(rw["mae_full"][str(g)]) for g in rw["grid"]]])
L += [f"MAE rises as the weight falls; every fold picks w = {ww['full']:g} (no down-weighting), the 'no change' end: (d) fails and equals its base. Down-weighting the FCS games also does not help the FBS-v-FBS fit ((d) minus base on FBS-v-FBS is 0 by construction at w = 1).", ""]

# ── 4 verdict table ──
L += ["## 4. Pre-registered verdict (against the baseline)", ""]
rows = []
for v in VARS:
    x = V[v]
    rows.append([NM[v], f"{pe(x['fcs'])} ({pz(x['fcs'])})", "yes" if x["fcs_gt_2se"] else "no", f"{pe(x['fb'])} ({pz(x['fb'])})", "yes" if x["fb_pooled_ok"] else "no",
                 ", ".join(x["fb_phases_worse"]) or "none", "yes" if x["interior"] else "no", "**PASS**" if x["pass"] else "FAIL"])
table(["variant", "FBS-v-FCS minus base (SE units)", "> 2 SE better", "FBS-v-FBS pooled minus base", "not worse by > 1 SE", "FBS-v-FBS phases worse by > 1 SE (n >= 30)", "interior", "verdict"], rows)
L += ["Tie rule and candidate: no variant passed, so the tie rule has nothing to apply to. (d)'s base was chosen by the fallback in the pre-registration (none of a-c passed: lowest FBS-v-FCS MAE = (b)).", ""]

# ── 5 FBS-v-FCS ──
L += ["## 5. FBS-v-FCS (pooled, 11 seasons): MAE / bias / Brier", ""]
ks = ["v0", "base", "a", "b", "c", "d", "line"]
rows = [["all", P["fcs"]["base"]["n"]] + [cell(P["fcs"][k], k != "line") for k in ks]]
for p in PH[:4]:
    rr = R["phase_fcs"][p]
    rows.append([p, rr["base"]["n"]] + [cell(rr[k], k != "line") for k in ks])
table(["phase", "n"] + [NM[k] for k in ks], rows)
L += ["Paired MAE difference vs baseline (± game SE; SE units); phases after week 9 have too few FBS-v-FCS games to read:", ""]
rows = [["pooled"] + [f"{pe(PW[v]['fcs'])} ({pz(PW[v]['fcs'])})" for v in VARS]]
for p in PH[:4]:
    rows.append([p + f" (n {PW['b']['fcs_phase'][p]['n']})"] + [f"{pe(PW[v]['fcs_phase'][p])} ({pz(PW[v]['fcs_phase'][p])})" for v in VARS])
rows.append(["season-block (better in 11)"] + [f"{sg(PW[v]['fcs_block']['mean'], 3)} ± {PW[v]['fcs_block']['se']:.3f} ({PW[v]['fcs_block']['better']})" for v in VARS])
table(["cut"] + [NM[v] for v in VARS], rows)
L += ["By season (MAE / bias):", ""]
rows = []
for y in SEAS:
    rr = R["season_fcs"][str(y)]
    rows.append([str(y) + (" (apart)" if y == 2020 else " (flag)" if y == 2014 else ""), rr["base"]["n"]] + [cell(rr[k], False) for k in ["v0", "base", "a", "b", "c", "line"]])
table(["season", "n", "v0", "baseline", "(a)", "(b)", "(c)", "line"], rows)
L += ["Paired MAE difference vs baseline by season:", ""]
table(["season"] + [NM[v] for v in "abc"], [[str(y)] + [pe(PW[v]["fcs_season"][str(y)], 2) for v in "abc"] for y in SEAS])
q = R["fcs_quintiles"]
L += ["FBS-v-FCS win probability (equal-count quintiles of the model's FBS win probability; obs - pred): " + "; ".join(
    f"{k}: " + ", ".join(sg(x["obs"] - x["pred"], 3) for x in q[k]) for k in ["base", "a", "b", "c"]) + ". Almost every game is a favourite, so this is a check on the top end only.", ""]
gl = R["gap_line"]
L += ["Gap to the closing line, FBS-v-FCS (MAE minus line MAE, same 1,159 games): " + ", ".join(f"{NM[k]} {pe(gl[k]['fcs'])}" for k in ["v0", "base", "a", "b", "c"]) +
      ". By phase for the baseline and (b): " + "; ".join(f"{p} {pe(gl['base']['fcs_phase'][p], 2)} / {pe(gl['b']['fcs_phase'][p], 2)}" for p in PH[:4]) + ".", ""]

# ── 6 FBS-v-FBS ──
L += ["## 6. FBS-v-FBS (pooled, 11 seasons): MAE / bias / Brier", ""]
rows = [["all", P["fb"]["base"]["n"]] + [cell(P["fb"][k], k != "line") for k in ks]]
for p in PH:
    rr = R["phase_fb"][p]
    rows.append([p, rr["base"]["n"]] + [cell(rr[k], k != "line") for k in ks])
table(["phase", "n"] + [NM[k] for k in ks], rows)
L += ["Paired MAE difference vs baseline (± game SE; SE units):", ""]
rows = [["pooled"] + [f"{pe(PW[v]['fb'])} ({pz(PW[v]['fb'])})" for v in VARS]]
for p in PH:
    rows.append([p] + [f"{pe(PW[v]['fb_phase'][p])} ({pz(PW[v]['fb_phase'][p])})" for v in VARS])
rows.append(["season-block (better in 11)"] + [f"{sg(PW[v]['fb_block']['mean'], 3)} ± {PW[v]['fb_block']['se']:.3f} ({PW[v]['fb_block']['better']})" for v in VARS])
table(["cut"] + [NM[v] for v in VARS], rows)
L += ["By season (MAE / bias):", ""]
rows = []
for y in SEAS:
    rr = R["season_fb"][str(y)]
    rows.append([str(y) + (" (apart)" if y == 2020 else " (flag)" if y == 2014 else ""), rr["base"]["n"]] + [cell(rr[k], False) for k in ["v0", "base", "a", "b", "c", "line"]])
table(["season", "n", "v0", "baseline", "(a)", "(b)", "(c)"] + ["line"], rows)
L += ["Paired MAE difference vs baseline by season:", ""]
table(["season"] + [NM[v] for v in "abc"], [[str(y)] + [pe(PW[v]["fb_season"][str(y)], 3) for v in "abc"] for y in SEAS])
b0 = R["paired_base_vs_v0"]
L += [f"Baseline vs v0 on FBS-v-FBS (the CR-3a result, for reference): {pe(b0['fb'])}; on FBS-v-FCS {pe(b0['fcs'])}.", ""]

# ── 7 weeks 0-2 bias ──
L += ["## 7. Weeks 0-2 bias", ""]
rows = []
for cls, nm in (("fcs", "FBS-v-FCS"), ("fb", "FBS-v-FBS")):
    rr = R[f"phase_{cls}"]["wk0-2"]
    rows.append([nm, rr["base"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'])}" for k in ks])
table(["class", "n"] + [NM[k] for k in ks], rows)
L += ["Bias is pred - actual home margin, so a negative number means the home (FBS) side wins by more than predicted. The FCS-side fix removes most of the FBS-v-FCS bias; FBS-v-FBS weeks 0-2 bias (about -3.6, the CR-3a finding) is not moved by any FCS variant, so its cause is not the FCS side.", ""]

# ── 8 level path ──
L += ["## 8. The FCS level path by week", ""]
wk = [str(w) for w in list(range(1, 17)) + [99]]
LP = R["lvl_path"]
L += ["Mean level in the solve that predicts a game in that week (relative to the FBS mean of that solve; counted seasons; all eval games of the week; weeks 1-3 are most of the FBS-v-FCS games). Final free level in hindsight is about -27.", ""]
table(["week"] + [("post" if w == "99" else w) for w in wk], [[NM[k]] + [f"{LP[k]['used'][w]:.1f}" if w in LP[k]["used"] else "" for w in wk] for k in ["v0", "base", "a", "c", "d"]])
rows = []
for y in SEAS:
    h = LP["v0"]["season"][str(y)]
    ha = LP["a"]["season"][str(y)]
    rows.append([str(y)] + [f"{h[w]:.1f}" if w in h else "" for w in ["1", "2", "3", "5", "8", "12"]] + [f"{lf[str(y)]['free_final']:.1f}", f"{lf[str(y)]['prior']:.1f}" if lf[str(y)]["prior"] is not None else "", f"{ha['1']:.1f}" if "1" in ha else ""])
L += ["v0's level by week and season, with the season's final free level, the prior the variants start from (last season's final) and variant (a)'s week-1 level:", ""]
table(["season", "wk1", "wk2", "wk3", "wk5", "wk8", "wk12", "final free", "prior (variants)", "(a) wk1"], rows)
L += ["The level used by the variants is flat at last season's value (the k limit); the 'used' level in the refit differs from the target by the small shift of the FBS mean that the refit makes. v0's level climbs from about -21 in week 1 to -27.5 by week 6.", ""]

# ── 9 other cuts ──
L += ["## 9. 2020, without 2014, other cuts", ""]
rows = []
for nm, key in (("FBS-v-FCS 2020 (apart)", "fcs_2020"), ("FBS-v-FBS 2020 (apart)", "fb_2020")):
    rr = P[key]
    rows.append([nm, rr["base"]["n"]] + [cell(rr[k], False) for k in ["v0", "base", "a", "b", "c"]] + [pe(PW["b"][key], 2)])
table(["cut", "n", "v0", "baseline", "(a)", "(b)", "(c)", "(b) minus base"], rows)
L += ["Without 2014 (counted seasons): " + "; ".join(f"({v}) FBS-v-FCS {pe(PW[v]['fcs_ex2014'])}, FBS-v-FBS {pe(PW[v]['fb_ex2014'])}" for v in "abc") + ".", ""]

# ── 10 limits ──
L += ["## 10. What this does and does not show", ""]
L += ["- Strictly, by the pre-registered rule, nothing passes. The failure of (a), (b), (d) is the interior clause, and the reason is informative: the data prefer the level held at last season's value, not shrunk toward in-season estimates. That is a statement about the sample (11 seasons, 1,252 games), not about the clause.",
      f"- (b)'s gain is mostly the individual FCS priors, not the level: (a) -> (b) is {pe(PW['b']['fcs'])} vs {pe(PW['a']['fcs'])} against the baseline; (c), which keeps the level and drops individual FCS ratings, helps FBS-v-FCS ({pe(PW['c']['fcs'])}) but worsens FBS-v-FBS ({pe(PW['c']['fb'])}), because the FCS-game residuals then land on the FBS ratings.",
      "- The pooled bias hides season swings: with the level held, FBS-v-FCS bias by season runs from " + f"{min(R['season_fcs'][str(y)]['b']['bias'] for y in SEAS):+.1f} to {max(R['season_fcs'][str(y)]['b']['bias'] for y in SEAS):+.1f}" + " under (b) (baseline: " + f"{min(R['season_fcs'][str(y)]['base']['bias'] for y in SEAS):+.1f} to {max(R['season_fcs'][str(y)]['base']['bias'] for y in SEAS):+.1f}" + "), because the true level moves by about 2 points between seasons and the prior cannot know it. In-season shrinkage could correct that in principle; the MAE objective did not choose it.",
      "- (b) uses the committed kappa 0.7 on the FCS deviations (not tuned) and lam_fcs 2 (committed); neither was re-tuned. With the level held, the committed lam_fcs may be too high or low; untested.",
      "- The level frame: the level is fixed relative to the free fit's FBS mean at each cutoff; the refit's own FBS mean moves a little (the `used` level differs from the target by a few tenths). Not a model input beyond the solve.",
      "- Not tested: promoted or demoted teams (a team FCS this season and FBS last season gets no FCS prior), the reverse (an FBS team that was FCS last season keeps its FCS-derived rating as the existing prior chain does), and FCS opponents with no earlier season.",
      "- Straight-up and win probability for FBS-v-FCS are dominated by near-certain favourites; the MAE is the quantity the rule uses.",
      "- Local DB, not prod. Nothing deployed, no committed constant changed (`L1_V0`, `cfb_rate_l1` untouched).",
      "- **Next step needs a ruling and a new pre-registration:** (b) with the level held all season (no k) and individual FCS priors; the rule above would then evaluate it with no constant to tune. It is not run here.", ""]
(OUT / "cr3c_results.md").write_text("\n".join(L))
print("rendered", len(L))
