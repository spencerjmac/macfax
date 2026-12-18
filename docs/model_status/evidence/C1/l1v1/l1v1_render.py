"""Render evidence/C1/l1v1_results.md from l1v1_report.json (in evidence/C1/l1v1/).

    python docs/model_status/evidence/C1/l1v1/l1v1_render.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "l1v1_report.json").read_text())
L = []
LAB = {"v0": "v0 (committed)", "v1": "L1 v1", "v1t": "L1 v1 re-tuned", "last": "Last-season rating + HFA", "elo": "CFBD Elo", "line": "Closing line (median)"}
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
ALL = [str(y) for y in range(2014, 2027)]
CNT = [str(y) for y in (2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025)]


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
    return -x["d_mae"] / x["se"]


T = R["tune"]
FP = T["picks"]["full"]
PF, PV = R["pooled_fb"], R["p_vs_v0_pooled_fb"]
CL = R["clauses"]
b1, bt = R["block_vs_v0_fb"]["v1"], R["block_vs_v0_fb"]["v1t"]
G = R["line_gap_pooled"]

w("# C1 L1-V1: checkpoint at the end of the score-side track")
w()
w("Pre-registration: `docs/model_status/prereg/C1_L1V1_checkpoint.md` (committed `cf19612` before any result). Branch `audit/cfb-rating-l1v1` (from main `499fcf4`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. "
  "Harness `evidence/C1/l1v1/l1v1_run.py` (CR-2a harness, then the re-tune and the scoring), this file from `l1v1_render.py`; every number in `l1v1/l1v1_report.json`, predictions in `l1v1/l1v1_preds.npz`. "
  "Every FBS-v-FBS completed game, each predicted from games dated before its Eastern date (as-of, every week); pooled = the 11 counted seasons 2014-2019 and 2021-2025 (8,551 games); **2020 apart**; **2026 apart and partial** (775 FBS-v-FBS games to 2026-12-12; no bowls or playoff). "
  "± is one paired game SE (SD of the per-game difference of absolute errors / √n); differences are model − comparator in MAE points (negative = the model is better). The C3 bar clauses 1, 2, 4 are a **progress check**; the bar is for the final published rating.")
w()
w("**What is scored.** *v0* = the committed v0 (cap 100, λ 3, κ 0.7, λ_fcs 2; free HFA and FCS level), as CR-1 scored it. *L1 v1* = v0 + HFA (a) + FCS (b-held) + MC (weights [0.7, 0, 0.1, 0.2], new-coach 0.9) + R (γ 1.5 on the 4-class recruiting z), uncapped, at the constants CR-2a/2b-3 fit (k 4, f 0, κ 1.0, λ_fcs 2). "
  f"*L1 v1 re-tuned* = the same structure with k, f, κ and λ_fcs re-tuned jointly in nested LOSO. Replication checks: v1 equals CR-3b's `pred_base` (max difference {R['replication']['v1_vs_cr3b_pred_base']:.1e}); the rebuilt v0, Last+HFA and CFBD Elo equal CR-1's predictions for 2014-2025 (max {R['replication']['v0_vs_cr1']:.1e}, {R['replication']['last_vs_cr1']:.1e}, {R['replication']['elo_vs_cr1']:.1e}), "
  "so the 2026 columns for those use the same code.")
w()

# ── answer ───────────────────────────────────────────────────────────────────────────────────
w("## Answer")
w()
w(f"**L1 v1 clears clauses 1 and 4 and fails clause 2 on one cell; re-tuned, it clears all three.** (Progress check only.)")
w()
w(f"- **Re-tune: nothing to change.** The nested search is interior on its first grid (k 2-12, f 0-0.3, κ 0.7-1.3, λ_fcs 0.5-8; no widening needed): the full-sample pick is k {FP['k']:g}, f {FP['f']:g}, κ {FP['kappa']:g}, λ_fcs {FP['lam_fcs']:g}. "
  f"Only κ moves from v1's constants (1.0 → 0.9); f is flat from 0 to 0.2 (the fade never exceeds k within a 15-game season). In-sample gain {T['obj_v1'] - FP['obj']:.4f} MAE; **held out {pd(R['p_v1t_vs_v1']['pooled'], 4)}** (better in {R['p_v1t_vs_v1']['block']['better']} of 11 seasons; 2026 {pd(R['p_v1t_vs_v1']['c2026'])}). By phase it trades weeks 0-2 ({pd(R['p_v1t_vs_v1']['phase']['wk0-2'])}) for bowls ({pd(R['p_v1t_vs_v1']['phase']['bowl'])}). The surface around v1 is flat: one-at-a-time changes of one grid step cost 0.002-0.054 MAE (κ to 1.0, v1's value: 0.021).")
w(f"- **Clause 1 (pooled MAE better than v0 by > 2 SE and in ≥ 9 of 11 seasons): met by both.** MAE v0 {PF['v0']['mae']:.3f}, v1 {PF['v1']['mae']:.3f}, re-tuned {PF['v1t']['mae']:.3f}; v1 − v0 {pd(PV['v1'], 3)} ({z(PV['v1']):.1f} SE), re-tuned {pd(PV['v1t'], 3)} ({z(PV['v1t']):.1f} SE); better in 11 of 11 seasons both ways.")
w(f"- **Clause 2 (no phase worse than v0 by > 1 SE; beats last season's rating and CFBD Elo in weeks 0-2): v1 fails by one cell, re-tuned meets it.** Bowls: v1 − v0 {pd(R['p_vs_v0_phase_fb']['v1']['bowl'])} (1.02 SE, n 405), re-tuned {pd(R['p_vs_v0_phase_fb']['v1t']['bowl'])} (0.7 SE). "
  f"Weeks 0-2 (n 1,015): v1 − Last+HFA {pd(R['wk02_vs_bench']['v1']['last'])}, v1 − CFBD Elo {pd(R['wk02_vs_bench']['v1']['elo'])} (v0 was +0.29 and +0.18 behind them; the gain is 1.5 points of MAE in the phase). Re-tuned: {pd(R['wk02_vs_bench']['v1t']['last'])}, {pd(R['wk02_vs_bench']['v1t']['elo'])}. "
  "The bowl cell is a hair over the line and the re-tune moves it under by noise, so this clause is borderline for bowls either way.")
w(f"- **Clause 4 (constants interior): met.** Re-tuned: every fold and the full-sample pick interior on the first grid. v1's own constants are the CR-2a / CR-2b-3 full-sample picks (interior in those reports).")
w(f"- **Gap to the closing line (reported, target ≤ 0.25 pooled):** v0 {G['v0']['d_mae']:+.3f} ± {G['v0']['se']:.3f}, **v1 {G['v1']['d_mae']:+.3f} ± {G['v1']['se']:.3f}**, re-tuned {G['v1t']['d_mae']:+.3f} ± {G['v1t']['se']:.3f}; CFBD Elo {G['elo']['d_mae']:+.3f}. "
  f"Weeks 0-2 closed from +{R['line_gap_phase']['v0']['wk0-2']['d_mae']:.2f} to +{R['line_gap_phase']['v1']['wk0-2']['d_mae']:.2f}, weeks 3-5 from +{R['line_gap_phase']['v0']['wk3-5']['d_mae']:.2f} to +{R['line_gap_phase']['v1']['wk3-5']['d_mae']:.2f}; weeks 10+ unchanged (+0.33 to +0.35), bowls slightly wider (+0.67 to +0.77). The pooled gap is still about twice the target; it is a late-season and bowl gap now.")
w(f"- **2026 (partial):** v1 − v0 {pd(R['c2026']['vs_v0']['v1'])} ({z(R['c2026']['vs_v0']['v1']):.1f} SE), re-tuned {pd(R['c2026']['vs_v0']['v1t'])}; weeks 0-2 (n 100) v1 − Last+HFA {pd(R['wk02_vs_bench_2026']['v1']['last'])}, v1 − CFBD Elo {pd(R['wk02_vs_bench_2026']['v1']['elo'])}. 2020 apart: v1 − v0 {pd(R['p_vs_v0_season_fb']['v1']['2020'])}, re-tuned {pd(R['p_vs_v0_season_fb']['v1t']['2020'])}: the one season with no gain.")
w(f"- **Reference (not assessed):** Brier v0 {PF['v0']['brier']:.4f}, v1 {PF['v1']['brier']:.4f}, CFBD Elo {PF['elo']['brier']:.4f}, line {PF['line']['brier']:.4f}; v1 beats CFBD Elo on Brier pooled ({R['brier_paired_elo']['v1']['d_brier'] * 1000:+.2f} ± {R['brier_paired_elo']['v1']['se_brier'] * 1000:.2f} ×1000) and in {R['brier_wins']['v1>elo']} of 11 seasons. Calibration deciles: §3.")
w()

# ── 1 re-tune ────────────────────────────────────────────────────────────────────────────────
w("## 1. Re-tune (nested LOSO)")
w()
w("Constants searched jointly: k (the FBS prior pseudo-games; v0's λ), f (the prior fade: penalty = max(k, f·g/(1−f)), g = games so far), κ (the prior-mean scale; MC's κ), λ_fcs. Fixed: MC weights and new-coach shrink, γ = 1.5, the HFA rule, the FCS rules (level held; FCS team prior scale 0.7). "
  "Objective: pooled FBS-v-FBS all-weeks MAE over the fit seasons. Lags, HFA prior and FCS priors come from the CR-2a baseline chain (v0 constants), not re-run per grid point.")
w()
rd = T["rounds"]
w(f"Grid rounds: {len(rd)} (initial grid interior: edge picks {rd[-1]['edge'] or 'none'}). Final grid: k {T['final_grid']['k']}, f {T['final_grid']['f']}, κ {T['final_grid']['kappa']}, λ_fcs {T['final_grid']['lam_fcs']}; {T['n_configs']} (k, f, λ_fcs) configurations × {len(T['final_grid']['kappa'])} κ values. f = 0 counts as interior (the no-fade case; the grid cannot extend below it).")
w()
rows = [[y] + [f"{p[k]:g}" for k in ("k", "f", "kappa", "lam_fcs")] + [f"{p['obj']:.4f}"] for y, p in T["picks"].items()]
tbl(["fold (held-out season)", "k", "f", "κ", "λ_fcs", "fit-seasons MAE"], rows)
w(f"Six of the 11 LOSO folds pick the full-sample point (k 4, f 0, κ 0.9, λ_fcs 2); four pick the near-tied (k 3, f 0.2, κ 0.9, λ_fcs 1) (full-sample MAE {T['top'][5]['obj']:.4f} vs {T['top'][0]['obj']:.4f}) and one (2021) λ_fcs 4. κ = 0.9 in every fold; 2020, 2026 and full use the full-sample fit. "
  f"v1's current constants score {T['obj_v1']:.4f} on the same objective (full sample), the pick {FP['obj']:.4f}.")
w()
w("Profile of the full-sample objective, one constant at a time (others at the pick):")
w()
for p_, lab in (("k", "k"), ("kappa", "κ"), ("lam_fcs", "λ_fcs"), ("f", "f")):
    pr = T["profile"][p_]
    tbl([lab] + list(pr), [["MAE"] + [f"{v:.4f}" for v in pr.values()]])
w("Held-out comparison of the re-tuned constants against v1's: " + f"{pd(R['p_v1t_vs_v1']['pooled'], 4)} pooled (block {R['p_v1t_vs_v1']['block']['mean']:+.4f} ± {R['p_v1t_vs_v1']['block']['se']:.4f}, better in {R['p_v1t_vs_v1']['block']['better']}/11), "
  "by phase " + ", ".join(f"{p} {pd(R['p_v1t_vs_v1']['phase'][p])}" for p in PH) + ". The re-tune is within noise of v1 everywhere, so the two are treated as one model with a 0.006 MAE band.")
w()

# ── 2 progress check ─────────────────────────────────────────────────────────────────────────
w("## 2. Progress check against the C3 bar (clauses 1, 2, 4)")
w()
w("Against v0, every week, 2014-2025 (2020 apart), FBS-v-FBS, held-out predictions (v1: constants fixed, nothing fit on these games beyond CR-2a/2b-3's own full-sample picks; re-tuned: nested LOSO).")
w()
rows = []
for k in ("v1", "v1t"):
    c = CL[k]
    pw = PV[k]
    ph = R["p_vs_v0_phase_fb"][k]
    rows.append([LAB[k], f"{pd(pw, 3)} ({z(pw):.1f} SE)", f"{c['c1_seasons_better']}/11", "**met**" if c["c1"] else "not met",
                 ", ".join(f"{p} {pd(ph[p])}" for p in c["c2_phases_worse"]) or "none", pd(R["wk02_vs_bench"][k]["last"]), pd(R["wk02_vs_bench"][k]["elo"]), "**met**" if c["c2"] else "**not met**",
                 "interior" if c["c4_interior"] else "edge", "**met**" if c["c4_interior"] else "not met"])
tbl(["model", "clause 1: pooled v − v0 (SE)", "seasons better", "clause 1", "clause 2: phases worse > 1 SE", "wk0-2 − Last+HFA", "wk0-2 − CFBD Elo", "clause 2", "constants", "clause 4"], rows)

w("### 2.1 Pooled MAE, bias and seasons won (FBS-v-FBS)")
w()
rows = []
for k in ("v0", "v1", "v1t", "last", "elo", "line"):
    a = PF[k]
    rows.append([LAB[k], f"{a['mae']:.3f}", f"{a['bias']:+.3f}", pd(PV.get(k)) if k in PV else "–", f"{R['block_vs_v0_fb'][k]['better']}/11" if k in PV else "–",
                 (f"{R['block_vs_v0_fb'][k]['mean']:+.3f} ± {R['block_vs_v0_fb'][k]['se']:.3f}" if k in PV else "–")])
tbl(["model", "MAE", "bias", "Δ vs v0 ± game SE", "seasons better than v0", "block mean ± SE"], rows)
w("Last+HFA and CFBD Elo are CR-1's LOSO-mapped baselines (CFBD Elo on the games where the stored Elo exists). Bias = mean(prediction − margin), home side positive.")
w()
w("### 2.2 By season (FBS-v-FBS): MAE, then Δ vs v0")
w()
rows = []
for y in ALL:
    tag = " (COVID; apart)" if y == "2020" else " (partial; apart)" if y == "2026" else ""
    S = R["season_fb"][y]
    rows.append([y + tag, S["v0"]["n"], f"{S['v0']['mae']:.3f}", f"{S['v1']['mae']:.3f}", f"{S['v1t']['mae']:.3f}", f"{S['last']['mae']:.3f}", f"{S['elo']['mae']:.3f}" if S["elo"] else "–", f"{S['line']['mae']:.3f}" if S["line"] else "–",
                 pd(R["p_vs_v0_season_fb"]["v1"][y]), pd(R["p_vs_v0_season_fb"]["v1t"][y])])
tbl(["season", "n", "v0", "v1", "v1 re-tuned", "Last+HFA", "CFBD Elo", "line", "v1 − v0", "re-tuned − v0"], rows)
w("### 2.3 By phase (FBS-v-FBS, 11 counted seasons): MAE, then Δ vs v0")
w()
rows = []
for p in PH:
    S = R["phase_fb"][p]
    rows.append([p, S["v0"]["n"], f"{S['v0']['mae']:.3f}", f"{S['v1']['mae']:.3f}", f"{S['v1t']['mae']:.3f}", f"{S['last']['mae']:.3f}", f"{S['elo']['mae']:.3f}", f"{S['line']['mae']:.3f}",
                 pd(R["p_vs_v0_phase_fb"]["v1"][p]), pd(R["p_vs_v0_phase_fb"]["v1t"][p]), f"{S['v0']['bias']:+.2f} / {S['v1']['bias']:+.2f} / {S['v1t']['bias']:+.2f}"])
tbl(["phase", "n", "v0", "v1", "v1 re-tuned", "Last+HFA", "CFBD Elo", "line", "v1 − v0", "re-tuned − v0", "bias v0 / v1 / re-tuned"], rows)
w("Phase cells under 150 games (ccg 100, cfp 49) are read for sign only.")
w()
w("### 2.4 Weeks 0-2 against last season's rating and CFBD Elo")
w()
rows = []
for k in ("v0", "v1", "v1t"):
    rows.append([LAB[k], f"{R['phase_fb']['wk0-2'][k]['mae']:.3f}", pd(R["wk02_vs_bench"][k]["last"]), pd(R["wk02_vs_bench"][k]["elo"]), pd(R["wk02_vs_bench_2026"][k]["last"]), pd(R["wk02_vs_bench_2026"][k]["elo"])])
tbl(["model", "wk0-2 MAE (pooled)", "− Last+HFA", "− CFBD Elo", "2026: − Last+HFA (n 100)", "2026: − CFBD Elo (n 100)"], rows)
w(f"Last+HFA wk0-2 MAE {R['phase_fb']['wk0-2']['v0']['n'] and R['phase_fb']['wk0-2']['last']['mae']:.3f}, CFBD Elo {R['phase_fb']['wk0-2']['elo']['mae']:.3f}. By season (v1 − Last+HFA / v1 − CFBD Elo, wk0-2): " +
  "; ".join(f"{y} {R['wk02_vs_bench_season']['v1']['last'][y]['d_mae']:+.2f} / {R['wk02_vs_bench_season']['v1']['elo'][y]['d_mae']:+.2f}" for y in ALL if R["wk02_vs_bench_season"]["v1"]["last"][y]) + ".")
w()
w("### 2.5 Gap to the closing line (model MAE − line MAE, same games, median-of-providers line)")
w()
rows = []
for p in PH:
    rows.append([p, R["phase_fb"][p]["line"]["n"]] + [pd(R["line_gap_phase"][k][p]) for k in ("v0", "v1", "v1t")])
rows.append(["pooled", R["line_mae_pooled"]["n"]] + [pd(G[k]) for k in ("v0", "v1", "v1t")])
tbl(["phase", "n", "v0", "v1", "v1 re-tuned"], rows)
rows = []
for y in ALL:
    rows.append([y] + [pd(R["line_gap_season"][k][y]) for k in ("v0", "v1", "v1t")])
tbl(["season", "v0 − line", "v1 − line", "re-tuned − line"], rows)
w(f"Pooled line MAE {R['line_mae_pooled']['mae']:.3f}. Target ≤ 0.25 (reported, not a bar); v1's pooled gap {G['v1']['d_mae']:.3f}.")
w()
w("### 2.6 By week (FBS-v-FBS, 11 counted seasons): MAE")
w()
rows = []
for wk, S in R["week_fb"].items():
    if S["v0"] and S["v0"]["n"] >= 100:
        rows.append([wk, S["v0"]["n"]] + [f"{S[k]['mae']:.2f}" for k in ("v0", "v1", "v1t", "line")] + [f"{S['v1']['mae'] - S['v0']['mae']:+.2f}"])
tbl(["week", "n", "v0", "v1", "v1 re-tuned", "line", "v1 − v0"], rows)
w("### 2.7 FBS-v-FCS apart (constants unchanged by this task; FCS rules fixed)")
w()
rows = []
for k in ("v0", "v1", "v1t", "line"):
    a = R["pooled_fcs"][k]
    rows.append([LAB[k], a["n"], f"{a['mae']:.3f}", f"{a['bias']:+.2f}", f"{a['brier']:.4f}", pd(R["p_vs_v0_pooled_fcs"].get(k)) if k in R["p_vs_v0_pooled_fcs"] else "–"])
tbl(["model", "n", "MAE", "bias", "Brier", "Δ vs v0 ± SE"], rows)
rows = []
for p in PH:
    S = R["phase_fcs"][p]
    if not S["v0"]:
        continue
    rows.append([p, S["v0"]["n"], f"{S['v0']['mae']:.2f}", f"{S['v1']['mae']:.2f}", f"{S['v1t']['mae']:.2f}", f"{S['line']['mae']:.2f}" if S["line"] else "–", pd(R["p_vs_v0_phase_fcs"]["v1"][p]), pd(R["p_vs_v0_phase_fcs"]["v1t"][p])])
tbl(["phase", "n", "v0", "v1", "re-tuned", "line", "v1 − v0", "re-tuned − v0"], rows)

# ── 3 reference ──────────────────────────────────────────────────────────────────────────────
w("## 3. Brier and calibration deciles (reference only; WP is rebuilt in CR-7)")
w()
w("Brier = Φ(pred / σ), σ per held-out season = SD of the predictor's own residuals on the other 10 counted seasons (CR-1's rule; re-tuned: the fold's constants).")
w()
rows = []
for k in ("v0", "v1", "v1t", "elo", "line", "last"):
    rows.append([LAB[k], f"{PF[k]['brier']:.4f}", (f"{R['brier_paired_elo'][k]['d_brier'] * 1000:+.2f} ± {R['brier_paired_elo'][k]['se_brier'] * 1000:.2f}" if k in R["brier_paired_elo"] else "–"),
                 (f"{R['brier_wins'][k + '>elo']}/11" if k + ">elo" in R["brier_wins"] else "–")])
tbl(["model", "Brier (pooled)", "− CFBD Elo, ×1000 ± SE", "seasons better than CFBD Elo"], rows)
w("Equal-count deciles of the predicted win probability, pooled FBS-v-FBS (n per decile ≈ 855): observed − predicted, in percentage points.")
w()
D = R["deciles"]
rows = []
for k in ("v0", "v1", "v1t", "elo", "line"):
    rows.append([LAB[k]] + [f"{d['gap'] * 100:+.1f}" for d in D[k]] + [f"{sum(1 for d in D[k] if abs(d['gap']) <= 0.03)}/10"])
tbl(["model"] + [f"d{i + 1}" for i in range(10)] + ["within ±3 pts"], rows)
rows = [[LAB[k]] + [f"{d['pred']:.3f}" for d in D[k]] for k in ("v1", "elo")]
tbl(["mean predicted"] + [f"d{i + 1}" for i in range(10)], rows)
w("Clause 3 as a count (not assessed): v1 beats CFBD Elo on Brier pooled and in " + f"{R['brier_wins']['v1>elo']}/11 seasons; deciles within ±3 points: v1 {sum(1 for d in D['v1'] if abs(d['gap']) <= 0.03)}/10, re-tuned {sum(1 for d in D['v1t'] if abs(d['gap']) <= 0.03)}/10 (decile 3 of the re-tuned model is {D['v1t'][2]['gap'] * 100:+.1f}), v0 {sum(1 for d in D['v0'] if abs(d['gap']) <= 0.03)}/10. "
  "Every decile has ≈ 855 games, so the ≥ 200 rule applies to all ten.")
w()

# ── caveats ──────────────────────────────────────────────────────────────────────────────────
w("## 4. Caveats")
w()
w("- **Not an independent test.** v1's MC constants, γ and the HFA/FCS rules were chosen on these same 2014-2025 seasons (CR-2a nested LOSO for MC; CR-2b-3's γ is post-hoc, CR-3a/3c-2 chose the HFA and FCS rules by their own bars). The progress check measures how far the accumulated choices carry together, not a fresh held-out test; 2026 is the only season no step used, and it is partial.")
w("- **Re-tune scope.** Lags, HFA prior and FCS priors are those of the v0-constants baseline chain; a chain whose own finals feed forward (ERA-1) with re-tuned constants is a different object, not tuned. The re-tune searched four constants on 2-12 / 0-0.3 / 0.7-1.3 / 0.5-8 grids and found a flat surface; f is unidentified between 0 and 0.2.")
w("- **2020 and 2026.** 2020 (COVID) is apart and the only season v1 does not beat v0; 2026 has no bowls or playoff, so the bowl cell the progress check turns on is 2014-2025 only.")
w("- **Bowl cell.** 405 games; v1's +0.099 ± 0.097 is 1.02 SE, so clause 2 turns on a hair. CR-3b found bowls improve with a prediction shrink and CR-3d found bowl predictions want m ≈ 0.65; neither is applied here.")
w("- **Paired game SE** treats games as independent; season-block SE (11 seasons) is beside it for clause 1.")
w("- Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.")

(HERE.parent / "l1v1_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
