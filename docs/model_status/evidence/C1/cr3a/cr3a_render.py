"""Render cr3a_results.md from cr3a_report.json / cr3a_preds.npz.
    python cr3a_render.py cr3a_dir OUT_DIR"""
import json
import sys
from pathlib import Path

import numpy as np

D = Path(sys.argv[1])
OUT = Path(sys.argv[2])
R = json.load(open(D / "cr3a_report.json"))
Z = np.load(D / "cr3a_preds.npz", allow_pickle=True)
SEAS = list(range(2014, 2026))
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
NM = {"v0": "v0 (committed)", "retune": "v0 re-tune (CR-1)", "a": "(a) last season, held", "b": "(b) shrunk to last season",
      "c": "(c) shrunk to 3-season mean", "line": "Closing line (median)"}
f2 = lambda x: f"{x:.2f}"  # noqa: E731
f3 = lambda x: f"{x:.3f}"  # noqa: E731
f4 = lambda x: f"{x:.4f}"  # noqa: E731
sg = lambda x, n=3: f"{x:+.{n}f}"  # noqa: E731
pe = lambda d, n=3: f"{d['d_mae']:+.{n}f} ± {d['se']:.{n}f}"  # noqa: E731
pz = lambda d: f"{d['d_mae'] / d['se']:+.1f}"  # noqa: E731
L = []


def table(head, rows):
    L.append("| " + " | ".join(head) + " |")
    L.append("|" + "---|" * len(head))
    for r in rows:
        L.append("| " + " | ".join(str(x) for x in r) + " |")
    L.append("")


base = R["working_baseline"]
V = R["verdict"]
P = R["pooled"]["pooled"]
PW = R["paired"]
S1 = R["step1"]
kb, kc = R["k"]["b"], R["k"]["c"]
cand = R["candidate"]

L += ["# CR-3a: home-field prior for L1, as-of, every week 2014-2025", ""]
L += ["Branch `audit/cfb-rating-cr3a` (main `452d753`). Pre-registration: `prereg/C1_CR3a_hfa.md` (committed before any result here). Read-only DB, CFBD cache only "
      f"({R['requests']} network requests), committed v0 constants unchanged, no benchmark table loaded (`load_games(with_benchmarks=False)`). "
      "Run: `evidence/C1/cr3a/cr3a_run.py`; outputs `cr3a_report.json`, `cr3a_preds.npz`. Games, phases, closing line (median of providers), bias sign (predicted - actual home margin), "
      "per-fold sigma for Brier and 2020 handling are those of CR-1. Pooled = FBS-v-FBS, 11 seasons 2014-2019 + 2021-2025 (8,551 games); 2020 and FBS-v-FCS apart. "
      "Paired SE = game SE (SD of the per-game difference of absolute errors / sqrt(n)); season-block SE beside it where shown. Negative difference = first-named is better.", ""]
L += ["## Summary", ""]
L += [f"- **Replication:** the chains reproduce CR-1's v0 and re-tune predictions (max |diff| {R['replication']['v0']:.1e} and {R['replication']['retune']:.1e}, float32 storage). "
      "The new `l1.py` options are off by default; v0 output is unchanged."]
sp = S1["cuts"]
L += [f"- **Step 1, re-tune vs v0:** pooled {pe(sp['pooled'])} ({pz(sp['pooled'])} SE), but worse than v0 in wk10+ by {pe(sp['wk10+'])} ({pz(sp['wk10+'])} SE; the rule allows 1.0). "
      f"By the pre-registered rule the **working baseline is {'the re-tune' if base == 'retune' else 'v0 committed'}** "
      f"(a marginal call: wk10+ is {abs(sp['wk10+']['d_mae'] / sp['wk10+']['se']):.2f} SE; §2). A sensitivity on the re-tune constants is in §10."]
