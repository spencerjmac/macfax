"""Render evidence/C1/cr3d_results.md from cr3d_report.json and cr3d_coverage.json (in evidence/C1/cr3d/).

    python docs/model_status/evidence/C1/cr3d/cr3d_render.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "cr3d_report.json").read_text())
CV = json.loads((HERE / "cr3d_coverage.json").read_text())
L = []
MOD = ["bundle", "a", "b", "c", "d", "e", "-a", "-b", "-c", "-d", "-e"]
LAB = {"base": "baseline", "bundle": "bundle (a-e)", "a": "(a) scale alone", "b": "(b) game-type alone", "c": "(c) travel alone", "d": "(d) rest alone",
       "e": "(e) altitude alone", "-a": "bundle − (a)", "-b": "bundle − (b)", "-c": "bundle − (c)", "-d": "bundle − (d)", "-e": "bundle − (e)"}
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
ALL = [str(y) for y in range(2014, 2027)]
KEYS = ["s", "mb", "mc", "mt", "tau", "rho", "alpha", "T"]
KL = {"s": "s", "mb": "m_bowl", "mc": "m_cfp", "mt": "m_ccg", "tau": "τ", "rho": "ρ", "alpha": "α", "T": "T"}


def w(x=""):
    L.append(x)


def tbl(head, rows):
    w("| " + " | ".join(str(h) for h in head) + " |")
    w("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        w("| " + " | ".join(str(c) for c in r) + " |")
    w()


def pd(x, d=3):
    return "–" if not x else f"{x['d_mae']:+.{d}f} ± {x['se']:.{d}f}"


def z(x):
    return x["d_mae"] / x["se"]


def pct(v):
    return f"{100 * v:.2f}%"


rule, fit = R["rule"], R["fit"]
PF = R["pooled_fb"]
B = rule["bundle"]
pk = fit["bundle"]["picks"]

w("# C1 CR-3d: context adjustments to L1 predictions")
w()
w("Pre-registration: `docs/model_status/prereg/C1_CR3d_context.md` (committed `3d7b114` with the step-0 coverage check, amended `0574232` before any result: interior rule for T). "
  "Branch `audit/cfb-rating-cr3d` (from main `684b73b`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. "
  "Harness: `evidence/C1/cr3d/cr3d_coverage.py` (step 0), `cr3d_features.py` (inputs), `cr3d_run.py` (fits and tables), this file from `cr3d_render.py`; every number in `cr3d/cr3d_report.json` and `cr3d/cr3d_coverage.json`, predictions in `cr3d/cr3d_preds.npz`. "
  "± is one paired game SE (SD of the per-game difference of absolute errors / √n); differences are model − baseline in MAE points (negative = better). FBS-v-FBS held-out (nested LOSO) predictions on the 11 counted seasons (2014-2019, 2021-2025; 8,551 games) unless stated; 2020 and 2026 apart; **2026 is partial** (to 2026-12-12; no bowls or playoff).")
w()

# ── 0 coverage ──────────────────────────────────────────────────────────────────────────────
c, cf = CV["coverage"]["fbs_v_fbs"], CV["coverage"]["fbs_v_fcs"]
w("## 0. Coverage (step 0, checked before the pre-registration)")
w()
rows = []
for k, lab in (("venue_coords", "venue coordinates"), ("venue_elev", "venue elevation"), ("campus_coords_both", "campus coordinates, both teams"),
               ("campus_elev_both", "campus elevation, both teams"), ("kickoff_date", "kickoff date"), ("rest_both_known", "previous game in the data, both teams"), ("all_inputs", "all location inputs")):
    rows.append([lab, pct(c["all"][k]), pct(min(v[k] for y, v in c.items() if y != "all")), pct(cf["all"][k])])
tbl(["input", f"FBS-v-FBS (n {c['all']['n']})", "FBS-v-FBS worst season", f"FBS-v-FCS (n {cf['all']['n']})"], rows)
w("All location and date inputs cover > 99% of FBS games in every season, so the task went ahead. \"Previous game in the data\" is not a gap for FBS teams (the 6.4% without one are first games of the season); for FCS teams it is (their games against FCS opponents are not in the data), so FBS-v-FCS rest uses 7 days for an unknown FCS side. "
  "Campus = the team's current home venue; elevation in metres. 25 FBS-v-FBS non-neutral games are more than 50 miles from the home team's campus venue (alternate home sites), which the home-travel term covers.")
w()

# ── answer ──────────────────────────────────────────────────────────────────────────────────
w("## Answer")
w()
w(f"**The bundle fails.** Pooled FBS-v-FBS {pd(B['pooled'], 4)} ({-z(B['pooled']):.1f} SE; baseline MAE {PF['base']['mae']:.3f}): short of 2 SE. "
  f"Neither target slice reaches 2 SE: bowls {pd(B['targets']['bowls'])} ({-z(B['targets']['bowls']):.1f} SE), title games (ccg + CFP) {pd(B['targets']['title'])}; weeks 0-2 are worse by > 1 SE ({pd(R['paired_phase_fb']['bundle']['wk0-2'])}). "
  f"And the constants are **not interior**: the altitude threshold T sits at the lower edge (250 m, after the one widening) in every fold with α ≠ 0. 2026 is fine ({pd(B['c2026'])}).")
w()
w("By component (ablation, §3):")
w()
w(f"- **(a) Scale** is the largest single piece: alone {pd(R['paired_pooled_fb']['a'], 4)} (s 0.94-0.96 across folds, 0.95 full-sample, as CR-3b's descriptive check found); dropping it from the bundle costs {pd(R['drop_vs_bundle']['a']['pooled'], 4)}. It improves bowls ({pd(R['paired_slice_fb']['a']['bowls'])}, {-z(R['paired_slice_fb']['a']['bowls']):.1f} SE) but hurts title games ({pd(R['paired_slice_fb']['a']['title'])}).")
w(f"- **(b) Game-type multipliers**: bowls want **less** spread (m_bowl {min(v['mb'] for v in pk.values()):.2f}-{max(v['mb'] for v in pk.values()):.2f} on top of s), conference title games and the CFP **more** (m_ccg {min(v['mt'] for v in pk.values()):.2f}-{max(v['mt'] for v in pk.values()):.2f}, m_cfp {min(v['mc'] for v in pk.values()):.2f}-{max(v['mc'] for v in pk.values()):.2f}, unstable: 49 CFP games). "
  f"Alone {pd(R['paired_pooled_fb']['b'], 4)}; bowls {pd(R['paired_slice_fb']['b']['bowls'])} (the bowl SE is large: the shrink moves each bowl prediction by several points, for better or worse).")
w(f"- **(c) Travel** τ = {pk['full']['tau']:+.1f} points per 1,000 miles of extra visitor travel (folds {min(v['tau'] for v in pk.values()):.1f}-{max(v['tau'] for v in pk.values()):.1f}); alone {pd(R['paired_pooled_fb']['c'], 4)}. The direction is the expected one; the size is too small to measure.")
w(f"- **(d) Rest** ρ = {pk['full']['rho']:+.2f} points per day of rest advantage (folds {min(v['rho'] for v in pk.values()):.2f}-{max(v['rho'] for v in pk.values()):.2f}; a bye against a normal week, 7 days, ≈ +1.1 points); alone {pd(R['paired_pooled_fb']['d'], 4)}. "
  f"The baseline's residual is +{R['desc']['resid_by_band']['rest_diff']['>=3']['mean_resid']:.1f} ± {R['desc']['resid_by_band']['rest_diff']['>=3']['se']:.1f} points for home teams with ≥ 3 more rest days (n {R['desc']['resid_by_band']['rest_diff']['>=3']['n']}), but the −1..−2-day cell goes the other way, so the linear term buys little.")
w(f"- **(e) Altitude** α = {pk['full']['alpha']:+.2f} points per 1,000 m of venue height above both the visitor's campus and T, with **T at its lower edge (250 m)**: the fit wants no threshold, i.e. an elevation-gain effect, not a high-altitude one; one fold jumps to α 7.25 with T 1,250. Alone {pd(R['paired_pooled_fb']['e'], 4)}. "
  f"Baseline residual for visitors climbing > 500 m: +{R['desc']['resid_by_band']['altitude_1000']['visitor gain > 0.5 km']['mean_resid']:.1f} ± {R['desc']['resid_by_band']['altitude_1000']['visitor gain > 0.5 km']['se']:.1f} (n {R['desc']['resid_by_band']['altitude_1000']['visitor gain > 0.5 km']['n']}).")
w(f"- **Post-hoc, not a candidate:** the bundle without altitude (\"bundle − (e)\") has interior constants and reaches {pd(R['paired_pooled_fb']['-e'], 4)} ({-z(R['paired_pooled_fb']['-e']):.2f} SE), with 2026 {pd(R['c2026']['-e'])}. It was not pre-registered as a candidate (ablations carry no rule), it was found by looking at the ablation table, and it clears 2 SE by 0.03 SE; it is a lead for a future pre-registered test, not a pass.")
w(f"- **Sizes are small everywhere**: the best model moves pooled MAE by 0.02-0.03 points (0.2%); Brier moves by < 0.0002. FBS-v-FCS (constants fitted on FBS-v-FBS, applied as is): bundle {pd(R['paired_pooled_fcs']['bundle'])}.")
w()

# ── 1 rule ──────────────────────────────────────────────────────────────────────────────────
w("## 1. Pass rule (bundle; pre-registered)")
w()
tbl(["test", "value", "met"], [
    ["pooled FBS-v-FBS > 2 paired SE", f"{pd(B['pooled'], 4)} ({-z(B['pooled']):.2f} SE); block {R['block_fb']['bundle']['mean']:+.4f} ± {R['block_fb']['bundle']['se']:.4f}, better in {R['block_fb']['bundle']['better']}/11 seasons", "no"],
    ["target slice bowls > 2 SE", f"{pd(B['targets']['bowls'])} ({-z(B['targets']['bowls']):.2f} SE; n {B['targets']['bowls']['n']})", "no"],
    ["target slice title games (ccg + CFP) > 2 SE", f"{pd(B['targets']['title'])} ({-z(B['targets']['title']):.2f} SE; n {B['targets']['title']['n']})", "no"],
    ["no phase worse by > 1 SE (cells ≥ 30)", "worse: " + (", ".join(B["phases_worse_1se"]) or "none"), "no" if B["phases_worse_1se"] else "yes"],
    ["constants interior", "T at the lower edge 250 m in " + str(sum(1 for e in fit["bundle"]["edges"] if e[1] == "T")) + " of 14 fits (after widening T low and m_cfp high once)", "no"],
    ["2026 not worse by > 1 SE", pd(B["c2026"]), "yes"],
    ["**result**", "", "**FAIL**"]])

# ── 2 constants ─────────────────────────────────────────────────────────────────────────────
w("## 2. Constants (bundle, nested LOSO)")
w()
rows = [[y] + [f"{pk[y][k]:g}" for k in KEYS] + [f"{pk[y]['obj']:.4f}", pk[y]["sweeps"]] for y in list(pk)]
tbl(["fold (held-out season)"] + [KL[k] for k in KEYS] + ["fit MAE", "sweeps"], rows)
w("s multiplies every prediction; m_bowl / m_cfp / m_ccg multiply s for their game type; τ points per 1,000 miles of (visitor − home) travel; ρ points per day of (home − visitor) rest, rest clipped to 5-14; α points per 1,000 m of (visitor − home) height gain above max(own campus, T); T in metres. "
  f"Grids widened once: {fit['bundle']['widened']}. Fold \"2020\" and \"2026\" = fit on all 11 counted seasons, as \"full\".")
w()
w("Ablation fits (full-sample constants; interior):")
w()
rows = []
for m in MOD[1:]:
    f = fit[m]["picks"]["full"]
    rows.append([LAB[m]] + [f"{f[k]:g}" for k in KEYS] + ["yes" if fit[m]["interior"] else "no: " + ", ".join(sorted({e[1] for e in fit[m]["edges"]}))])
tbl(["model"] + [KL[k] for k in KEYS] + ["interior"], rows)

# ── 3 ablation ──────────────────────────────────────────────────────────────────────────────
w("## 3. Ablation")
w()
rows = []
for m in MOD:
    p, s_, c26 = R["paired_pooled_fb"][m], R["paired_slice_fb"][m], R["c2026"][m]
    rows.append([LAB[m], pd(p, 4), f"{-z(p):+.1f}", f"{R['block_fb'][m]['better']}/11", pd(s_["bowls"]), pd(s_["title"]), pd(R["paired_phase_fb"][m]["wk0-2"]), pd(c26), f"{p['d_brier'] * 1000:+.2f} ± {p['se_brier'] * 1000:.2f}",
                 pd(R["paired_pooled_fcs"][m]), "yes" if fit[m]["interior"] else "no"])
tbl(["model", "pooled Δ MAE ± SE", "SE gained", "seasons better", "bowls", "title games", "wk0-2", "2026", "Δ Brier ×1000", "FBS-v-FCS Δ MAE", "interior"], rows)
w("Drop-one against the full bundle (positive = the component helped the bundle):")
w()
rows = [[f"(" + cp + ")", pd(d["pooled"], 4), pd(d["bowls"]), pd(d["title"]), pd(d["2026"])] for cp, d in R["drop_vs_bundle"].items()]
tbl(["component removed", "pooled", "bowls", "title games", "2026"], rows)

# ── 4 tables ────────────────────────────────────────────────────────────────────────────────
w("## 4. MAE, bias and Brier")
w()
w("### 4.1 Pooled (11 counted seasons)")
w()
rows = []
for m in ["base"] + MOD:
    a, f = PF[m], R["pooled_fcs"][m]
    rows.append([LAB[m], f"{a['mae']:.4f}", f"{a['bias']:+.3f}", f"{a['brier']:.5f}", f"{R['desc']['calib_slope'][m]:.3f}", f"{f['mae']:.3f}", f"{f['bias']:+.2f}", f"{f['brier']:.4f}"])
tbl(["model", "FBS-v-FBS MAE", "bias", "Brier", "calibration slope", "FBS-v-FCS MAE", "bias", "Brier"], rows)
w("Bias = mean(prediction − margin), home side. Calibration slope = slope of the margin on the prediction (FBS-v-FBS); 1 = calibrated spread.")
w()
w("### 4.2 By phase, FBS-v-FBS: baseline, then Δ MAE ± SE")
w()
SH = ["bundle", "a", "b", "c", "d", "e", "-e"]
rows = []
for p in PH:
    b = R["phase_fb"][p]["base"]
    rows.append([p, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R["paired_phase_fb"][m][p]) for m in SH])
tbl(["phase", "n", "MAE", "bias", "Brier"] + [LAB[m] for m in SH], rows)
w("Bias by phase (bundle vs baseline): " + "; ".join(f"{p} {R['phase_fb'][p]['base']['bias']:+.2f} → {R['phase_fb'][p]['bundle']['bias']:+.2f}" for p in PH) + ". "
  "Brier by phase (bundle − baseline, ×1000): " + "; ".join(f"{p} {R['paired_phase_fb']['bundle'][p]['d_brier'] * 1000:+.2f} ± {R['paired_phase_fb']['bundle'][p]['se_brier'] * 1000:.2f}" for p in PH) + ".")
w()
w("### 4.3 Bowl and title-game slices, FBS-v-FBS")
w()
rows = []
for sl, lab in (("bowls", "bowls (non-CFP)"), ("title", "title games (ccg + CFP)"), ("ccg", "conference title games"), ("cfp", "CFP")):
    b = R["slice_fb"][sl]["base"]
    rows.append([lab, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R["paired_slice_fb"][m][sl]) for m in SH] +
                [f"{R['block_slice_fb']['bundle'][sl]['mean']:+.3f} ± {R['block_slice_fb']['bundle'][sl]['se']:.3f}" if R["block_slice_fb"]["bundle"][sl] else "–"])
tbl(["slice", "n", "MAE", "bias", "Brier"] + [LAB[m] for m in SH] + ["bundle block mean ± SE"], rows)
w("Brier in the slices (bundle − baseline ×1000): " + "; ".join(f"{sl} {R['paired_slice_fb']['bundle'][sl]['d_brier'] * 1000:+.2f} ± {R['paired_slice_fb']['bundle'][sl]['se_brier'] * 1000:.2f}" for sl in ("bowls", "title", "ccg", "cfp")) +
  ". CFP (49 games) and ccg (100) are small: read the sign only.")
w()
w("### 4.4 By phase, FBS-v-FCS (constants from FBS-v-FBS)")
w()
rows = []
for p in PH:
    b = R["phase_fcs"][p]["base"]
    if not b:
        continue
    rows.append([p, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R["paired_phase_fcs"][m][p]) for m in SH])
tbl(["phase", "n", "MAE", "bias", "Brier"] + [LAB[m] for m in SH], rows)
w("### 4.5 By season, FBS-v-FBS: baseline, then Δ MAE ± SE")
w()
rows = []
for y in ALL:
    b = R["season_fb"][y]["base"]
    tag = " (COVID; not in fits)" if y == "2020" else " (partial)" if y == "2026" else ""
    rows.append([y + tag, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R["paired_season_fb"][m][y]) for m in SH] + [f"{R['paired_season_fb']['bundle'][y]['d_brier'] * 1000:+.2f}"])
tbl(["season", "n", "MAE", "bias", "Brier"] + [LAB[m] for m in SH] + ["bundle Δ Brier ×1000"], rows)
w("2026 by phase (bundle): " + "; ".join(f"{p} n {R['c2026_phase']['bundle'][p]['n']} {pd(R['c2026_phase']['bundle'][p])}" for p in PH[:5] if R["c2026_phase"]["bundle"][p]) + ".")
w()
w("### 4.6 By season, FBS-v-FCS: baseline, then Δ MAE ± SE")
w()
rows = []
for y in ALL:
    b = R["season_fcs"][y]["base"]
    rows.append([y, b["n"], f"{b['mae']:.2f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R["paired_season_fcs"][m][y], 2) for m in ("bundle", "a", "c", "d", "e")])
tbl(["season", "n", "MAE", "bias", "Brier", "bundle", "(a)", "(c)", "(d)", "(e)"], rows)

# ── 5 descriptive ───────────────────────────────────────────────────────────────────────────
D = R["desc"]
w("## 5. Descriptive: the inputs and the baseline's residuals")
w()
w(f"FBS-v-FBS counted games: {D['neutral_fb']} neutral-site; bowls {D['type_counts']['bowl']}, CFP {D['type_counts']['cfp']}, ccg {D['type_counts']['ccg']}. "
  f"Visitor travel to campus games: median {D['travel']['away_campus_games_p50']:.0f} miles; (visitor − home) travel in thousands of miles has SD {D['travel']['xtr_sd']:.2f} (10th / 90th percentile {D['travel']['xtr_p10']:.2f} / {D['travel']['xtr_p90']:.2f}). "
  "Rest difference (home − visitor, days, after clipping to 5-14): " + ", ".join(f"{k}: {v}" for k, v in D["rest"]["diff_counts"].items()) + ". "
  "Games with a non-zero altitude term by threshold T: " + ", ".join(f"T {float(k):g} m: {v['games_nonzero']} (mean |gain| {v['mean_abs_nonzero']:.2f} km)" for k, v in D["altitude"].items()) + ".")
w()
w("Baseline residual (margin − prediction; positive = the home side did better than predicted), FBS-v-FBS counted:")
w()
rows = []
for feat, lab in (("travel_xtr", "visitor − home travel (1,000 mi)"), ("rest_diff", "home − visitor rest (days)"), ("altitude_1000", "height gain above max(campus, 1,000 m)")):
    for band, v in D["resid_by_band"][feat].items():
        rows.append([lab, band, v["n"], f"{v['mean_resid']:+.2f} ± {v['se']:.2f}" if v["se"] is not None else f"{v['mean_resid']:+.2f}"])
tbl(["feature", "band", "n", "mean residual ± SE"], rows)

# ── 6 caveats ───────────────────────────────────────────────────────────────────────────────
w("## 6. Caveats")
w()
w("- **(a) is post-hoc** (motivated by CR-3b's calibration slope), and the bundle's 8 constants are fit by coordinate descent on grids; the descent can stop at a local optimum (every fit converged in ≤ " + str(max(v["sweeps"] for m in MOD for v in fit[m]["picks"].values())) + " sweeps).")
w("- **Multiplier and slice samples are small**: 405 bowls, 100 conference title games, 49 CFP games over 11 seasons; m_cfp moves between 1.1 and 1.7 across folds.")
w("- **Campus = current home venue**, so a team that moved stadium (same city in every case checked) is placed at its current one; altitude uses the game venue's own elevation, so venue moves are handled there.")
w("- **FBS-v-FCS rest** is mostly unknown on the FCS side (7 days assumed), and the constants were fit on FBS-v-FBS only.")
w("- **Paired game SE** treats games as independent; the season-block view is shown beside it.")
w("- Prediction-level adjustments only: ratings, priors and the HFA fit are unchanged. Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.")

(HERE.parent / "cr3d_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
