"""Render cr3c2_results.md from cr3c2_report.json.   python cr3c2_render.py cr3c2_dir OUT_DIR"""
import json
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
R = json.load(open(D / "cr3c2_report.json"))
SEAS = list(range(2014, 2026))
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
NM = {"v0": "v0 (free HFA)", "base": "baseline (v0 + HFA prior a)", "bheld": "(b-held)", "line": "closing line"}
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


P, PW, C, N26 = R["pooled"], R["paired"], R["c2026"], R["n2026"]
bar = R["bar_2014_2025"]
ks = ["v0", "base", "bheld", "line"]
cf, cb = C["fcs"], C["fb"]

L += ["# CR-3c-2: FCS level held + FCS team priors (post-hoc variant), with a 2026 confirmation", ""]
L += [f"Branch `audit/cfb-rating-cr3c2` (main `10be0ff`, CR-3a and CR-3c merged). Pre-registration: `prereg/C1_CR3c2_fcs_held.md` (committed before any result here). Read-only DB, CFBD cache only ({R['requests']} network requests), committed v0 constants unchanged, no constant tuned in this task, no benchmark table loaded. "
      "Run: `evidence/C1/cr3c2/cr3c2_run.py`; outputs `cr3c2_report.json`, `cr3c2_preds.npz`. Baseline = v0 + HFA prior (a). "
      "Cells are MAE / bias (pred - actual home margin) / Brier unless stated; paired SE = game SE; negative difference = first-named better. Pooled = 11 counted seasons 2014-2019, 2021-2025; 2020 apart.", ""]
L += ["**Status of the evidence.** This variant was derived from CR-3c's result after seeing it, so the 2014-2025 numbers are **post-hoc, not independent**. The independent test is the 2026 confirmation (§7).", ""]

# summary
L += ["## Summary", ""]
L += [f"- **Equivalence:** (b-held) reproduces CR-3c's (b) at k = 102,400 (max |diff| {R['replication']['bheld_vs_cr3c_b_max']:.4f} points, mean {R['replication']['bheld_vs_cr3c_b_mean']:.5f}); v0 and the baseline reproduce CR-1 and CR-3c ({R['replication']['v0']:.0e}, {R['replication']['base']:.0e}).",
      f"- **2014-2025 bar (post-hoc): {'PASS' if bar['pass'] else 'FAIL'}.** FBS-v-FCS MAE {f2(P['fcs']['bheld']['mae'])} vs baseline {f2(P['fcs']['base']['mae'])} ({pe(PW['fcs'])}, {pz(PW['fcs'])} SE; better in {PW['fcs_block']['better']} of 11 seasons); FBS-v-FBS {f3(P['fb']['bheld']['mae'])} vs {f3(P['fb']['base']['mae'])} ({pe(PW['fb'])}, {pz(PW['fb'])} SE: not worse); "
      f"FBS-v-FBS phases worse by > 1 SE: {bar['fb_phases_worse'] or 'none'}.",
      f"- **2026 confirmation: NOT CONFIRMED by the registered rule, by a margin of {abs(cb['bheld_vs_base']['d_mae']):.4f} points.** FBS-v-FCS: {f2(cf['pooled']['bheld']['mae'])} vs baseline {f2(cf['pooled']['base']['mae'])} ({pe(cf['bheld_vs_base'])}, {pz(cf['bheld_vs_base'])} SE, n = {cf['bheld_vs_base']['n']}): better. "
      f"FBS-v-FBS: {f3(cb['pooled']['bheld']['mae'])} vs {f3(cb['pooled']['base']['mae'])} ({sg(cb['bheld_vs_base']['d_mae'], 4)} ± {cb['bheld_vs_base']['se']:.4f}, n = {cb['bheld_vs_base']['n']}): a point difference of {sg(cb['bheld_vs_base']['d_mae'], 4)} points, {abs(cb['bheld_vs_base']['d_mae'] / cb['bheld_vs_base']['se']):.2f} SE, i.e. no difference. "
      "The registered rule is a strict sign check ('a difference > 0 on either class is not confirmed, whatever its size'), so the result is recorded as not confirmed. I have not changed the rule; the size is stated so the reader can weigh it.",
      f"- **CR-3a HFA prior (a) vs v0 on 2026 alone: CONFIRMED by its rule.** FBS-v-FBS {pe(cb['base_vs_v0'])} ({pz(cb['base_vs_v0'])} SE), weeks 0-2 {pe(cb['phase_base_vs_v0']['wk0-2'])} ({pz(cb['phase_base_vs_v0']['wk0-2'])} SE). On FBS-v-FCS the prior is worse in 2026: {pe(cf['base_vs_v0'])} (2014-2025: {pe(R['paired_base_vs_v0']['fcs'])}).",
      f"- **2026 FCS level:** the free level at the end of 2026 so far is {R['lvl_final']['2026']['free_final']:.1f} against the held prior {R['lvl_final']['2026']['prior']:.1f}, so (b-held) under-predicts FBS margins in 2026 (FBS-v-FCS bias {sg(cf['pooled']['bheld']['bias'])}; baseline {sg(cf['pooled']['base']['bias'])}, line {sg(cf['pooled']['line']['bias'])}) yet still has the lower MAE. The 'level moves about 2 points a year' caveat of CR-3c is a 4.7-point move here.",
      f"- **2026 data are partial:** {N26['all']} completed games ({N26['fb']} FBS-v-FBS, {N26['fcs']} FBS-v-FCS) from {N26['first_game']} through {N26['last_game']}: regular season and {N26['phases']['ccg']} conference title games; no bowls or playoff. {N26['lines']} games have a cached closing line.", ""]

