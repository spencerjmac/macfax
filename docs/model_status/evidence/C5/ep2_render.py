"""Render docs/model_status/evidence/C5/ep2_results.md from cfb_ep2_build's report_ep2.json.

    python docs/model_status/evidence/C5/ep2_render.py docs/model_status/evidence/C5/ep2_report.json docs/model_status/evidence/C5/ep2_results.md
"""
import json
import sys
from pathlib import Path

rep = json.loads(Path(sys.argv[1]).expanduser().read_text())
OUT = Path(sys.argv[2])
DIST = ("1", "2-3", "4-6", "7-10", "11-15", "16+")
YTG = ("1-10", "11-20", "21-30", "31-40", "41-50", "51-60", "61-70", "71-80", "81-90", "91-99")
NAMES = {"M1": "M1 linear logit (CR-4a)", "M2": "M2 splines (CR-4a fallback)", "M3": "M3 per-down logit",
         "M4": "M4 boosted trees"}
MS = rep["models"]


def cell(k):
    return f"{k // 60 + 1} & {DIST[(k % 60) // 10]}, ytg {YTG[k % 10]}"


L = []
w = L.append
w("# C5 CR-4a-2: MacFax expected points model, second attempt (results)")
w("")
w("Branch `audit/cfb-ep2` (from `audit/cfb-ep`). Pre-registration: `docs/model_status/prereg/C5_ep2.md`, committed before any fit; "
  "labelled a second attempt after CR-4a failed closure (`evidence/C5/ep_results.md`). Same data, play rules and stalled-clock "
  "option A as CR-4a; same bar. Built by `python manage.py cfb_ep2_build --enable fit|assemble` (`backend/cfb/ep.py`, off by default). "
  "Report JSON: `evidence/C5/ep2_report.json`.")
w("")
w("## Answer")
w("")
w("")
w("## 1. Bar, model by model (held-out LOSO 2014–2025)")
w("")
w("| Model | Pooled log loss | Baseline | Seasons beating baseline | Joint cells ≥ 500 | Cells outside ±0.25 | of which 4th down | Worst |diff| | Pass |")
w("|---|---|---|---|---|---|---|---|---|")
for m, e in MS.items():
    j = e["closure_joint"]
    w(f"| {NAMES[m]} | {e['pooled']['model']:.4f} | {e['pooled']['baseline']:.4f} | {e['seasons_beating_baseline']}/12 | {j['n_cells']} | "
      f"{j['n_fail']} | {e['failing_cells_by_down']['4']} of {e['cells_by_down']['4']} | {j['max_abs_diff']:.3f} | {'**PASS**' if e['pass'] else 'fail'} |")
w("")
w(f"Kept: **{rep['kept'] or 'none'}** (passing: {', '.join(rep['passing']) or 'none'}; among passing models the lowest pooled log loss, a simpler one within 0.001 preferred).")
for m in ("M1", "M2"):
    if "cr4a_pooled_diff" in MS[m]:
        w(f"{m} reproduces CR-4a: pooled log loss difference {MS[m]['cr4a_pooled_diff']:+.1e}.")
w("")
w("### Log loss by season (model − baseline; negative = better)")
w("")
w("| Season | Baseline | " + " | ".join(MS) + " |")
w("|---|---|" + "---|" * len(MS))
for s in next(iter(MS.values()))["by_season"]:
    b = next(iter(MS.values()))["by_season"][s]["baseline"]
    w(f"| {s} | {b:.4f} | " + " | ".join(f"{e['by_season'][s]['model'] - b:+.4f}" for e in MS.values()) + " |")
w("")
w("By era (model log loss): " + "; ".join(
    f"{m}: " + ", ".join(f"{['', '2014–17', '2018–22', '2023+'][int(k)]} {v['model']:.4f}" for k, v in e["by_era"].items())
    for m, e in MS.items()) + ".")
w("")
w("### Failing joint cells by down")
w("")
w("| Model | 1st | 2nd | 3rd | 4th |")
w("|---|---|---|---|---|")
for m, e in MS.items():
    w(f"| {m} | " + " | ".join(f"{e['failing_cells_by_down'][str(d)]} of {e['cells_by_down'][str(d)]}" for d in (1, 2, 3, 4)) + " |")
