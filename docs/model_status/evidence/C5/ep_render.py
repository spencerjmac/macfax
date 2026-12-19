"""Render docs/model_status/evidence/C5/ep_results.md from the cfb_ep_build report.

    python docs/model_status/evidence/C5/ep_render.py ~/macfax-runs/cfb-ep/report.json docs/model_status/evidence/C5/ep_results.md
"""
import json
import sys
from pathlib import Path

rep = json.loads(Path(sys.argv[1]).expanduser().read_text())
OUT = Path(sys.argv[2])
CLASSES = ("td", "fg", "safety", "none", "opp_td", "opp_fg", "opp_safety")
DIST = ("1", "2-3", "4-6", "7-10", "11-15", "16+")
YTG = ("1-10", "11-20", "21-30", "31-40", "41-50", "51-60", "61-70", "71-80", "81-90", "91-99")


def cell_name(k):
    return f"{k // 60 + 1} & {DIST[(k % 60) // 10]}, ytg {YTG[k % 10]}"


ru = rep["rules"]
L = []
w = L.append
kept = rep["kept"]
ev = rep["evaluation"]
m1 = ev["M1"]
w("# C5 CR-4a: MacFax expected points model, results (filed under C4 at first; moved to C5 in CR-4a-2)")
w("")
w("Branch `audit/cfb-ep`. Pre-registration: `docs/model_status/prereg/C4_ep.md`, committed before any fit. "
  "Local DB read-only, no CFBD calls, no deploy, no rating change. Built by `python manage.py cfb_ep_build --enable` "
  "(`backend/cfb/ep.py`, off by default; tests `backend/cfb/tests/test_ep.py`). Report JSON: `evidence/C5/ep_report.json`; "
  "final coefficients: `evidence/C5/ep_model.json`.")
w("")
w("## Answer")
w("")
ANSWER_AT = len(L)
w("")

# ── 1. rules
w("## 1. Play rules and what they remove")
w("")
w(f"{ru['games']:,} play-based games 2014–2026 (`play_based_games`: flagged games out, try-only games in), {ru['rows']:,} stored rows. "
  "Rules as pre-registered (prereg §1), each with a known-answer test.")
w("")
w("| Rows | Count | Share |")
w("|---|---|---|")
for k, v in sorted(ru["reasons"].items(), key=lambda x: -x[1]):
    w(f"| {k} | {v:,} | {v / ru['rows']:.2%} |")
w("")
w(f"Score events on any row: {ru['score_kinds']['td']:,} TD, {ru['score_kinds']['fg']:,} FG, {ru['score_kinds']['safety']:,} safety; "
  f"{ru['score_rows_without_team']} scoring rows have no scoring team.")
w("")
w("| Season | EP rows | TD | FG | Safety | None | Opp TD | Opp FG | Opp safety | Kneels out | Spikes out | Frozen-drive EP rows | Penalty EP rows | of which \"no play\" | \"scrambl\" in text (all rows) | in rush/pass rows |")
w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for s, b in ru["by_season"].items():
    c = b["classes"]
    n = sum(c)
    w(f"| {s} | {b['ep_rows']:,} | " + " | ".join(f"{x / n:.1%}" for x in c) +
      f" | {b['kneels']} | {b['spikes']} | {b['frozen_ep_rows']:,} ({b['frozen_ep_rows'] / b['ep_rows']:.1%}) | "
      f"{b['penalty_ep_rows']:,} ({b['penalty_ep_rows'] / b['ep_rows']:.1%}) | {b['no_play_penalty_rows']:,} | "
      f"{b['scramble_text_rows']} | {b['scramble_text_rush_or_pass_rows']} of {b['rush_plus_pass_rows']:,} |")
w("")
w("**Penalties** are kept as states at their pre-snap down, distance and yard line (the row's own fields), whatever the outcome; "
  "a play carrying a penalty in its text keeps its source type. Penalties on kickoffs are out. "
  "**Scrambles** are not identifiable: the source types them as rushes without the word, and `scrambl` appears in "
  "0 rush or pass rows in every season (it appears only in penalty and fumble-recovery texts). EP is pre-snap, so this does not touch the model; "
  "it limits later per-play attribution (QB rushing vs. scrambles).")