# 1 definition
L += ["## 1. The variant", ""]
L += ["(b-held) = CR-3c's (b) with the level held all season: shared FCS level = last season's final free level (relative to that solve's FBS mean), no in-season fit; each FCS team's deviation penalised toward kappa (0.7) times its last-season deviation, `lam_fcs` 2; HFA = last season's final free HFA (the baseline's); no new constants. "
      "It is the `fcs_mode='last', fcs_k=inf, fcs_team=True` setting of `cfb.l1.run_chain` (no code change in `l1.py` for this task; the only code change is `load_games(..., seasons=...)`, default unchanged, so the 2026 games can be read).", ""]
cov = R["prior_coverage"]
L += ["FCS-opponent prior coverage (games against an FCS team whose team was also FCS and in the data last season): " + "; ".join(f"{y}: {cov[str(y)]['with_prior']}/{cov[str(y)]['games']}" for y in [2014, 2015, 2019, 2021, 2025, 2026]) + ". 2021 has almost no team priors (14 of 117 games): 2020's season was short (36 FBS-v-FCS games), so few FCS teams carry a deviation into 2021, while its level prior is 2020's.", ""]

# 2 bar
L += ["## 2. Bar on 2014-2025 (post-hoc)", ""]
table(["clause", "result", "met"], [
    ["FBS-v-FCS MAE better than baseline by > 2 paired SE", f"{pe(PW['fcs'])} ({pz(PW['fcs'])} SE); season-block {sg(PW['fcs_block']['mean'], 3)} ± {PW['fcs_block']['se']:.3f}, better in {PW['fcs_block']['better']}/11", "yes" if bar["fcs_gt_2se"] else "no"],
    ["FBS-v-FBS pooled not worse by > 1 SE", f"{pe(PW['fb'])} ({pz(PW['fb'])} SE); season-block {sg(PW['fb_block']['mean'], 3)} ± {PW['fb_block']['se']:.3f}, better in {PW['fb_block']['better']}/11", "yes" if bar["fb_pooled_ok"] else "no"],
    ["no FBS-v-FBS phase worse by > 1 SE (n >= 30)", ", ".join(f"{p} {pe(PW['fb_phase'][p])}" for p in PH), "yes" if not bar["fb_phases_worse"] else "no: " + ", ".join(bar["fb_phases_worse"])]])
L += [f"Without 2014 (prior from 2013): FBS-v-FCS {pe(PW['fcs_ex2014'])}, FBS-v-FBS {pe(PW['fb_ex2014'])}. 2020 (apart): FBS-v-FCS {pe(PW['fcs_2020'])}, FBS-v-FBS {pe(PW['fb_2020'])}.", ""]

# 3 FCS
L += ["## 3. FBS-v-FCS, 2014-2025 pooled: MAE / bias / Brier", ""]
rows = [["all", P["fcs"]["base"]["n"]] + [cell(P["fcs"][k], k != "line") for k in ks]]
for p in PH[:4]:
    rr = R["phase_fcs"][p]
    rows.append([p, rr["base"]["n"]] + [cell(rr[k], k != "line") for k in ks])