w("")
for m, e in MS.items():
    bad = sorted((c for c in e["closure_joint"]["cells"] if abs(c["diff"]) > 0.25), key=lambda c: -abs(c["diff"]))
    w(f"### {NAMES[m]}: worst cells")
    w("")
    if not bad:
        top = sorted(e["closure_joint"]["cells"], key=lambda c: -abs(c["diff"]))[:5]
        w("No cell outside ±0.25. Largest: " + "; ".join(f"{cell(c['key'])} {c['diff']:+.2f} (n {c['n']:,})" for c in top) + ".")
        w("")
        continue
    w("| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |")
    w("|---|---|---|---|---|")
    for c in bad[:12]:
        mark = " **(4th)**" if c["key"] // 60 == 3 else ""
        w(f"| {cell(c['key'])}{mark} | {c['n']:,} | {c['pred']:+.2f} | {c['obs']:+.2f} | {c['diff']:+.2f} |")
    if len(bad) > 12:
        w(f"| … {len(bad) - 12} more | | | | |")
    w("")
    fourth = [c for c in bad if c["key"] // 60 == 3]
    if fourth:
        w("4th down outside ±0.25: " + "; ".join(f"{cell(c['key'])} {c['diff']:+.2f}" for c in fourth) + ".")
        w("")
    ow = e["closure_one_way"]
    w("One-way max |diff|: " + ", ".join(f"{k} {v['max_abs_diff']:.3f}" for k, v in ow.items()) + ".")
    w("")
nf = json.loads((OUT.parent / "ep2_noise_floor.json").read_text())
w("### Noise floor of the closure clause (post hoc, descriptive)")
w("")
w(f"If a model's EP were exactly right in every cell, sampling noise alone would still move each cell's observed mean by about "
  f"SD/√n ({nf['se_range'][0]:.3f}–{nf['se_range'][1]:.3f} across the {nf['n_cells']} cells; {nf['cells_with_se_over_0.125']:.0f} cells have SE > 0.125). "
  f"Expected cells outside ±0.25 for such a model: **{nf['expected_fails_perfect_model']:.1f}** (simulated median {nf['sim_fail_quantiles']['50']}, "
  f"95th percentile {nf['sim_fail_quantiles']['95']}, 99th {nf['sim_fail_quantiles']['99']}). This treats plays as independent; plays of one drive "
  "share a next score, so the true noise is larger. The binned baseline passes (worst 0.011, CR-4a) because its held-out cell means come from "
  "11 of the same 12 seasons, so pooled over folds they nearly reproduce each cell's own mean.")
w("")
w("| Model | Cells |z| > 2 (noise ≈ 9) | Cells |z| > 3 (noise ≈ 0.5) | Σ z² over 197 cells (noise ≈ 197) | Failing cells' z |")
w("|---|---|---|---|---|")
for m in ("M3", "M4"):
    x = nf[m]
    w(f"| {m} | {x['cells_abs_z_over_2']} | {x['cells_abs_z_over_3']} | {x['chi2_sum_z2']:.0f} | " + ", ".join(f"{c['z']:+.1f}" for c in x["failing"]) + " |")
w("")
w("z = (predicted − observed) / (SD/√n) per cell.")
w("")
w("## 2. M4 tuning (nested LOSO)")
w("")
m4 = MS["M4"]["m4"]
w(f"Grid: depth {{3, 4, 5, 6, 8}}, rounds 1–250, learning rate 0.1, min_samples_leaf 100 (scikit-learn HistGradientBoosting; "
  f"no monotone constraint: not supported for multiclass). Widened: {m4['widened']}. Folds with an edge pick: {m4['edge_folds']} of 12 "
  "(the prereg widens once at ≥ 6).")
w("")
w("| Held out | Depth | Rounds | Inner log loss | Best rounds by depth |")
w("|---|---|---|---|---|")
for k in sorted((k for k in m4["picks"] if k != "final"), key=int) + ["final"]:
    p = m4["picks"][k]
    w(f"| {k} | {p['depth']} | {p['rounds']} | {p['inner_log_loss']:.5f} | "
      + ", ".join(f"d{d}: {v['rounds']} ({v['log_loss']:.4f})" for d, v in p["by_depth"].items()) + " |")
w("")
w("## 3. 2026 (final fit on 2014–2025)")
w("")
w(f"Baseline log loss {rep['baseline_2026_log_loss']:.4f}.")
w("")
w("| Model | Log loss | Closure cells ≥ 500 | Outside ±0.25 | Worst |diff| |")
w("|---|---|---|---|---|")
for m, e in MS.items():
    s = e["season_2026"]
    w(f"| {m} | {s['log_loss']:.4f} | {s['closure']['n_cells']} | {s['closure']['n_fail']} | {s['closure']['max_abs_diff']:.3f} |")
w("")
w("## 4. Per-play EP and EPA")
w("")
pw = rep["plays_written"]
if isinstance(pw, dict):
    w(f"Written from {pw['model']} to `{pw['dir']}` (not the repo): {sum(f['rows'] for f in pw['files'].values()):,} rows, "
      f"{pw['total_bytes'] / 1e6:.1f} MB; free disk before {pw['free_before_gib']} GiB.")
    pp = rep["ppa"]
    w("")
    w(f"CFBD PPA agreement (not accuracy): pooled Pearson {pp['pooled']['pearson']:.3f}, Spearman {pp['pooled']['spearman']:.3f} "
      f"on {pp['pooled']['n']:,} plays; by season Pearson " +
      ", ".join(f"{s} {c['pearson']:.3f}" for s, c in pp["by_season"].items() if "pearson" in c) + ".")
else:
    w(f"**{pw}.**")
w("")
w("## 5. Caveats")
w("")
L = [x.replace("|diff|", "abs diff").replace("|z|", "abs z") if x.startswith("|") else x for x in L]
OUT.write_text("\n".join(L) + "\n")
print(OUT, len(L))