for v in "abc":
    d, w = PW[v]["pooled"], PW[v]["phase"]["wk0-2"]
    L += [f"- **({v}) vs {base}:** pooled MAE {f3(P[v]['mae'])} vs {f3(P[base]['mae'])} ({pe(d)}, {pz(d)} SE; better in {PW[v]['block']['better']} of 11 seasons, block SE {PW[v]['block']['se']:.3f}); "
          f"weeks 0-2 {pe(w)} ({pz(w)} SE). Brier {f4(P[v]['brier'])} vs {f4(P[base]['brier'])} ({sg(d['d_brier'], 4)} ± {d['se_brier']:.4f}). "
          f"Pre-registered pass: **{'PASS' if V[v]['pass'] else 'FAIL'}**" + (f" via {V[v]['pass_via']}" if V[v]['pass'] else "") +
          (f"; k {kb['full']:g} (fold picks {sorted(set(kb['fold'].values()))})" if v == "b" else f"; k {kc['full']:g} (fold picks {sorted(set(kc['fold'].values()))})" if v == "c" else "; k = infinity") + "."]
worse = {v: V[v]["other_phases_worse_gt_1se"] for v in "abc"}
L += ["- **Where the gain is:** weeks 0-2 and 3-5; weeks 6-9 and wk10+ are flat. The variants are worse than v0 in the conference title games (a: "
      f"{pe(PW['a']['phase']['ccg'])}, {pz(PW['a']['phase']['ccg'])} SE; b: {pe(PW['b']['phase']['ccg'])}; c: {pe(PW['c']['phase']['ccg'])}) and, for (a) and (b), the bowls by about 1 SE (a: {pe(PW['a']['phase']['bowl'])}). "
      "The pooled pass route in the pre-registered rule has no per-phase clause, so these do not change the verdict; they are stated here. Brier in weeks 0-2 improves by " + f"{sg(PW['b']['phase']['wk0-2']['d_brier'], 4)} ± {PW['b']['phase']['wk0-2']['se_brier']:.4f} (b). "
      f"Phases worse than v0 by > 1 SE, other than weeks 0-2: a {worse['a']}, b {worse['b']}, c {worse['c']}."]
L += [f"- **Candidate by the pre-registered tie rule:** ({cand}) (all three pooled MAEs within 0.005: a {f3(P['a']['mae'])}, b {f3(P['b']['mae'])}, c {f3(P['c']['mae'])}; the simpler is taken). "
      "The three are indistinguishable on this evidence; k is flat over 400-1600 (MAE moves < 0.002; §3)."]
L += [f"- **Bias:** v0 {sg(P['v0']['bias'], 2)}, (a) {sg(P['a']['bias'], 2)}, (b) {sg(P['b']['bias'], 2)}, (c) {sg(P['c']['bias'], 2)}. In weeks 0-2 the variants' bias is "
      f"{sg(R['phase']['wk0-2']['a']['bias'], 2)} / {sg(R['phase']['wk0-2']['b']['bias'], 2)} / {sg(R['phase']['wk0-2']['c']['bias'], 2)} against v0's {sg(R['phase']['wk0-2']['v0']['bias'], 2)}: "
      "home teams beat the prediction by more than before even as MAE falls (§5, §8)."]
gl = R["gap_line"]
L += [f"- **Gap to the closing line (pooled):** v0 {pe(gl['v0']['pooled'])}, (a) {pe(gl['a']['pooled'])}, (b) {pe(gl['b']['pooled'])}, (c) {pe(gl['c']['pooled'])}; weeks 0-2: "
      f"v0 {pe(gl['v0']['phase']['wk0-2'])}, (b) {pe(gl['b']['phase']['wk0-2'])}. The 0.25 target is not near."]
L += [f"- **2014 flag:** prior from 2013 (HFA {R['hfa_final']['2013']['free_final']:.2f}, one season, fitted with no rating prior). Pooled without 2014: (a) {pe(PW['a']['pooled_ex2014'])}, (b) {pe(PW['b']['pooled_ex2014'])}, (c) {pe(PW['c']['pooled_ex2014'])}."]
L += [""]