table(["phase", "n"] + [NM[k] for k in ks], rows)
table(["cut", "(b-held) minus baseline"], [["pooled", f"{pe(PW['fcs'])} ({pz(PW['fcs'])})"]] + [[p + f" (n {PW['fcs_phase'][p]['n']})", f"{pe(PW['fcs_phase'][p])} ({pz(PW['fcs_phase'][p])})"] for p in PH[:4]])
L += ["By season (MAE / bias); 2026 is the confirmation season (§7):", ""]
rows = []
for y in SEAS + [2026]:
    rr = R["season_fcs"][str(y)]
    rows.append([str(y) + (" (apart)" if y == 2020 else " (flag)" if y == 2014 else " (confirmation)" if y == 2026 else ""), rr["base"]["n"]] + [cell(rr[k], False) for k in ks] + [pe(PW["fcs_season"][str(y)], 2)])
table(["season", "n"] + [NM[k] for k in ks] + ["(b-held) minus base"], rows)
gl = R["gap_line"]
L += ["Gap to the closing line, FBS-v-FCS, 2014-2025 (same games): " + ", ".join(f"{NM[k]} {pe(gl[k]['fcs'])}" for k in ["v0", "base", "bheld"]) + ".", ""]

# 4 FBS
L += ["## 4. FBS-v-FBS, 2014-2025 pooled: MAE / bias / Brier", ""]
rows = [["all", P["fb"]["base"]["n"]] + [cell(P["fb"][k], k != "line") for k in ks]]
for p in PH:
    rr = R["phase_fb"][p]
    rows.append([p, rr["base"]["n"]] + [cell(rr[k], k != "line") for k in ks])
table(["phase", "n"] + [NM[k] for k in ks], rows)
table(["cut", "(b-held) minus baseline"], [["pooled", f"{pe(PW['fb'])} ({pz(PW['fb'])})"]] + [[p, f"{pe(PW['fb_phase'][p])} ({pz(PW['fb_phase'][p])})"] for p in PH])
L += ["By season (MAE / bias):", ""]
rows = []
for y in SEAS + [2026]:
    rr = R["season_fb"][str(y)]
    rows.append([str(y) + (" (apart)" if y == 2020 else " (flag)" if y == 2014 else " (confirmation)" if y == 2026 else ""), rr["base"]["n"]] + [cell(rr[k], False) for k in ks] + [pe(PW["fb_season"][str(y)], 3)])
table(["season", "n"] + [NM[k] for k in ks] + ["(b-held) minus base"], rows)
L += ["Gap to the closing line, FBS-v-FBS, 2014-2025: " + ", ".join(f"{NM[k]} {pe(gl[k]['fb'])}" for k in ["v0", "base", "bheld"]) + ".", ""]

# 5 weeks 0-2
L += ["## 5. Weeks 0-2 bias", ""]
rows = []
for cls, nm in (("fcs", "FBS-v-FCS"), ("fb", "FBS-v-FBS")):
    rr = R[f"phase_{cls}"]["wk0-2"]
    rows.append([nm + " 2014-2025", rr["base"]["n"]] + [f"{f2(rr[k]['mae'])} / {sg(rr[k]['bias'])}" for k in ks])
    r6 = C[cls]["phase"]["wk0-2"]
    rows.append([nm + " 2026", r6["base"]["n"]] + [f"{f2(r6[k]['mae'])} / {sg(r6[k]['bias'])}" for k in ks])
table(["class", "n"] + [NM[k] for k in ks], rows)
w1 = R["week1_fcs_bias"]
L += [f"Week-1 FBS-v-FCS bias: 2014-2025 (n {w1['v0']['n_cm']}) v0 {sg(w1['v0']['cm'])}, baseline {sg(w1['base']['cm'])}, (b-held) {sg(w1['bheld']['cm'])}; 2026 (n {w1['v0']['n_2026']}) v0 {sg(w1['v0']['y2026'])}, baseline {sg(w1['base']['y2026'])}, (b-held) {sg(w1['bheld']['y2026'])}. "
      "In 2026 week 1 the free-fit v0 happens to be closer to the truth than the held level, because the 2026 FCS level (about -34, FCS teams rated further below FBS) is lower than last season's (about -30), and v0's early free fit lands nearer to it (week-1 level -31 in 2026).", ""]

