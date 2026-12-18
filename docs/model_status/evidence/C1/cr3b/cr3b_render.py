"""Render evidence/C1/cr3b_results.md from cr3b_report.json (in evidence/C1/cr3b/).

    python docs/model_status/evidence/C1/cr3b/cr3b_render.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "cr3b_report.json").read_text())
L = []
NAMES = ["base", "cap60", "cap50", "cap42", "cap35", "cap28", "log", "tanh", "capfam"]
CANDS = NAMES[1:8]
LAB = {"base": "baseline (as-is, no cap)", "cap60": "cap 60", "cap50": "cap 50", "cap42": "cap 42", "cap35": "cap 35", "cap28": "cap 28",
       "log": "log (c nested)", "tanh": "tanh (c nested)", "capfam": "cap family (nested)"}
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
CNT = [str(y) for y in (2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025)]
ALL = [str(y) for y in range(2014, 2027)]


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


def zs(x):
    return f"{x['d_mae'] / x['se']:+.1f}"


rule, fit, const = R["rule"], R["fit"], R["const"]
PF, PP = R["pooled_fb"], R["paired_pooled_fb"]
base = PF["base"]["mae"]
w("# C1 CR-3b: margin cap / transform for L1")
w()
w("Pre-registration: `docs/model_status/prereg/C1_CR3b_cap.md` (committed `ae36018` before any result). Branch `audit/cfb-rating-cr3b` (from main `41902d6`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. "
  "Harness `evidence/C1/cr3b/cr3b_run.py` (runs the CR-2a harness unchanged, then rebuilds the L1 chain per margin treatment); this file from `cr3b_render.py`; predictions in `cr3b/cr3b_preds.npz`, every number in `cr3b/cr3b_report.json`. "
  "± is one paired game SE unless stated (SD of the per-game difference of absolute errors / √n; the season-block SE is beside it where it matters). Differences are variant − baseline in MAE points (negative = better). "
  "FBS-v-FBS held-out predictions on the 11 counted seasons (2014-2019, 2021-2025; 8,551 games) unless a table says otherwise; 2020 and 2026 are reported apart; **2026 is partial** (902 games to 2026-12-12, no bowls or playoff).")
w()

# ── 1 as-is ──────────────────────────────────────────────────────────────────────────────────
w("## 1. As-is")
w()
w(f"The working model clips each game margin before the ridge fit: `y = np.clip(s.margin, -params[\"cap\"], params[\"cap\"])` at [backend/cfb/l1.py:154](../../../../backend/cfb/l1.py#L154) (`solve_season`; the CR-2a harness's `Prep.__init__` repeats it for the batched solver), with **`cap = 100.0`** in `L1_V0` at [backend/cfb/l1.py:42](../../../../backend/cfb/l1.py#L42). "
  f"The largest margin in any season of the chain (2005-2026) is **{R['max_abs_margin']:.0f}**, so the clip never binds: **the as-is model is uncapped**, and the task's \"no cap\" variant is the baseline itself (identical predictions; not run separately). "
  "The V0-2 grid (l1.py:32) tried caps 17-35 and 100; CR-1's in-sample re-tune found cap 50, not adopted. The cap is the only margin transform in L1.")
w()
w("**Baseline** = the working L1: v0 (λ 3, κ 0.7, λ_fcs 2) + HFA (a) + FCS (b-held) + MC (CR-2a full-sample: lag weights [0.7, 0, 0.1, 0.2], κ 1.0, new-coach 0.9, fade k 4) + R (γ 1.5 on the 4-class recruiting z), constants fixed for every season and every variant. "
  f"Checks: with cap 100 and CR-2a's per-fold MC picks at γ = 0 the rebuilt predictions equal CR-2a's `pred_MC` (max difference {R['replication_pred_MC_max']:.1e}); the harness's batched-solver equivalence to `run_chain` held at 1.8e-12. "
  "Each variant replaces the clip by its transform f(margin) in **every** solve of the chain from 2005 (so priors, MC lags, the HFA and FCS-level carry-over are all on the variant's scale); predictions stay on the transformed-margin scale and are scored against the raw margin.")
w()

# ── answer ───────────────────────────────────────────────────────────────────────────────────
c60, c50, th, lg = rule["cap60"], rule["cap50"], rule["tanh"], rule["log"]
w("## Answer")
w()
w(f"**A cap is worth about 0.02 points of MAE at best (cap 50); a cap of 42 is a wash and caps of 35 and 28 hurt.** On FBS-v-FBS (11 counted seasons, nested LOSO) the baseline MAE is {base:.3f}.")
w()
w(f"- **Three candidates pass the pre-registered rule** (beat the baseline by > 2 paired SE pooled; 2026 not worse by > 1 SE; constant interior where one is fitted): **cap 60** {pd(c60['pooled'], 4)} ({-c60['pooled']['d_mae'] / c60['pooled']['se']:.1f} SE), "
  f"**cap 50** {pd(c50['pooled'], 4)} ({-c50['pooled']['d_mae'] / c50['pooled']['se']:.1f} SE), **tanh** (c = 100 in every fold) {pd(th['pooled'], 4)} ({-th['pooled']['d_mae'] / th['pooled']['se']:.1f} SE). "
  f"Cap 42 ({pd(rule['cap42']['pooled'], 4)}), log ({pd(lg['pooled'], 4)}) and caps 35 and 28 (worse: {pd(rule['cap35']['pooled'], 3)}, {pd(rule['cap28']['pooled'], 3)}) do not.")
w(f"- **The gains are tiny**: 0.009 (cap 60), 0.021 (cap 50), 0.019 (tanh) points of MAE, 0.07-0.16% of the baseline; Brier is unchanged to the fourth decimal ({PF['base']['brier']:.4f} vs {PF['cap50']['brier']:.4f}). "
  "Block SE (season to season) gives the same 2.3-2.6 SE; better in 9 / 9 / 8 of 11 seasons.")
w(f"- **Simplest passing candidate (the pre-registered tie-break) = cap 60**, but its gain ({-c60['pooled']['d_mae']:.4f}) is under the 0.01 MAE the pre-registration set for calling a pass a tie with the baseline, so the text calls it a tie: **no change is warranted by this evidence.** "
  "If a cap were ever adopted, the nested cap family picks **cap 50 in all 13 folds** (every LOSO fold, 2020 and 2026), the same as the full-sample minimum, so a cap of 50 is the stable choice; it costs weeks 0-2 "
  f"({pd(R['paired_phase_fb']['cap50']['wk0-2'])}, 1.8 SE worse) and helps weeks 6-9 and bowls ({pd(R['paired_phase_fb']['cap50']['wk6-9'])}, {pd(R['paired_phase_fb']['cap50']['bowl'])}). "
  "The strict reading of the rule (cap 60) and the practical reading (tie) differ; this is flagged for ruling, not decided here.")
w(f"- **Smooth compression does not beat a cap.** Log never beats the baseline for any c: its MAE falls monotonically as c grows toward the identity, so its constant sits at the grid edge (c = 140 after the one widening; interior fails). "
  f"Tanh's optimum is c = 100, which only compresses margins above about 40 (tanh(0.4) · 100 = 38): it behaves like a soft cap near 50-60 and passes with the same gain as cap 50.")
w(f"- **Blowouts are not noise to be removed.** Heavier compression (cap 35, 28; log with small c; tanh with c ≤ 35) cuts MAE in close games (|margin| ≤ 14: {R['desc']['base']['bands']['<=14']['mae']:.2f} → {R['desc']['cap28']['bands']['<=14']['mae']:.2f} at cap 28) but raises it in blowouts (> 28: {R['desc']['base']['bands']['>28']['mae']:.2f} → {R['desc']['cap28']['bands']['>28']['mae']:.2f}); net worse. Under cap 28, 6 of 7 phases are worse (bowls are the exception and improve steadily with compression: {pd(R['paired_phase_fb']['cap28']['bowl'])} at cap 28). FBS-v-FCS games get worse already at cap 50 ({R['pooled_fcs']['base']['mae']:.2f} → {R['pooled_fcs']['cap50']['mae']:.2f}).")
w(f"- **Where the small gain comes from.** The baseline's predictions are slightly too spread (calibration slope {R['desc']['base']['calib_slope']:.3f} of margin on prediction); cap 50 and tanh pull the slope to {R['desc']['cap50']['calib_slope']:.2f}-{R['desc']['tanh']['calib_slope']:.2f}. Scaling the baseline's own predictions by one constant ({R['desc_scale']['best']:.2f}, fitted in-sample, not a candidate) gives {R['desc_scale']['d_mae']:+.4f} ± {R['desc_scale']['se']:.4f}, about two thirds of cap 50's gain. So the cap gain is largely a mild shrinkage of the prediction scale, not robustness to blowout games in the fit.")
w(f"- **2026 (partial)**: cap 60 {pd(c60['c2026'])}, cap 50 {pd(c50['c2026'])}, tanh {pd(th['c2026'])}; none worse by > 1 SE. 2020 apart is in the season table.")
w()

# ── 2 constants ──────────────────────────────────────────────────────────────────────────────
w("## 2. Constants (nested LOSO)")
w()
w("Pooled counted-season FBS-v-FBS MAE of the working model at each constant (the objective each fold minimises, over the fit seasons; the table shows the full sample):")
w()
for fam, nm in (("log", "log c"), ("tanh", "tanh c"), ("cap", "cap")):
    cur = fit[fam]["full"]["curve"]
    w(f"**{nm}** (grid {fit[fam]['grid'][0]:g}…{fit[fam]['grid'][-1]:g}; widened {fit[fam]['widened'] or 'no'}; full-sample pick **{fit[fam]['full']['c']:g}**; edge picks {len(fit[fam]['edge'])} of 14; interior **{'yes' if not fit[fam]['edge'] else 'no'}**)")
    w()
    tbl(["c"] + [f"{float(c):g}" for c in cur], [["MAE"] + [f"{v:.4f}" for v in cur.values()]])
w(f"Folds: log picks c = {sorted({v['c'] for v in fit['log']['loso'].values()})} in all 13 folds; tanh {sorted({v['c'] for v in fit['tanh']['loso'].values()})}; cap family {sorted({v['c'] for v in fit['cap']['loso'].values()})}. "
  "Every fold picks the full-sample constant (the 10-season fit sets are almost the same set), so the nested figures here are close to in-sample; the fixed-cap rows have no fit at all. "
  f"The baseline (cap 100, unclipped) has pooled MAE {base:.4f}.")
w()

# ── 3 rule ───────────────────────────────────────────────────────────────────────────────────
w("## 3. Pass rule (pre-registered)")
w()
rows = []
for k in CANDS:
    r = rule[k]
    rows.append([LAB[k], pd(r["pooled"], 4), f"{-r['pooled']['d_mae'] / r['pooled']['se']:+.1f}", f"{r['block']['mean']:+.4f} ± {r['block']['se']:.4f} ({r['block']['better']}/{r['block']['seasons']})",
                 "yes" if r["pooled_gt_2se"] else "no", pd(R["paired_phase_fb"][k]["wk0-2"]) + (" (target)" if True else ""), "yes" if r["target_clause"] else "no",
                 ", ".join(r["phases_worse_1se"]) or "none", {None: "n/a (fixed)", True: "yes", False: "no (edge)"}[r["interior"]], pd(r["c2026"]), "yes" if r["c2026_ok"] else "no", "**PASS**" if r["pass"] else "fail"])
tbl(["candidate", "pooled Δ MAE ± game SE", "SE gained", "block mean ± SE (seasons better)", "> 2 SE pooled", "wk0-2 Δ (target)", "target clause", "phases worse > 1 SE", "interior", "2026 Δ", "2026 ok", "result"], rows)
w("The rule's first branch (pooled > 2 SE) carries all three passes; the target-phase branch (wk0-2) fails for every candidate: weeks 0-2 are the one phase where a cap is worse, not better (cap 60 +0.011 ± 0.008, cap 50 +0.039 ± 0.022, tanh +0.048 ± 0.026), so the pre-registered target-phase reason (blowouts dominate early ratings) is not supported. "
  "Passing the pooled branch does not require that no phase is worse; the \"phases worse\" column is reported for that reason (it lists phase cells with at least 30 games and Δ > +1 SE).")
w()
w("**Multiplicity.** Seven candidates were tested; the best of seven by pooled SE is cap 50 (2.6 SE). Its stability across folds (13 of 13) is what the nested cap family adds; it does not remove the best-of-seven selection of the cap grid itself, which the pre-registration fixed to the task's list. "
  "A Bonferroni-style reading at 7 candidates would put the bar near 2.7 SE, which none of the three clears (2.4-2.65).")
w()

# ── 4 pooled and phases ───────────────────────────────────────────────────────────────────────
w("## 4. MAE, bias and Brier")
w()
w("### 4.1 Pooled, FBS-v-FBS and FBS-v-FCS apart (11 counted seasons)")
w()
rows = []
for k in NAMES:
    a, f = PF[k], R["pooled_fcs"][k]
    rows.append([LAB[k], f"{a['mae']:.4f}", pd(PP.get(k), 4) if k != "base" else "–", f"{a['bias']:+.3f}", f"{a['brier']:.5f}",
                 f"{(PP[k]['d_brier'] * 1000):+.2f} ± {PP[k]['se_brier'] * 1000:.2f}" if k != "base" else "–", f"{f['mae']:.3f}", pd(R["paired_pooled_fcs"].get(k), 3) if k != "base" else "–", f"{f['bias']:+.2f}", f"{f['brier']:.4f}"])
tbl(["variant", "FBS-v-FBS MAE", "Δ vs base ± SE", "bias", "Brier", "Δ Brier ×1000 ± SE", "FBS-v-FCS MAE", "Δ vs base ± SE", "bias", "Brier"], rows)
w(f"Bias = mean(prediction − margin), home-side positive. n: FBS-v-FBS {PF['base']['n']}, FBS-v-FCS {R['pooled_fcs']['base']['n']}. Block means FBS-v-FCS (variant − base): " +
  "; ".join(f"{LAB[k]} {R['block_fcs'][k]['mean']:+.3f} ± {R['block_fcs'][k]['se']:.3f}" for k in ("cap60", "cap50", "tanh")) + ". FBS-v-FCS is worse under every candidate (the capped model understates how much better FBS teams are than FCS teams), by 0.04-0.14 points at caps 60-50.")
w()

for tag, nm in (("fb", "FBS-v-FBS"), ("fcs", "FBS-v-FCS")):
    w(f"### 4.{2 if tag == 'fb' else 3} By phase, {nm} (11 counted seasons): baseline MAE and Δ MAE ± SE")
    w()
    rows = []
    for p in PH:
        b = R[f"phase_{tag}"][p]["base"]
        if not b:
            continue
        rows.append([p, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}", f"{b['brier']:.4f}"] + [pd(R[f"paired_phase_{tag}"][k][p]) for k in CANDS])
    tbl(["phase", "n", "base MAE", "base bias", "base Brier"] + [LAB[k] for k in CANDS], rows)
    if tag == "fb":
        w("Slices asked for: **bowl** (n " + str(R["phase_fb"]["bowl"]["base"]["n"]) + ") and title games = **conference title games (ccg)** (n " + str(R["phase_fb"]["ccg"]["base"]["n"]) + ") and **playoff (cfp)** (n " + str(R["phase_fb"]["cfp"]["base"]["n"]) + "). "
          "Bowls improve under cap 50 and tanh (−0.044 ± 0.026, −0.062 ± 0.023); under cap 50 and tanh the conference title games and the playoff get worse (+0.03 to +0.10, 0.6-1.8 SE; the cells are small, so only the sign is informative), and bowls improve steadily as compression grows (cap 28: −0.256 ± 0.115). "
          "Cells under 150 games: ccg, cfp.")
        w()
        w("Brier by phase (Δ ×1000 vs base ± SE):")
        w()
        rows = []
        for p in PH:
            rows.append([p] + [f"{R['paired_phase_fb'][k][p]['d_brier'] * 1000:+.2f} ± {R['paired_phase_fb'][k][p]['se_brier'] * 1000:.2f}" for k in CANDS])
        tbl(["phase"] + [LAB[k] for k in CANDS], rows)
        w("Bias by phase (prediction − margin; variant minus base, then the base value in the table above): " + "; ".join(
            f"{p}: base {R['phase_fb'][p]['base']['bias']:+.2f}, cap 50 {R['phase_fb'][p]['cap50']['bias']:+.2f}, tanh {R['phase_fb'][p]['tanh']['bias']:+.2f}" for p in PH) + ".")
        w()

# ── seasons ──────────────────────────────────────────────────────────────────────────────────
w("### 4.4 By season, FBS-v-FBS: baseline MAE and Δ MAE ± SE (negative = better)")
w()
rows = []
for y in ALL:
    b = R["season_fb"][y]["base"]
    tag = " (COVID, not in fits)" if y == "2020" else " (partial)" if y == "2026" else ""
    rows.append([y + tag, b["n"], f"{b['mae']:.3f}", f"{b['bias']:+.2f}"] + [pd(R["paired_season_fb"][k][y]) for k in CANDS])
tbl(["season", "n", "base MAE", "base bias"] + [LAB[k] for k in CANDS], rows)
w("FBS-v-FCS by season (Δ MAE vs base; negative = better):")
w()
rows = []
for y in ALL:
    b = R["season_fcs"][y]["base"]
    rows.append([y, b["n"], f"{b['mae']:.2f}", f"{b['bias']:+.2f}"] + [pd(R["paired_season_fcs"][k][y], 2) for k in ("cap60", "cap50", "cap42", "cap28", "tanh")])
tbl(["season", "n", "base MAE", "base bias", "cap 60", "cap 50", "cap 42", "cap 28", "tanh"], rows)
w("Brier by season, FBS-v-FBS (baseline, then Δ ×1000 vs base):")
w()
rows = []
for y in ALL:
    rows.append([y, f"{R['season_fb'][y]['base']['brier']:.4f}"] + [f"{R['paired_season_fb'][k][y]['d_brier'] * 1000:+.2f}" for k in ("cap60", "cap50", "tanh")])
tbl(["season", "base Brier", "cap 60", "cap 50", "tanh"], rows)
w("2026 phases (FBS-v-FBS, Δ MAE ± SE; only phases with games): " + "; ".join(
    f"{p}: n {R['season_2026_phase']['cap50'][p]['n']}, cap 50 {pd(R['season_2026_phase']['cap50'][p])}, tanh {pd(R['season_2026_phase']['tanh'][p])}" for p in PH[:5] if R["season_2026_phase"]["cap50"][p]) + ".")
w()

# ── descriptive ──────────────────────────────────────────────────────────────────────────────
w("## 5. Descriptive: why compression costs, rating scale")
w()
rows = []
for k in NAMES:
    d = R["desc"][k]
    rows.append([LAB[k], f"{d['calib_slope']:.3f}", f"{d['pred_sd']:.2f}", f"{d['sd_final_rating_mean']:.2f}"] + [f"{d['bands'][b]['mae']:.2f} / {d['bands'][b]['bias_signed_toward_winner']:+.1f}" for b in ("<=14", "14-28", ">28")])
tbl(["variant", "calibration slope (margin on prediction)", "SD of predictions", "SD of final ratings (FBS, mean of seasons)", "|margin| ≤ 14: MAE / bias", "14-28: MAE / bias", "> 28: MAE / bias"], rows)
w("Bias in the bands is signed toward the winner (prediction − margin, times the sign of the margin), so a negative value means the model under-predicts the winning margin; it is large and negative in every row because a predicted margin is a regression to the mean (the band is chosen on the outcome). "
  "The comparison across rows is what matters: under cap 50 / tanh the rating scale shrinks by about 2% and 5%, the blowout band's MAE rises by 0.4-0.7 points and the close-game band's falls by 0.2-0.3; cap 28 shrinks the scale by about 21% and the calibration slope rises to 1.21 (predictions too compressed), which is the MAE cost in the table above. "
  f"The baseline's slope is below 1 ({R['desc']['base']['calib_slope']:.3f}), and the slope crosses 1 near cap 47; the best cap sits where the slope is closest to 1. "
  f"Descriptive check, one in-sample constant (not a candidate): the baseline's predictions times {R['desc_scale']['best']:.2f} give pooled MAE {R['desc_scale']['mae']:.4f} against {R['desc_scale']['mae_at_1']:.4f}, {R['desc_scale']['d_mae']:+.4f} ± {R['desc_scale']['se']:.4f}. "
  "No variant was rescaled; a rescaled model is a different candidate and was not tested.")
w()

# ── caveats ──────────────────────────────────────────────────────────────────────────────────
w("## 6. Caveats")
w()
w("- **Fixed working constants.** MC (CR-2a full-sample) and γ = 1.5 (CR-2b-3 full-sample) were fit under cap 100 on all counted seasons and are held for every variant; λ, κ, λ_fcs of v0 were also tuned uncapped. That favours the baseline, so the gains above are, if anything, understated; a joint re-tune was not done (not in the pre-registration).")
w("- **Nested LOSO is nearly in-sample for these constants.** Every fold picks the full-sample constant (cap 50; tanh c = 100; log at the edge). The cap grid is the task's, picked by the analyst's prior; the 2.3-2.6 SE gains are best-of-seven.")
w("- **Paired game SE** treats games as independent (a team's games share its rating). The season-block SE (11 seasons) agrees; with 11 blocks it is itself coarse.")
w("- **2026 is partial and no bowls.** It enters the rule only as \"not worse by > 1 SE\", which cap 60, cap 50 and tanh meet; cap 50 is +0.021 ± 0.031 (the wrong sign, within noise).")
w("- **Transform scale.** Log and tanh predictions are in transformed units and not rescaled; their small-c rows are penalised for it. At the chosen constants (tanh c = 100) the transform is close to the identity below about 40 points.")
w("- **Ratings published on the site would change units** under any transform, and the MC prior uses those ratings; adopting even a cap is a separate decision, as is any change to λ, κ or γ to go with it.")
w("- Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.")

(HERE.parent / "cr3b_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
