"""Render evidence/C5/ep3_results.md tables from ep3_report.json, ep3_cells_over_2.58.json and ep3_ytg75.json (answer and caveats hand-written below).
    python docs/model_status/evidence/C5/ep3_render.py"""
import json
from pathlib import Path

E = Path(__file__).resolve().parent
rep = json.loads((E / "ep3_report.json").read_text())
cells = json.loads((E / "ep3_cells_over_2.58.json").read_text())
y75 = json.loads((E / "ep3_ytg75.json").read_text())
M = rep["models"]
ANSWER = """**Neither model passes all three clauses, so nothing is kept, no per-play file is written, and the C5 card stays Failed.** The task's "Partial" outcome applies only if a model is kept (as the prereg says).

| Clause | M4 boosted trees | M3 per-down logit |
|---|---|---|
| (a) log loss beats baseline in all 12 seasons | pass | pass |
| (b) closure, drive-clustered z: no cell above 3.5, count above 2.58 ≤ 1.95 + 3 | **fail**: no cell above 3.5 (max z 3.4), but 12 cells above 2.58 against ≤ 4 allowed | **fail**: 8 cells above 3.5 (max 5.7), 17 above 2.58 |
| (c) smoothness at 1st & 10, 3rd & 3, 3rd & 10 | **fail** | pass |

- **Why the models fail, post hoc, descriptive.** M3's closure failure and M4's smoothness failure share one cause, a real spike at the own 25. M4's closure failure is a different thing: 12 cells just over 2.58, scattered over 2nd–4th down and not at the spike.
  - At 1st & 10 and yards-to-goal 75 (the own 25 after a touchback) there are 18,762 plays in 2023–2025, about 13× each neighbouring yard. 97% of them open their drive, and their observed EP is 0.27, against about 1.1 for drive-opening plays at the 74 and 76.
  - M4 fits that spike (EP 0.29 at the 75, 0.96 at the 74, 0.68 at the 76). That gives a 0.67 jump at 1st & 10, so it fails smoothness.
  - M3's curve is smooth and cannot. Its large cells near that spot (ytg 61–90, 7–10 yards) are biased by 0.1–0.2 points, with z up to 5.7.
  - M4 also fails smoothness at 3rd & 3 (a 0.45 jump at 91) and 3rd & 10 (0.34 at 17).
- **Clustering by drive changes almost nothing** (median SE ratio 1.00; game-half clusters give the same counts). The z-test is the same test as iid for these cells, so the failures are not a clustering artefact.
- **4th down is no longer the problem:** none of M3's cells above 3.5 is a 4th-down cell, and M4 has 3 of 12 cells above 2.58 on 4th down, the largest z 3.0 (4th & 2–3 at 61–70).
- **2026 (reported apart):** M4 has 3 cells above 2.58, none above 3.5 (allowed ≤ 3.58); M3 has 9 above 2.58, none above 3.5.
- **Refit check:** the final M3 and M4 refits reproduce the stored CR-4a-2 final EP to 2.4e-7.

**Rulings needed:**
(1) Allow a drive-start (first scrimmage play of the drive) feature, which targets the spike. That is a new model, a third attempt after this post-hoc bar.
(2) Or exclude yards-to-goal 75 from the smoothness check. The prereg did not, so that is a new rule.
(3) Or accept M4 as the working EP model without a pass.
"""
CAVEATS = """- **Post hoc.** The bar changed after two failures. A pass would have been weak evidence, and the failure here is not caused by the new bar being strict: clustering widened nothing.
- **Smoothness tolerance (+0.05 per yard) and the fixed state** (t 0.75, era 2023+) were set in the prereg before any curve was computed. The sensitivity states give the same pass/fail per model.
- **The failing-cell lists** are post hoc and descriptive. The 75-yard-line diagnosis uses only 2023–2025 and one situation (1st & 10), and its cause (why drive-opening plays at the 75 are worth much less than at the 74 and 76) was not investigated.
- **Clustering.** The drive is the cluster the task specified. Plays in different drives of one half share a next score; the game-half sensitivity captures that and counts the same.
- **Final fits vs held-out.** (b) uses held-out probabilities; (c) uses the final fits (all 12 seasons); the 2026 check uses the final fit.
"""
L = []
w = L.append
w("# C5 CR-4a-3: EP acceptance with a noise-aware closure rule (results)")
w("")
w("Branch `audit/cfb-ep3` (from `audit/cfb-ep2`). Pre-registration: `docs/model_status/prereg/C5_ep3_closure.md`, committed before any clustered z or "
  "smoothness curve was computed, **labelled post hoc**: the bar was changed after CR-4a and CR-4a-2 failed the fixed ±0.25 rule. No new models: M3 and M4 as "
  "CR-4a-2 fitted them (the refitted final models reproduce the stored final EP to 2.4e-7). Built by `python manage.py cfb_ep3_check --enable`. "
  "Report JSON: `evidence/C5/ep3_report.json`.")