# ── 1 setup ──
L += ["## 1. Method as run", ""]
L += ["`cfb.l1.solve_season(..., hfa_prior, hfa_k)` and `run_chain(..., hfa_mode, hfa_k)` (default off). In each as-of solve `n` = non-neutral games before the cutoff, `h_season` = the free fit's HFA, "
      "`h = (n*h_season + k*h_prior)/(n+k)` (k = infinity: `h = h_prior`); the team ratings are then refit with the HFA fixed at `h` (exact elimination of the HFA column; "
      "tests in `cfb/tests/test_l1.py`: k = 0 is the free fit, the formula holds, the prior comes only from earlier seasons). `h_prior` = previous season's final **free** HFA (variants a, b) or the mean of the last up to 3 seasons' final free HFAs (c); "
      "the free value is stored at every cutoff, so shrinkage does not compound across seasons. The season rating prior (kappa) is unchanged. "
      "At a cutoff with no games before it (first day of a season) the free fit gives HFA 0 (tiny ridge); the variants give `h_prior`.", ""]

# ── 2 step 1 ──
L += ["## 2. Step 1: v0 re-tune vs v0 committed, by phase", ""]
rows = []
for c in ["pooled"] + PH:
    d = sp[c]
    rows.append([c, d["n"], f3(R["phase"][c]["v0"]["mae"]) if c != "pooled" else f3(P["v0"]["mae"]),
                 f3(R["phase"][c]["retune"]["mae"]) if c != "pooled" else f3(P["retune"]["mae"]), pe(d), pz(d),
                 sg(R["phase"][c]["retune"]["bias"] - R["phase"][c]["v0"]["bias"], 2) if c != "pooled" else sg(P["retune"]["bias"] - P["v0"]["bias"], 2)])
table(["cut", "n", "v0 MAE", "re-tune MAE", "re-tune - v0 (± paired SE)", "SE units", "bias change"], rows)
L += [f"Block (season) view, pooled: {sg(S1['block']['mean'])} ± {S1['block']['se']:.3f}, better in {S1['block']['better']} of {S1['block']['seasons']} seasons. "
      f"Rule (pre-registered): the re-tune becomes the working baseline only if pooled < -2 SE **and** no phase is worse by more than 1 SE. Pooled passes ({pz(sp['pooled'])}); "
      f"phases worse than v0 by more than 1 SE: {S1['phases_worse_gt_1se'] or 'none'} (wk10+ {pz(sp['wk10+'])} SE). **Working baseline: {'re-tune' if base == 'retune' else 'v0 committed'}.** "
      "The re-tune's gain is entirely weeks 0-5; from week 6 on it is neutral to slightly worse than v0.", ""]

# ── 3 k tuning ──
L += ["## 3. k tuning (nested LOSO, all-weeks pooled FBS-v-FBS MAE on the other counted seasons)", ""]
rb, rc = kb["rounds"][-1], kc["rounds"][-1]
table(["k (games)"] + [f"{float(k):g}" for k in rb["kgrid"]],
      [["(b) in-sample MAE, all 11 seasons"] + [f3(rb["mae_full"][str(float(k))]) if str(float(k)) in rb["mae_full"] else f3(rb["mae_full"][f"{k}"]) for k in rb["kgrid"]],
       ["(c) in-sample MAE, all 11 seasons"] + [f3(rc["mae_full"][str(float(k))]) if str(float(k)) in rc["mae_full"] else f3(rc["mae_full"][f"{k}"]) for k in rc["kgrid"]]])
L += [f"Grid {', '.join(f'{k:g}' for k in rb['kgrid'])} (k = 0 is no prior = the baseline; the initial grid was interior, no widening needed). Full-sample pick: (b) k {kb['full']:g}, (c) k {kc['full']:g}. "
      f"Edge rule: a pick at k = 0 or at the largest finite k ({max(rb['kgrid']):g}) fails 'interior'; none does ({'b' if not V['b']['edge_k'] else 'b edge ' + str(V['b']['edge_k'])} / {'c' if not V['c']['edge_k'] else 'c edge ' + str(V['c']['edge_k'])}). Fold picks:", ""]
