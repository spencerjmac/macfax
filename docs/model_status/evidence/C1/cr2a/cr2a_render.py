"""Render evidence/C1/cr2a_results.md from cr2a_report.json and cr2a_data.json (both in evidence/C1/cr2a/).

    python docs/model_status/evidence/C1/cr2a/cr2a_render.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "cr2a_report.json").read_text())
D = json.loads((HERE / "cr2a_data.json").read_text())
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
ALLY = [str(y) for y in range(2014, 2027)]
VAR = ["M1", "M", "MF", "MC", "MFC"]
CAND = ["M", "MF", "MC", "MFC"]
NAME = {"base": "baseline", "oracle": "oracle (leaky)", "M1": "M1 (lag 1, re-tune)", "M": "M mix", "MF": "MF +floor",
        "MC": "MC +coach", "MFC": "MFC +floor+coach", "line": "closing line"}
L = []


def w(s=""):
    L.append(s)


def f(x, d=3, sign=False):
    if x is None:
        return "–"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def pd(p, d=3):
    return "–" if not p else f"{p['d_mae']:+.{d}f} ± {p['se']:.{d}f}"


def tbl(head, rows):
    w("| " + " | ".join(head) + " |")
    w("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        w("| " + " | ".join(str(c) for c in r) + " |")
    w()


rule, sel, pf = R["rule"], R["selection"], R["paired_fb"]
cand = R["candidate"]
pc = sel[cand]["picks"]["full"] if cand else None
gc = R["gap_closed"]

w("# C1 CR-2a: preseason team prior for L1 (score-based part)")
w()
w("Pre-registration: `docs/model_status/prereg/C1_CR2a_prior.md` (commit `054fd1a`, before any result). Harness: `evidence/C1/cr2a/cr2a_run.py` "
  "(read-only DB, CFBD cache only: **0 CFBD requests**), `cr2a_data.py` (step 3), this file from `cr2a_render.py`. "
  "Baseline = v0 constants + HFA (a) + FCS (b-held), chain started in 2005 (DATA-1 games). Sample for the rule: FBS-v-FBS, as-of every game, "
  "11 counted seasons (2014-2019, 2021-2025); 2020, FBS-v-FCS and 2026 apart. ± = paired game SE.")
w()
w("## Verdict")
w()
if cand:
    w(f"- **Passing: {', '.join(R['passing'])}. Candidate: {cand}** (lowest pooled MAE; MC − M = −0.010 ± 0.004 on 2014-2025, beyond the 1-SE tie band, so the tie rule does not send it to M).")
w(f"- {cand} full-sample constants: weights (lag 1..4) **{pc['w']}**, κ **{pc['kappa']}**, fade k **{pc['k']}**, no floor, new-coach shrink c **{pc['c']}**. "
  f"Every fold picks the same weights and c; κ 1.0 in all folds, k 3 or 4.")
p = pf[cand]
w(f"- Pooled FBS-v-FBS MAE {f(R['pooled_fb']['base']['mae'])} → {f(R['pooled_fb'][cand]['mae'])} (**{pd(p['pooled'])}**, block {f(p['block']['mean'], 3, True)} ± {f(p['block']['se'])}, "
  f"better in {p['block']['better']}/{p['block']['seasons']} seasons); Brier {f(p['pooled']['d_brier'], 4, True)} ± {f(p['pooled']['se_brier'], 4)}.")
w(f"- Weeks 0-2: {pd(p['phase']['wk0-2'])}; week-1 bias {R['bias_by_week_fb']['base']['1']:+.2f} → {R['bias_by_week_fb'][cand]['1']:+.2f}. "
  f"Phases worse by > 1 SE: **{', '.join(rule[cand]['phases_worse_1se']) or 'none'}** (wk10+ {pd(p['phase']['wk10+'])}, bowl {pd(p['phase']['bowl'])}): "
  "the weeks 0-2 clause fails on them, the pooled clause carries the pass.")
w(f"- Oracle gap closed: **{100 * gc[cand]['pooled']:.0f}% pooled**, {100 * gc[cand]['wk0-2']:.0f}% in weeks 0-2, {100 * gc[cand]['y2026']:.0f}% on 2026. "
  f"The oracle (that season's own final as prior; leaky) is {pd(pf['oracle']['pooled'])} vs baseline.")
c26 = rule[cand]["c2026"]
w(f"- 2026 confirmation (775 FBS-v-FBS games through 12-12, constants from all 11 seasons): {pd(c26)} → **confirmed** (rule: ≤ +1 SE).")
nf0 = sum(1 for pk in sel["MF"]["picks"].values() if pk["f"] == 0)
fpos = sorted({pk["f"] for pk in sel["MF"]["picks"].values() if pk["f"] > 0})
w(f"- MF and MFC **fail interior**: the floor f = 0 (no floor) is picked in {nf0} of {len(sel['MF']['picks'])} picks (incl. the full sample); "
  f"elsewhere f = {fpos}, and the floor changes nothing material (MF − M pooled {pf['MF']['pooled']['d_mae'] - pf['M']['pooled']['d_mae']:+.4f}).")
pfc = R["paired_fcs"][cand]["pooled"]
w(f"- Not in the rule, flagged: **FBS-v-FCS gets worse** ({pd(pfc)} pooled; 2026 {pd(R['c2026']['fcs']['paired'][cand])}), "
  f"and 2020 is slightly worse ({f(R['y2020_fb']['base']['mae'])} → {f(R['y2020_fb'][cand]['mae'])}). "
  "The C1 overall bar (L4, clause 2: no phase worse than v0 by > 1 SE) would also need wk10+ and bowl checked against v0, not this baseline.")
w()

w("## Rule by variant")
w()
rows = []
for v in CAND:
    r, pp = rule[v], pf[v]
    rows.append([v, pd(pp["pooled"]), f"{pp['block']['mean']:+.3f} ± {pp['block']['se']:.3f} ({pp['block']['better']}/11)", pd(pp["phase"]["wk0-2"]),
                 ", ".join(r["phases_worse_1se"]) or "none", "yes" if r["interior"] else "**no** (" + ", ".join(sorted({e[1] + "=" + str(e[2]) for e in sel[v]["edge"]})) + ")",
                 pd(r["c2026"]), "**PASS**" if r["pass"] else "fail"])
tbl(["variant", "pooled ΔMAE", "block (seasons better)", "wk0-2 ΔMAE", "phases worse >1 SE", "interior", "2026 ΔMAE", "result"], rows)
w("Decomposition (not a candidate): M1 = lag 1 only, κ/k re-tuned: " + pd(pf["M1"]["pooled"]) + f" pooled, wk0-2 {pd(pf['M1']['phase']['wk0-2'])}; "
  f"M − M1 = −0.071 ± 0.022 (the multi-season mix is most of the gain).")
w()

w("## Chosen constants")
w()
rows = []
for v in VAR:
    for y in ALLY + ["full"]:
        pk = sel[v]["picks"][y]
        rows.append([v, y, pk["w"], pk["kappa"], pk["k"], pk["f"], pk["c"], f(pk["obj"], 4)])
w("Per held-out season (2020 and 2026: all 11 counted seasons = the full-sample pick). obj = training pooled MAE. Grids not widened for any variant.")
w()
w("<details><summary>All folds</summary>")
w()
tbl(["variant", "fold", "w (lag 1..4)", "κ", "k", "f", "c", "obj"], rows)
w("</details>")
w()
bl = R["best_by_lags"]
w("Best full-sample objective by number of lags (f 0, c 1, initial grid): " + "; ".join(f"{n} lag(s) {f(b['obj'], 4)} (w {b['w']}, κ {b['kappa']}, k {b['k']})" for n, b in bl.items()) + ". "
  "Lag 2 gets weight 0 once lags 3-4 are in: the baseline's lag-1 final already carries lag 2 through its own prior, so lag 2 adds little beside lag 1.")
w()
sm = R["surface_M"]
w("Objective surface for M at its weights (training = all 11 seasons; rows k, columns κ):")
w()
tbl(["k \\ κ"] + [str(x) for x in sm["kappa"]], [[str(k)] + [f(x, 3) for x in row] for k, row in zip(sm["k"], sm["mae"])])

w("## Pooled FBS-v-FBS, 2014-2025 counted")
w()
K = ["base", "oracle", "M1", "M", "MF", "MC", "MFC", "line"]
tbl(["predictor", "n", "MAE", "bias", "Brier", "wk0-2 MAE", "wk0-2 bias", "wk0-2 Brier"],
    [[NAME[k], R["pooled_fb"][k]["n"], f(R["pooled_fb"][k]["mae"]), f(R["pooled_fb"][k]["bias"], 2, True), f(R["pooled_fb"][k].get("brier"), 4),
      f(R["phase_fb"]["wk0-2"][k]["mae"]), f(R["phase_fb"]["wk0-2"][k]["bias"], 2, True), f(R["phase_fb"]["wk0-2"][k].get("brier"), 4)] for k in K])

w("## By phase (FBS-v-FBS, counted seasons)")
w()
for metric, d in (("MAE", 3), ("bias", 2), ("brier", 4)):
    key = "mae" if metric == "MAE" else metric
    w(f"**{metric}**")
    w()
    tbl(["predictor"] + PH, [[NAME[k]] + [f(R["phase_fb"][p][k].get(key) if R["phase_fb"][p][k] else None, d, metric == "bias") for p in PH] for k in K if not (k == "line" and key == "brier")])
w("**Paired ΔMAE vs baseline**")
w()
tbl(["variant"] + PH, [[NAME[v]] + [pd(pf[v]["phase"][ph]) for ph in PH] for v in ["oracle"] + VAR])
w("Weeks 0-5 bias by week (predicted − actual):")
w()
bw = R["bias_by_week_fb"]
wks = sorted(bw["base"], key=int)
tbl(["predictor"] + [f"wk {x}" for x in wks], [[NAME[k]] + [f(bw[k][x], 2, True) for x in wks] for k in bw])

w("## By season (FBS-v-FBS)")
w()
rows = []
for y in ALLY:
    s = R["season_fb"][y]
    rows.append([y + (" (apart)" if y in ("2020", "2026") else ""), s["base"]["n"], f(s["base"]["mae"]), f(s["oracle"]["mae"]), f(s["M1"]["mae"]), f(s["M"]["mae"]), f(s["MC"]["mae"]),
                 pd(pf["MC"]["season"][y]), f(s["base"]["bias"], 2, True), f(s["MC"]["bias"], 2, True), f(s["base"]["brier"], 4), f(s["MC"]["brier"], 4)])
tbl(["season", "n", "base MAE", "oracle", "M1", "M", "MC", "MC − base", "base bias", "MC bias", "base Brier", "MC Brier"], rows)

w("## Share of the oracle gap closed (FBS-v-FBS)")
w()
tbl(["variant", "pooled", "wk0-2", "wk3-5", "2026"], [[NAME[v]] + [f"{100 * gc[v][k]:.1f}%" for k in ("pooled", "wk0-2", "wk3-5", "y2026")] for v in VAR])

w("## Gap to the closing line (cached lines; positive = worse than the line)")
w()
gl = R["gap_line"]
tbl(["predictor", "FBS-v-FBS 2014-25", "wk0-2", "2026"], [[NAME[k], pd(gl[k]["fb"]), pd(gl[k]["fb_wk02"]), pd(gl[k]["fb_2026"])] for k in gl])

w("## FBS-v-FCS (reported, not in the rule)")
w()
pfcs = R["paired_fcs"]
tbl(["predictor", "MAE", "bias", "Brier", "Δ vs base", "wk0-2 Δ"],
    [[NAME[k], f(R["pooled_fcs"][k]["mae"]), f(R["pooled_fcs"][k]["bias"], 2, True), f(R["pooled_fcs"][k].get("brier"), 4),
      pd(pfcs[k]["pooled"]) if k in pfcs else "", pd(pfcs[k]["phase"]["wk0-2"]) if k in pfcs else ""] for k in K])
w("The FCS treatment is the baseline's (level held from last season relative to the FBS mean); a fuller FBS prior (κ 1.0) moves FBS ratings and the held level does not follow. Not tuned here.")
w()

w("## 2026 confirmation")
w()
c = R["c2026"]
w(f"{R['n2026']['fb']} FBS-v-FBS games of {R['n2026']['all']}, last {R['n2026']['last']} (no bowls/playoff yet). Constants = full-sample picks.")
w()
tbl(["predictor", "FBS-v-FBS MAE", "bias", "Brier", "Δ vs base", "FBS-v-FCS MAE", "Δ vs base"],
    [[NAME[k], f(c["fb"]["pooled"][k]["mae"]), f(c["fb"]["pooled"][k]["bias"], 2, True), f(c["fb"]["pooled"][k].get("brier"), 4),
      pd(c["fb"]["paired"].get(k)) if k in c["fb"]["paired"] else "", f(c["fcs"]["pooled"][k]["mae"]), pd(c["fcs"]["paired"].get(k)) if k in c["fcs"]["paired"] else ""] for k in K])
tbl(["variant"] + PH[:5], [[NAME[v]] + [pd(c["fb"]["phase_paired"][v][ph]) for ph in PH[:5]] for v in ["oracle"] + VAR])

w("## Sensitivity: the variant's own finals fed forward (not in the rule)")
w()
w("The rule's variants read the baseline's finals as lags. Feeding each variant's own finals forward (full-sample constants, so in-sample):")
w()
so = R["sensitivity_own_finals"]
tbl(["variant", "fixed lags MAE", "own finals MAE", "own − fixed 2014-25", "own − fixed 2026"],
    [[v, f(so[v]["fixed_lags_insample"]["mae"]), f(so[v]["own_finals_insample"]["mae"]), pd(so[v]["own_vs_fixed"]), pd(so[v]["own_vs_fixed_2026"])] for v in CAND])
w("A production version would chain its own finals: these numbers say that would add a little, not take the gain away. Constants were not re-picked for it.")
w()

w("## New head coaches")
w()
nc = R["new_coach"]
w("New = last season's primary coach (most games) is not among this season's coaches (DATA-1 `CFBCoachSeason`); unknown = no coach rows in one of the two seasons (s = 1).")
w()
tbl(["season"] + ALLY, [["FBS teams"] + [nc[y]["fbs"] for y in ALLY], ["new HC"] + [nc[y]["new"] for y in ALLY], ["unknown"] + [nc[y]["unknown"] for y in ALLY]])
w("c = 0.9: a new coach's prior keeps 90% of the mixed prior; effect −0.010 ± 0.004 pooled (MC − M).")
w()

w("## Checks")
w()
se = R["start_effect"]
w(f"- Replication: the baseline configuration started in 2013 reproduces CR-3c-2's `pred_bheld` (max {R['replication_2013start_vs_cr3c2']:.1e}).")
w(f"- Batched affine solver vs `l1.run_chain` at the baseline config: max {R['equivalence']:.1e}.")
w(f"- 2005 start vs 2013 start (baseline): FBS-v-FBS {pd(se['fb'], 4)}, FBS-v-FCS {pd(se['fcs'], 4)} (the 2005 start is the baseline here).")
w(f"- 2013 games: DB {R['seed2013']['db']} vs cached seed {R['seed2013']['cache']}, same ids: {R['seed2013']['same_ids']} (the cached seed is used, as before).")
w(f"- CFBD requests: {R['requests']}.")
w()

w("## Step 3: data check for CR-2b")
w()
S = D["seasons"]
tabs = ["fbs_team_seasons", "games", "player_game_stats_games", "player_game_stats", "team_game_stats_games", "rosters", "roster_teams", "transfers",
        "transfers_dest_matched", "talent", "recruits", "team_recruiting", "returning_production", "coaches"]
yrs = [str(y) for y in range(2005, 2027)]
w("Rows per season in the local DB (– = none):")
w()
tbl(["table"] + [y[2:] for y in yrs], [[t] + [S[t].get(y, "–") for y in yrs] for t in tabs])
w("- **Player game stats**: 2014-2026, every game with a box (same game count as team box). 2014-2015 have about 24.6k rows vs 57-63k from 2016 (under half the players per game; cause not checked): check before using 2014-15 player data.")
w("- **Rosters**: 2014-2026; 2014-2015 smaller (9-10k), 2020 144 teams, 2022 28k (unexpected spike vs 21k in 2023).")
w("- **Transfers**: 2021-2026 only (portal era); destination matched to one of our teams for 57-81%.")
w("- **Talent**: 2015-2026; 2017 and 2024-2026 have 134-157 rows (about FBS only) vs about 220-230 in other years. No 2014.")
w("- **Recruiting**: 2010-2026 (DATA-1 added 2010-2013); team rankings 2010-2026. Returning production 2014-2026 (cross-check only).")
w("- **Coaches**: 2005-2026 (Idaho 2007-2012 absent in CFBD).")
w()
dd = D["dump_diff"]
w("**DATA-1 re-upsert vs its pre-write dump** (`pg_restore` to text, compared column by column, timestamps excluded):")
w()
tbl(["table", "before", "after", "added", "removed", "updated_at touched", "value changes"],
    [[t, d["before"], d["after"], d["added"], d["removed"], d["updated_at_touched"], d["value_changed"]] for t, d in dd.items()])
w("Added teams: " + ", ".join(f"{r['school']} (espn {r['espn_id']})" for r in dd["cfb_cfbteam"]["added_rows"]) + " (pre-2014 opponents), with their espn/cfbd external ids. "
  "The re-upsert rewrote `updated_at` on every existing team row and changed no value; venue rows: no value change (the venue table has no `updated_at`).")
w()
w("## Not decided here")
w()
w("Nothing in `L1_V0`, `cfb_rate_l1` or the site changed. A pass is evidence for a later ruling.")

(HERE.parent / "cr2a_results.md").write_text("\n".join(L) + "\n")
print("wrote", HERE.parent / "cr2a_results.md", len(L), "lines")