w("")
w(f"Frozen-clock drives (4+ plays on one clock; all periods): {ru['frozen_drives']:,}; {ru['frozen_fallback_drives']} regulation drives could not be "
  "interpolated (drive clocks missing, crossing the half, or running backwards) and keep the raw clock under option A.")
w("")

# ── 2. model
opt = rep["option"]
w("## 2. Model and the stalled-clock choice")
w("")
w("M1: multinomial logit, seven next-score classes, on down (dummies), log distance, yards to goal, seconds left in the half (t), "
  "goal-to-go, era dummies (2018–22, 2023+) and era × t; unpenalised maximum likelihood (lbfgs on a centred, whitened design: "
  "same optimum, better conditioned; every fit converged).")
w("")
w("| Stalled clocks | Pooled LOSO log loss 2014–2025 (all EP rows) | Frozen-drive rows only |")
w("|---|---|---|")
for o in ("A", "B"):
    w(f"| {'A interpolate within drive' if o == 'A' else 'B drop the clock terms'} | {opt['pooled_loso_log_loss'][o]:.5f} | {opt['frozen_rows_log_loss'][o]:.5f} |")
w("")
w(f"Kept: **option {opt['kept']}** (lower pooled held-out log loss; tie < 1e-5 → B). Difference A − B: "
  f"{opt['pooled_loso_log_loss']['A'] - opt['pooled_loso_log_loss']['B']:+.5f}.")
w("")


def eval_section(name, e):
    w(f"### {name}: log loss by season (held out)")
    w("")
    w("| Season | EP rows | Model | Binned baseline | Model − baseline | Beats |")
    w("|---|---|---|---|---|---|")
    for s, b in e["by_season"].items():
        w(f"| {s} | {b['rows']:,} | {b['model']:.4f} | {b['baseline']:.4f} | {b['model'] - b['baseline']:+.4f} | {'yes' if b['beats'] else 'NO'} |")
    p = e["pooled"]
    w(f"| pooled | | {p['model']:.4f} | {p['baseline']:.4f} | {p['model'] - p['baseline']:+.4f} | {e['seasons_beating_baseline']}/12 |")
    w("")
    w("By era: " + "; ".join(f"{['', '2014–17', '2018–22', '2023+'][int(k)]} {v['model']:.4f} vs {v['baseline']:.4f}" for k, v in e["by_era"].items())
      + f". Frozen-drive rows ({e['frozen_rows']['rows']:,}): {e['frozen_rows']['model']:.4f} vs {e['frozen_rows']['baseline']:.4f}.")
    w("")
    j = e["closure_joint"]
    w(f"### {name}: closure (pooled held-out 2014–2025; predicted EP − observed next-score points)")
    w("")
    w(f"Joint cells (down × distance bucket × yard-line bucket) with ≥ 500 rows: {j['n_cells']}; max |diff| {j['max_abs_diff']:.3f}; "
      f"cells over ±0.25: **{j['n_fail']}** → {'pass' if j['pass'] else 'FAIL'}.")
    w("")
    bad = sorted((c for c in j["cells"] if abs(c["diff"]) > 0.25), key=lambda c: -abs(c["diff"]))
    if bad:
        w("| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |")
        w("|---|---|---|---|---|")
        for c in bad[:25]:
            w(f"| {cell_name(c['key'])} | {c['n']:,} | {c['pred']:+.2f} | {c['obs']:+.2f} | {c['diff']:+.2f} |")
        if len(bad) > 25:
            w(f"| … {len(bad) - 25} more | | | | |")
        w("")
    for key, label, names in (("ytg_bucket", "Yards to goal", YTG), ("down", "Down", None),
                              ("dist_bucket", "Distance", DIST), ("t_decile_of_half", "Seconds left in half (tenths of 1,800 s)", None)):
        c = e["closure_one_way"][key]
        cells = ", ".join(f"{(names[x['key']] if names else x['key'])} {x['diff']:+.2f}" for x in c["cells"])
        w(f"- {label} (one-way, reported only): max |diff| {c['max_abs_diff']:.3f}; {cells}.")
    w("")
    w("Calibration by class (ten equal-count bins of the predicted probability; worst |predicted − observed|): " +
      "; ".join(f"{k} {max(abs(b['pred'] - b['obs']) for b in v):.3f}" for k, v in e["calibration"].items()) + ".")
    w("")
    cl = e["clauses"]
    w(f"Clauses: log loss every season {'pass' if cl['log_loss'] else 'FAIL'}; closure {'pass' if cl['closure'] else 'FAIL'} → **{'PASS' if e['pass'] else 'FAIL'}**.")
    w("")