table(["held-out"] + [str(y) for y in SEAS], [["(b) k"] + [f"{kb['fold'][str(y)]:g}" for y in SEAS], ["(c) k"] + [f"{kc['fold'][str(y)]:g}" for y in SEAS]])
L += ["k = 800 is about the number of non-neutral games in a whole season (roughly 800 of 870), so the in-season fit reaches about half the weight only at season's end: the HFA stays close to the prior all year. "
      "The MAE curve is flat from k 400 to 3200 (differences < 0.003, well inside any SE); the data do not separate (a), (b) and (c).", ""]

# ── 4 pooled ──
L += ["## 4. Pooled FBS-v-FBS, all weeks, 11 seasons (8,551 games)", ""]
ks = ["v0", "retune", "a", "b", "c", "line"]
rows = []
for k in ks:
    m = P[k]
    pw = PW.get(k) if k in "abc" else None
    gp = gl.get(k, {}).get("pooled") if k != "line" else None
    rows.append([NM[k], f3(m["mae"]), sg(m["bias"], 2), f4(m["brier"]) if "brier" in m else "", f"{m['su'] * 100:.1f}%",
                 pe(pw["pooled"]) if pw else (pe(sp["pooled"]) + " (vs v0)" if k == "retune" else ""),
                 pe(gp) if gp else ""])
table(["predictor", "MAE", "bias", "Brier", "straight-up", "minus " + base + " (± SE)", "gap to line (± SE)"], rows)
L += ["Closing line Brier is not scored here (the line has no sigma in this run). Pre-registered verdict against the working baseline:", ""]
rows = []
for v in "abc":
    x = V[v]
    d = PW[v]["pooled"]
    w = PW[v]["phase"]["wk0-2"]
    rows.append([NM[v], f"{pe(d)} ({pz(d)})", "yes" if x["pooled_gt_2se"] else "no", f"{pe(w)} ({pz(w)})", "yes" if x["wk02_gt_2se"] else "no",
                 ", ".join(x["other_phases_worse_gt_1se"]) or "none", "yes" if x["interior"] else "no", "**PASS**" if x["pass"] else "FAIL"])
table(["variant", "pooled (SE units)", "> 2 SE", "wk0-2 (SE units)", "> 2 SE", "other phases worse by > 1 SE", "k interior", "verdict"], rows)