w("")
w("## Answer")
w("")
w(ANSWER)
w("")
w("## 1. The three clauses")
w("")
w("| | M4 boosted trees | M3 per-down logit |")
w("|---|---|---|")
a4, a3 = M["M4"], M["M3"]
w(f"| (a) held-out log loss beats baseline every season | pass ({a4['a']['seasons_beating']}/12; pooled {a4['pooled_log_loss']:.4f}) | pass ({a3['a']['seasons_beating']}/12; pooled {a3['pooled_log_loss']:.4f}) |")
for key, label in (("n_over_3.5", "cells with abs z > 3.5 (must be 0)"), ("n_over_2.58", "cells with abs z > 2.58 (must be ≤ expected + 3)")):
    w(f"| (b) {label} | {a4['b']['drive_clustered'][key]} | {a3['b']['drive_clustered'][key]} |")
c4, c3 = a4["b"]["drive_clustered"], a3["b"]["drive_clustered"]
w(f"| (b) of {c4['n_cells']} cells: expected by chance {c4['expected_over_2.58']:.2f}, allowed ≤ {c4['allowed_over_2.58']:.2f} | | |")
w(f"| (b) verdict | **{'pass' if a4['b']['pass'] else 'FAIL'}** (count over 2.58) | **{'pass' if a3['b']['pass'] else 'FAIL'}** (max z and count) |")
w(f"| (c) smoothness (3 situations) | **{'pass' if a4['c']['pass'] else 'FAIL'}** | **{'pass' if a3['c']['pass'] else 'FAIL'}** |")
w(f"| All three | **{'PASS' if a4['pass_all'] else 'FAIL'}** | **{'PASS' if a3['pass_all'] else 'FAIL'}** |")
w("")
w(f"Kept: **{rep['kept'] or 'none'}**. Per-play files: {rep['plays_written'] if isinstance(rep['plays_written'], str) else 'written'}.")
w("")
w("## 2. Closure with clustered SEs (2014–2025, held out)")
w("")
cl = rep["clusters_2014_2025"]
w(f"Clusters: {cl['drives']:,} drives (the rule), {cl['game_halves']:,} game-halves (sensitivity). Clustering barely moves the SE: the median SE ratio, clustered over iid, is "
  f"{a4['b']['median_se_ratio_cluster_over_iid']:.2f} (M4) and {a3['b']['median_se_ratio_cluster_over_iid']:.2f} (M3), and game-half clusters agree. "
  "(Likely reason, not checked: a drive seldom puts more than one play into the same down × distance × yard-line cell.) Cells with abs z > 3.5 / > 2.58:")
w("")
w("| SE | M4 | M3 |")
w("|---|---|---|")
w(f"| drive-clustered (the rule) | {c4['n_over_3.5']} / {c4['n_over_2.58']} | {c3['n_over_3.5']} / {c3['n_over_2.58']} |")
for k, lab in (("iid", "iid"), ("game_half", "game-half clusters")):
    w(f"| {lab} | {a4['b']['sensitivity'][k]['n_over_3.5']} / {a4['b']['sensitivity'][k]['n_over_2.58']} | {a3['b']['sensitivity'][k]['n_over_3.5']} / {a3['b']['sensitivity'][k]['n_over_2.58']} |")
w(f"| fixed ±0.25 (CR-4a-2 rule, for continuity) | {a4['b']['fixed_0.25']['n_fail']} cells | {a3['b']['fixed_0.25']['n_fail']} cells |")
w("")
for m in ("M3", "M4"):
    w(f"### {m}: cells with abs z > 2.58 (drive-clustered)")
    w("")
    w("| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff | SE | z |")
    w("|---|---|---|---|---|---|---|")
    for c in cells[m]:
        mark = " **(4th)**" if c["cell"].startswith("4") else ""
        w(f"| {c['cell']}{mark} | {c['n']:,} | {c['pred']:+.2f} | {c['obs']:+.2f} | {c['diff']:+.3f} | {c['se']:.3f} | {c['z']:+.2f} |")
    w("")