# 6 level path
L += ["## 6. The FCS level path by week", ""]
LP = R["lvl_path"]
wk = [str(w) for w in list(range(1, 17)) + [99]]
L += ["Mean level in the solve that predicts a game in that week, relative to that solve's FBS mean (2014-2025 counted seasons):", ""]
table(["week"] + [("post" if w == "99" else w) for w in wk], [[NM[k]] + [f"{LP[k]['used'][w]:.1f}" if w in LP[k]["used"] else "" for w in wk] for k in ["v0", "base", "bheld"]])
w26 = [str(w) for w in sorted(int(x) for x in LP["v0"]["used26"])]
L += ["2026 (partial season):", ""]
table(["week"] + w26, [[NM[k]] + [f"{LP[k]['used26'][w]:.1f}" for w in w26] for k in ["v0", "base", "bheld"]])
lf = R["lvl_final"]
L += ["Season-final free level and the prior (b-held) holds: " + ", ".join(f"{y}: {lf[str(y)]['free_final']:.1f} / {lf[str(y)]['prior']:.1f}" for y in SEAS[-5:] + [2026] if lf[str(y)]['prior'] is not None) + ". The held level is flat by construction; the final 2026 value is from games through " + N26["last_game"] + ".", ""]

# 7 2026
L += ["## 7. 2026 confirmation (the independent test)", ""]
L += [f"Scope: {N26['all']} completed 2026 games read from the local DB at the run ({N26['first_game']} to {N26['last_game']}): {N26['fb']} FBS-v-FBS, {N26['fcs']} FBS-v-FCS; by phase " + ", ".join(f"{p} {N26['phases'][p]}" for p in PH) + ". "
      "2026 was not loaded by any earlier CR step and no constant, grid or rule used it. Priors from 2025 (the same chain). The season is not finished: bowls and the playoff are not in. SEs are game SEs; with 127 FBS-v-FCS games and 775 FBS-v-FBS games one season is a sign check, as registered.", ""]
L += ["### 7.1 (b-held) vs baseline", ""]
rows = []
for cls, nm in (("fcs", "FBS-v-FCS"), ("fb", "FBS-v-FBS")):
    c = C[cls]
    rows.append([nm, c["pooled"]["base"]["n"], cell(c["pooled"]["v0"]), cell(c["pooled"]["base"]), cell(c["pooled"]["bheld"]), cell(c["pooled"]["line"], False), f"{pe(c['bheld_vs_base'], 4)} ({pz(c['bheld_vs_base'])})",
                 "yes" if c["bheld_vs_base"]["d_mae"] <= 0 else "**no**"])
table(["class", "n", "v0", "baseline", "(b-held)", "line", "(b-held) minus baseline (± SE; SE units)", "not worse (point diff <= 0)"], rows)
L += [f"**Registered rule: both classes not worse -> {'CONFIRMED' if C['confirmed_bheld'] else 'NOT CONFIRMED'}.** FBS-v-FCS is better by {abs(cf['bheld_vs_base']['d_mae']):.2f} ({abs(cf['bheld_vs_base']['d_mae'] / cf['bheld_vs_base']['se']):.1f} SE; Brier {sg(cf['bheld_vs_base']['d_brier'], 4)} ± {cf['bheld_vs_base']['se_brier']:.4f}); "
      f"FBS-v-FBS differs by {sg(cb['bheld_vs_base']['d_mae'], 4)} points (Brier {sg(cb['bheld_vs_base']['d_brier'], 4)} ± {cb['bheld_vs_base']['se_brier']:.4f}).", ""]
L += ["By phase, 2026 (descriptive; (b-held) minus baseline, ± SE):", ""]
rows = []
for p in PH[:5]:
    a, b = cf["phase_bheld_vs_base"][p], cb["phase_bheld_vs_base"][p]
    rows.append([p, a["n"] if a else 0, cell(cf["phase"][p]["base"]) if cf["phase"][p]["base"] else "", cell(cf["phase"][p]["bheld"]) if cf["phase"][p]["bheld"] else "", pe(a), b["n"] if b else 0,
                 cell(cb["phase"][p]["base"]) if cb["phase"][p]["base"] else "", cell(cb["phase"][p]["bheld"]) if cb["phase"][p]["bheld"] else "", pe(b)])