# ── 5 phase ──
L += ["## 5. By phase (FBS-v-FBS, pooled)", "", "MAE / bias (pred - actual) / Brier:", ""]
rows = []
for p in PH:
    rr = R["phase"][p]
    rows.append([p, rr["v0"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'], 2)}" + (f" / {f4(rr[k]['brier'])}" if "brier" in rr[k] else "") for k in ["v0", "retune", "a", "b", "c"]] +
                [f"{f2(rr['line']['mae'])} / {sg(rr['line']['bias'], 2)}"])
table(["phase", "n", "v0", "re-tune", "(a)", "(b)", "(c)", "line"], rows)
L += [f"Paired differences vs {base} (± game SE; SE units):", ""]
rows = []
for p in PH:
    rows.append([p] + [f"{pe(PW[v]['phase'][p])} ({pz(PW[v]['phase'][p])})" for v in "abc"] + [f"{sg(PW[v]['phase'][p]['d_brier'], 4)} ± {PW[v]['phase'][p]['se_brier']:.4f}" for v in "bc"])
table(["phase", "(a)", "(b)", "(c)", "Brier (b)", "Brier (c)"], rows)
L += ["Gap to the closing line by phase (MAE minus line MAE, same games, ± SE):", ""]
rows = [[p] + [pe(gl[k]["phase"][p]) for k in ["v0", "a", "b", "c"]] for p in PH]
table(["phase", "v0", "(a)", "(b)", "(c)"], rows)

# ── 6 season ──
L += ["## 6. By season (FBS-v-FBS, all weeks)", "", "MAE / bias:", ""]
rows = []
for y in SEAS:
    rr = R["season"][str(y)]
    rows.append([str(y) + (" (apart)" if y == 2020 else " (flag)" if y == 2014 else ""), rr["v0"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'], 2)}" for k in ["v0", "retune", "a", "b", "c", "line"]])
table(["season", "n", "v0", "re-tune", "(a)", "(b)", "(c)", "line"], rows)
L += [f"Paired MAE difference vs {base} (± game SE), and Brier difference:", ""]
rows = []
for y in SEAS:
    rows.append([str(y)] + [pe(PW[v]["season"][str(y)]) for v in "abc"] + [sg(PW["b"]["season"][str(y)]["d_brier"], 4)])
table(["season", "(a)", "(b)", "(c)", "Brier (b)"], rows)
wins = {v: sum(PW[v]["season"][str(y)]["d_mae"] < 0 for y in SEAS if y != 2020) for v in "abc"}
wl = {v: [str(y) for y in SEAS if y != 2020 and PW[v]["season"][str(y)]["d_mae"] >= 0] for v in "abc"}
L += [f"Seasons better than {base} (11 counted): a {wins['a']}, b {wins['b']}, c {wins['c']}. Worse: a {wl['a'] or 'none'}, b {wl['b'] or 'none'}, c {wl['c'] or 'none'}, each inside 0.2 SE (2021's prior is 2020's HFA, {R['hfa_final']['2021']['prior_last']:.2f}, under (a) and (b)). In 2020 itself the variants gain {pe(PW['b']['y2020'])} (b) on a prior of {R['hfa_final']['2020']['prior_last']:.2f} against a season HFA of {R['hfa_final']['2020']['free_final']:.2f} "
      f"(bias moves from {sg(R['season']['2020']['v0']['bias'], 2)} to {sg(R['season']['2020']['b']['bias'], 2)}: the prior overstates a no-crowd season, and MAE still falls; v0's 2020 week-1 HFA averages {R['hfa_week_season']['base']['2020']['1']:.1f}).", ""]
L += ["Weeks 0-2 only, per season (paired MAE difference vs " + base + ", ± game SE):", ""]
rows = [[str(y)] + [pe(PW[v]["season_wk02"][str(y)]) for v in "abc"] for y in SEAS]
table(["season", "(a)", "(b)", "(c)"], rows)
L += [f"Season-by-phase MAE and bias for baseline and variants are in `cr3a_report.json` (`season_phase`).", ""]

# ── 7 HFA path ──
L += ["## 7. HFA path by week", "", "Mean HFA used when predicting a game in that week (counted seasons, all FBS-v-FBS and FCS games; neutral games carry no HFA but the coefficient is the same). "
      "v0's HFA is the free as-of fit; week 1 includes games with no earlier game (HFA exactly 0).", ""]
wk = [str(w) for w in list(range(1, 17)) + [99]]
table(["week"] + [("post" if w == "99" else w) for w in wk], [[NM[k]] + [f2(R["hfa_week"][k if k != "v0" else "base"].get(w, float("nan"))) if w in R["hfa_week"]["base"] else "" for w in wk] for k in ["v0", "a", "b", "c"]])
hb = Z["hfa_base"]
zero = {y: int(((Z["season"] == y) & (hb == 0)).sum()) for y in SEAS}
cmask = np.isin(Z["season"], [y for y in SEAS if y != 2020])
tot0 = int(((hb == 0) & cmask).sum())
L += [f"v0 predicts {tot0} counted-season games (all of them first-day games of a season, no earlier game) with HFA = 0; per season: " + ", ".join(f"{y}: {zero[y]}" for y in SEAS) + ". "
      "The variants use the prior there.", ""]
L += ["v0's week-by-season HFA (weeks 1, 2, 3, 5, 8, 12):", ""]
rows = []
for y in SEAS:
    h = R["hfa_week_season"]["base"][str(y)]
    rows.append([str(y)] + [f2(h[w]) if w in h else "" for w in ["1", "2", "3", "5", "8", "12"]] + [f2(R["hfa_final"][str(y)]["free_final"]), f2(R["hfa_final"][str(y)]["prior_last"]) if R["hfa_final"][str(y)]["prior_last"] is not None else "", f2(R["hfa_final"][str(y)]["prior_mean3"]) if R["hfa_final"][str(y)]["prior_mean3"] is not None else ""])
table(["season", "wk1", "wk2", "wk3", "wk5", "wk8", "wk12", "final free HFA", "prior (a, b)", "prior (c)"], rows)
ec = R["early_cut"]
sh2 = np.mean([v["fcs_share_non_neutral"] for k, v in ec.items() if k.endswith(":2")])
sh3 = np.mean([v["fcs_share_non_neutral"] for k, v in ec.items() if k.endswith(":3")])
sh6 = np.mean([v["fcs_share_non_neutral"] for k, v in ec.items() if k.endswith(":6")])
L += [f"Why the early free HFA swings ({R['hfa_week']['base']['2']:.1f} on average at week 2, from {min(R['hfa_week_season']['base'][str(y)]['1'] for y in SEAS):.1f} to {max(R['hfa_week_season']['base'][str(y)]['1'] for y in SEAS):.1f} at week 1 across seasons): at the first cutoff of week 2 the non-neutral games so far are {sh2 * 100:.0f}% FBS-v-FCS (week 3: {sh3 * 100:.0f}%, week 6: {sh6 * 100:.0f}%), "
      "so the HFA, the shared FCS level and the home-team selection (stronger teams host) are barely separable, and the unpenalised HFA absorbs their misfit. "
      "This is the mechanism the prior removes; it is read off the design, not separately tested.", ""]

# ── 8 bias ──
L += ["## 8. Bias note (weeks 0-2)", ""]
w = R["phase"]["wk0-2"]
L += [f"Weeks 0-2 bias (pred - actual, FBS-v-FBS): v0 {sg(w['v0']['bias'], 2)}, re-tune {sg(w['retune']['bias'], 2)}, (a) {sg(w['a']['bias'], 2)}, (b) {sg(w['b']['bias'], 2)}, (c) {sg(w['c']['bias'], 2)}, line {sg(w['line']['bias'], 2)}. "
      f"With the HFA near {R['hfa_week']['a']['1']:.1f}-{R['hfa_week']['b']['3']:.1f} early, home margins in these games come out about 3.3-3.6 points too low; v0's higher and noisier early HFA (weeks 2-4: {R['hfa_week']['base']['2']:.1f}, {R['hfa_week']['base']['3']:.1f}, {R['hfa_week']['base']['4']:.1f} on average) offset part of that. "
      f"MAE still improves ({f2(w['v0']['mae'])} to {f2(w['b']['mae'])}), so the free fit's early variance costs more than the added bias (read from the MAE and bias pair; not decomposed). "
      "The early home-team bias is not removed by the prior. Candidate causes, not tested here: the rating prior's compression (kappa < 1) and home-team selection in non-conference scheduling.", ""]

# ── 9 2020 / FCS ──
L += ["## 9. 2020 and FBS-v-FCS (apart)", ""]
rows = []
for nm, key in (("2020 FBS-v-FBS", "y2020"), ("FBS-v-FCS, 11 seasons", "fcs"), ("FBS-v-FCS, 2020", "fcs_2020")):
    rr = R["pooled"][key]
    rows.append([nm, rr["v0"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'], 2)}" for k in ["v0", "a", "b", "c"]] + [(f"{pe(PW['b'][key])}" if key in PW["b"] else "")])
table(["cut", "n", "v0 MAE / bias", "(a)", "(b)", "(c)", "(b) - v0 (± SE)"], rows)
L += ["FBS-v-FCS by phase (MAE / bias, pooled):", ""]
rows = []
for p in PH:
    rr = R["fcs_phase"][p]
    if rr["base"]:
        rows.append([p, rr["base"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'], 2)}" for k in ["base", "a", "b", "c", "line"] if rr.get(k)])
table(["phase", "n", "v0", "(a)", "(b)", "(c)", "line"], rows)

# ── 10 sensitivity ──
S = R["sensitivity_retune_base"]
L += ["## 10. Sensitivity (not pre-registered, not part of the verdict): the same variants on the re-tune constants", ""]
if S:
    rows = []
    for v, nm in (("rt_a", "(a)"), ("rt_b", "(b)"), ("rt_c", "(c)")):
        rows.append([nm + " on re-tune", f3(S[v]["pooled"]["mae"]), pe(S[v]["vs_retune"]), pe(S[v]["vs_v0"]), pe(S[v]["phase_vs_retune"]["wk0-2"]), pe(S[v]["phase_vs_retune"]["ccg"])])
    table(["variant", "pooled MAE", "minus re-tune (± SE)", "minus v0 (± SE)", "wk0-2 minus re-tune", "ccg minus re-tune"], rows)
    L += [f"k picked in the same nested LOSO: (b) {S['k']['b']['full']:g}, (c) {S['k']['c']['full']:g} (fold picks {sorted(set(S['k']['b']['fold'].values()))}). "
          "The HFA prior stacks on the re-tune: a further gain of the order of 0.06-0.07 MAE pooled, most of it in weeks 0-2. The re-tune alone moved weeks 0-2 by -0.46; "
          "adding the prior moves them a further " + f"{S['rt_b']['phase_vs_retune']['wk0-2']['d_mae']:+.2f}" + ". Whether the working baseline should be re-tune + prior is the next ruling; it is not decided here.", ""]

# ── 11 calibration ──
L += ["## 11. Calibration (Brier deciles, pooled FBS-v-FBS; per-fold sigma)", ""]
dec = R["deciles"]
rows = []
for i in range(10):
    rows.append([i + 1, dec["base"][i]["n"]] + [f"{sg(dec[k][i]['obs'] - dec[k][i]['pred'], 3)}" for k in ["base", "a", "b", "c"]])
table(["decile", "n", "v0 (obs - pred)", "(a)", "(b)", "(c)"], rows)
out_of = {k: sum(abs(dec[k][i]["obs"] - dec[k][i]["pred"]) > 0.03 for i in range(10)) for k in ["base", "a", "b", "c"]}
L += [f"Deciles outside +-0.03 (each about 855 games): v0 {out_of['base']}, (a) {out_of['a']}, (b) {out_of['b']}, (c) {out_of['c']}. "
      f"Mean (obs - pred) over deciles: v0 {sg(np.mean([d['obs'] - d['pred'] for d in dec['base']]), 3)}, (a) {sg(np.mean([d['obs'] - d['pred'] for d in dec['a']]), 3)}, (b) {sg(np.mean([d['obs'] - d['pred'] for d in dec['b']]), 3)}, (c) {sg(np.mean([d['obs'] - d['pred'] for d in dec['c']]), 3)}: "
      "the variants' win probability for the home team runs low in most deciles, the same sign as their negative margin bias. Brier still improves; the count outside +-0.03 is not clearly better or worse than v0's.", ""]

# ── 12 caveats ──
L += ["## 12. What this does and does not show", ""]
L += ["- The pass rule was met by all three variants through the pooled route; the sizes are the same as the re-tune's (-0.077 pooled) but the profile differs: the prior helps weeks 0-5 and is neutral later, and is worse in the conference title games (" + ", ".join(f"({v}) {pz(PW[v]['phase']['ccg'])} SE" for v in "abc") + ") and slightly worse in bowls (" + ", ".join(f"({v}) {pz(PW[v]['phase']['bowl'])} SE" for v in "abc") + ").",
      "- (a), (b), (c) are not separable: pooled MAE within 0.003, season-block SE 0.015-0.018. The three tests were not corrected for multiplicity; with a common mechanism that matters less.",
      "- k is tuned on pooled all-weeks MAE; no k was tuned for weeks 0-2 specifically.",
      "- 2014's prior is a single season (2013), fitted with no rating prior and a higher HFA (4.03) than any later season; 2014 under (b): " + pe(PW['b']['season']['2014']) + " (in line with the other seasons), and pooled results without 2014 are unchanged (summary).",
      "- 2021's prior under (a) and (b) is the 2020 value (1.07); (c) dilutes it. 2020's HFA is a no-crowd season and enters later priors as it is.",
      "- Local DB, not prod. Nothing deployed, no committed constant changed; `L1_V0` and `cfb_rate_l1` behaviour are untouched.", ""]
(OUT / "cr3a_results.md").write_text("\n".join(L))
print("rendered", len(L))