w("### 2026 (final fit on 2014–2025; reported apart, not part of the acceptance)")
w("")
w("| Model | Log loss (baseline {:.4f}) | Cells ≥ 500 rows | abs z > 3.5 | abs z > 2.58 (allowed ≤) |".format(rep["baseline_2026_log_loss"]))
w("|---|---|---|---|---|")
for m in ("M4", "M3"):
    s = M[m]["b"]["season_2026"]
    d = s["drive_clustered"]
    w(f"| {m} | {s['log_loss']:.4f} | {d['n_cells']} | {d['n_over_3.5']} | {d['n_over_2.58']} ({d['allowed_over_2.58']:.2f}) |")
w("")
w("## 3. Smoothness (final fits; seconds left in half 1350, era 2023+, not goal-to-go)")
w("")
w("Rule: every adjacent step up in EP as yards to goal grows ≤ 0.05 and EP at 99 below EP at the nearest yard; every adjacent step ≤ 0.3 in size.")
w("")
w("| Model | Situation | Max rise (at ytg) | Max jump (at ytg) | EP first → last | Pass |")
w("|---|---|---|---|---|---|")
for m in ("M4", "M3"):
    for st, r in M[m]["c"]["scenarios"][0]["states"].items():
        w(f"| {m} | {st.replace('&', ' & ')} | {r['max_rise']:+.3f} ({r['max_rise_at']}) | {r['max_jump']:.3f} ({r['max_jump_at']}) | {r['ep_first']:+.2f} → {r['ep_last']:+.2f} | {'pass' if r['pass'] else 'FAIL'} |")
w("")
w("Sensitivity (t 0.25; era 2014–17): " + "; ".join(
    f"{m} " + ", ".join(f"{sc['label']}: {'pass' if sc['pass'] else 'fail'}" for sc in M[m]["c"]["scenarios"][1:]) for m in ("M4", "M3")) + ".")
w("")
w("### The jump at the own 25 (post hoc, descriptive)")
w("")
w("1st & 10, seasons 2023–2025. Observed = mean next-score points of plays at that yard line (`ep3_ytg75.py`); models = final fits at the primary state.")
w("")
w("| Yards to goal | Plays (2023–25) | Observed | M4 EP | M3 EP |")
w("|---|---|---|---|---|")
sm = {m: dict(zip(M[m]["c"]["scenarios"][0]["states"]["1&10"]["ytg"], M[m]["c"]["scenarios"][0]["states"]["1&10"]["ep"])) for m in ("M4", "M3")}
for y in range(72, 79):
    o = y75[str(y)]
    w(f"| {y} | {o['plays']:,} | {o['observed_mean_next_score']:+.2f} | {sm['M4'][y]:+.2f} | {sm['M3'][y]:+.2f} |")
w("")
s75 = y75["split_75"]
w(f"At yards-to-goal 75 (the own 25 after a touchback) 1st & 10 has {y75['75']['plays']:,} plays, about 13× its neighbours, and {s75['first_ep_row_of_drive_share']:.0%} of them are the first "
  f"scrimmage play of a drive. Their observed EP is {s75['observed_first']:+.2f}, against {y75['split_74']['observed_first']:+.2f} and {y75['split_76']['observed_first']:+.2f} for drive-opening plays at the 74 and 76. "
  "M4 fits this spike (EP +0.29 at the 75, +0.96 at the 74, +0.68 at the 76), which is why it fails smoothness at the 74/75 and 75/76 steps; "
  "M3's smooth curve cannot follow it, which is why its large ytg 61–90, 7–10 yard cells carry 0.1–0.2 of systematic bias (over-predicted at 71–80, under-predicted at 61–70 and 81–90).")
w("")
w("## 4. Per-play EP and EPA")
w("")
w("**Not written: neither model is kept.** The per-play files, with the PPA agreement, remain to be produced once a model is kept (`cfb_ep3_check` writes them from the kept model after a disk-floor check; free disk was 10.9 GiB at the start of this run).")
w("")
w("## 5. Caveats")
w("")
w(CAVEATS)
(E / "ep3_results.md").write_text("\n".join(L) + "\n")