table(["phase", "FCS n", "FCS baseline", "FCS (b-held)", "FCS diff", "FBS n", "FBS baseline", "FBS (b-held)", "FBS diff"], rows)
L += [f"Gap to the closing line, 2026: FBS-v-FCS " + ", ".join(f"{NM[k]} {pe(cf['gap_line'][k])}" for k in ["v0", "base", "bheld"]) + "; FBS-v-FBS " + ", ".join(f"{NM[k]} {pe(cb['gap_line'][k])}" for k in ["v0", "base", "bheld"]) + ".", ""]
L += ["### 7.2 CR-3a HFA prior (a) vs v0 on 2026", ""]
rows = []
for cls, nm in (("fb", "FBS-v-FBS"), ("fcs", "FBS-v-FCS")):
    c = C[cls]
    rows.append([nm + " all", c["pooled"]["base"]["n"], cell(c["pooled"]["v0"]), cell(c["pooled"]["base"]), f"{pe(c['base_vs_v0'])} ({pz(c['base_vs_v0'])})"])
    for p in PH[:5]:
        x = c["phase_base_vs_v0"][p]
        if x:
            rows.append([f"{nm} {p}", x["n"], cell(c["phase"][p]["v0"]), cell(c["phase"][p]["base"]), f"{pe(x)} ({pz(x)})"])
table(["cut", "n", "v0", "baseline (HFA prior a)", "baseline minus v0 (± SE; SE units)"], rows)
L += [f"**Registered rule (FBS-v-FBS overall <= 0 and weeks 0-2 <= 0): {'CONFIRMED' if C['confirmed_hfa_a'] else 'NOT CONFIRMED'}.** FBS-v-FBS {pe(cb['base_vs_v0'])} ({pz(cb['base_vs_v0'])} SE), weeks 0-2 {pe(cb['phase_base_vs_v0']['wk0-2'])} ({pz(cb['phase_base_vs_v0']['wk0-2'])} SE); "
      f"Brier {sg(cb['base_vs_v0']['d_brier'], 4)} ± {cb['base_vs_v0']['se_brier']:.4f}. 2014-2025 for comparison: FBS-v-FBS {pe(R['paired_base_vs_v0']['fb'])}, weeks 0-2 {pe(R['paired_base_vs_v0']['fb_phase']['wk0-2'])}. "
      f"On FBS-v-FCS the prior is **worse** in 2026 ({pe(cf['base_vs_v0'])}); CR-3c found it neutral there ({pe(R['paired_base_vs_v0']['fcs'])}); the FCS side is not what the HFA prior was claimed to fix.", ""]

# 8 limits
L += ["## 8. What this does and does not show", ""]
L += ["- The 2014-2025 pass is post-hoc: the variant was chosen from CR-3c's 2014-2025 result (the same data). It is not evidence beyond CR-3c's numbers; (b-held) = CR-3c (b) at its limit and gives the same results (equivalence check).",
      f"- The registered 2026 confirmation is **not met**, because FBS-v-FBS MAE is {sg(cb['bheld_vs_base']['d_mae'], 4)} points worse than baseline (a zero difference at the precision of the data; {abs(cb['bheld_vs_base']['d_mae'] / cb['bheld_vs_base']['se']):.2f} SE). The FBS-v-FCS part is confirmed with a larger effect than in 2014-2025 ({pe(cf['bheld_vs_base'])} vs {pe(PW['fcs'])}).",
      "- The FBS-v-FBS effect in 2014-2025 (-0.022 ± 0.006) is small and did not reproduce in 2026 (+0.000 ± 0.024); the FBS-v-FCS gain is the result that held up on 2026; FBS-v-FBS is unchanged there.",
      f"- Held level: the 2026 level moved from {R['lvl_final']['2026']['prior']:.1f} (prior) to {R['lvl_final']['2026']['free_final']:.1f} (so far), and (b-held)'s FBS-v-FCS bias is {sg(cf['pooled']['bheld']['bias'])}; it is a season-level error that the held level cannot correct. MAE is still {abs(cf['bheld_vs_base']['d_mae']):.1f} lower than the free-level baseline.",
      "- 2026 is partial (no postseason) and has about 127 FBS-v-FCS games, 119 of them in weeks 0-5; phase cells after week 5 have 3-5 games.",
      "- Not tested here: tuning anything on 2026, a variant that adapts the held level in-season (CR-3c found no gain in the 2014-2025 sample; 2026's 4.7-point shift is one season), and promoted/demoted teams.",
      "- Local DB, not prod. Nothing deployed; `L1_V0`, `cfb_rate_l1` and the site are unchanged; no ruling is made here.", ""]
(OUT / "cr3c2_results.md").write_text("\n".join(L))
print("rendered", len(L))