w("## 3. Pass rule (prereg §4)")
w("")
eval_section("M1 (primary)", m1)
if "M2" in ev:
    r = rep["m2_rule"]
    w(f"M1 failed {', '.join(r['m1_failed'])}, so the pre-declared fallback M2 was evaluated (splines of yards to goal and t, "
      "down × yards to goal, t × yards to goal), same stalled-clock option.")
    w("")
    eval_section("M2 (pre-declared fallback)", ev["M2"])
    w(f"M2 rule: M2 replaces M1 only if it passes every clause. M2 {'passes' if r['m2_pass'] else 'does not pass'} → kept **{r['kept']}**.")
    w("")
s26 = rep["season_2026"]
w(f"**2026** (reported apart; final fit on 2014–2025): {s26['rows']:,} EP rows, log loss {s26['log_loss']:.4f} vs baseline {s26['baseline_log_loss']:.4f}; "
  f"closure cells ≥ 500: {s26['closure']['n_cells']}, max |diff| {s26['closure']['max_abs_diff']:.3f}, over ±0.25: {s26['closure']['n_fail']}.")
w("")

# ── 4. per play
w("## 4. Per-play EP and EPA, and the CFBD PPA cross-check")
w("")
pw = rep["plays_written"]
if isinstance(pw, dict):
    w(f"Written to `{pw['dir']}` (not the repo): one gzipped CSV per season, {sum(f['rows'] for f in pw['files'].values()):,} rows, "
      f"{pw['total_bytes'] / 1e6:.1f} MB; free disk before the write {pw['free_before_gib']} GiB.")
else:
    w(f"**Per-play files not written:** {pw}")
w("")
w(f"Kept model ({kept['spec']}, option {kept['option']}) refitted on 2014–2025 and applied to 2014–2026; LOSO EP also kept for 2014–2025. "
  f"Mean EPA over EP rows {rep['epa_summary']['mean_epa_ep_rows']:+.3f}.")
w("")
pp = rep["ppa"]
w(f"Agreement with CFBD PPA (correlation only; agreement is not accuracy): EP rows with a PPA {pp['ep_rows_with_ppa']:,} of {pp['ep_rows']:,}. "
  f"Pooled Pearson {pp['pooled']['pearson']:.3f}, Spearman {pp['pooled']['spearman']:.3f} (mean EPA {pp['pooled']['mean_epa']:+.3f}, mean PPA {pp['pooled']['mean_ppa']:+.3f}).")
w("")
w("| Season | Rows | Pearson | Spearman | Mean EPA | Mean PPA |")
w("|---|---|---|---|---|---|")
for s, c in pp["by_season"].items():
    if "pearson" in c:
        w(f"| {s} | {c['n']:,} | {c['pearson']:.3f} | {c['spearman']:.3f} | {c['mean_epa']:+.3f} | {c['mean_ppa']:+.3f} |")
w("")
w("## 5. Caveats")
w("")
CAVEATS_AT = len(L)
OUT.write_text("\n".join(L) + "\n")
print(OUT, len(L), "lines; fill the Answer and Caveats by hand")
