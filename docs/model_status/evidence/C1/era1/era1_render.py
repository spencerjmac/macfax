"""Render evidence/C1/era1_results.md from era1_report.json (in evidence/C1/era1/).

    python docs/model_status/evidence/C1/era1/era1_render.py
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "era1_report.json").read_text())
ERAS = ["A", "B", "C"]
EN = {"A": "2015-2020 (pre-portal)", "B": "2021-2023 (portal + NIL)", "C": "2024-2026"}
L = []


def w(x=""):
    L.append(x)


def tbl(head, rows):
    w("| " + " | ".join(str(h) for h in head) + " |")
    w("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        w("| " + " | ".join(str(c) for c in r) + " |")
    w()


def co(m, name, scale=1.0, d=2):
    """coefficient ± SE of `name` in an ols result, times scale."""
    if not m or "b" not in m or name not in m["names"]:
        return "–"
    i = m["names"].index(name)
    return f"{m['b'][i] * scale:+.{d}f} ± {m['se'][i] * scale:.{d}f}"


def cv(m, name, scale=1.0):
    return m["b"][m["names"].index(name)] * scale if m and "b" in m else None


def sev(m, name, scale=1.0):
    return m["se"][m["names"].index(name)] * scale if m and "b" in m else None


def sdx(m, name):
    return m["sd_x"][m["names"].index(name) - 1]


def z(m, name):
    return abs(cv(m, name) / sev(m, name))


def n_of(m):
    return m["n"] if m and "n" in m else "–"


Q1, Q2, Q3, Q4, DT = R["Q1"], R["Q2"], R["Q3"], R["Q4"], R["era_diff"]
W, S = "working", "season_only"
q1 = {t: {e: Q1[t]["era"][e] for e in ERAS} for t in (W, S)}

w("# C1 ERA-1: how team strength carries over between seasons, by era")
w()
w("Descriptive; no model or constant changed; branch `audit/cfb-era` (from main `afff6a5`); local DB read-only; CFBD cache only (**0 CFBD requests**). "
  "Harness `evidence/C1/era1/era1_run.py` (runs the CR-2a harness unchanged, then ratings, regressions and Q5), this file from `era1_render.py`; "
  "one row per unit in `era1/era1_units.csv`. Unit = FBS team-season S whose team was also FBS in S−1 (1,562 rows: A 770, B 389, C 403). "
  "Eras by season S: **A** 2015-2020 (pre-portal), **B** 2021-2023 (portal + NIL), **C** 2024-2026. "
  "OLS with team-clustered SEs; ± is one SE. Coefficients are in rating points (points of margin vs an average FBS team); returning / transfer shares are fractions (0 to 1), reported per +0.10 and per era SD.")
w()
w("**Ratings.** *Working* = final rating of the current working model (MC + R, CR-2a MC full-sample constants w [0.7, 0, 0.1, 0.2], κ 1.0, k 4, c 0.9, plus γ 1.5 × recruiting z), "
  "run as a chain with the model's **own** finals fed forward from 2014. *Season-only* (check) = a fit of that season's games with no carry-over prior (κ 0, shrink λ 0.5 toward 0): "
  "it separates real carry-over from what the prior puts into the working finals. The two rate the same teams (season correlation 0.96-0.98, except 2020: "
  f"{R['corr_working_vs_season_only']['2020']:.2f}, a short season). Season-only ratings carry sampling noise (about 13 games per team), which lowers their slopes in every era alike. "
  "**2026 is partial**: 902 games through 2026-12-12, no bowls or playoff; its 'final' rating is as of that date.")
w()
w("**Flags respected.** 2021 stale rosters (CFBD lists movers on old and new team): CR-2b-1 already drops portal-confirmed stale entries; here the 7 teams still carrying ≥ 5% of last-season yards on a player also on another roster are dropped from every roster-feature regression (Q2-Q4), and era B is also shown **without 2021**. "
  "Defensive shares do not exist for S = 2015-2016 (CFBD 2014-2015 box scores have no defensive category): era A's defense / total regressions use 2017-2020 (n 515); offense uses 2015-2020.")
w()

# ── answers ──────────────────────────────────────────────────────────────────────────────────
a, b, c = (q1[W][e] for e in ERAS)
sa, sb, sc = (q1[S][e] for e in ERAS)
d_ = Q1["diff"]
ra = {e: Q2[W][e] for e in ERAS}
ra_s = {e: Q2[S][e] for e in ERAS}
A1720 = Q2[W]["A_1720"]
w("## Answers")
w()
w(f"**1. Does strength persist less now? No.** Rating S on rating S−1: working-model slope **{cv(a, 'rp'):.3f} ± {sev(a, 'rp'):.3f}** (A), **{cv(b, 'rp'):.3f} ± {sev(b, 'rp'):.3f}** (B), **{cv(c, 'rp'):.3f} ± {sev(c, 'rp'):.3f}** (C); "
  f"era differences B−A {d_[W]['B-A']['slope_diff']:+.3f} ± {d_[W]['B-A']['se']:.3f}, C−A {d_[W]['C-A']['slope_diff']:+.3f} ± {d_[W]['C-A']['se']:.3f}: nothing. "
  f"The prior-free check says the same ({cv(sa, 'sp'):.2f}, {cv(sb, 'sp'):.2f}, {cv(sc, 'sp'):.2f}; C−A {d_[S]['C-A']['slope_diff']:+.3f} ± {d_[S]['C-A']['se']:.3f}). "
  f"Year-to-year volatility is also unchanged (SD of the rating change {R['vol']['A']['sd_d']:.1f} / {R['vol']['B']['sd_d']:.1f} / {R['vol']['C']['sd_d']:.1f}). "
  "A team's strength carries over about as much now as in 2015-2019; the dips are in the COVID years only (season-only slope 0.56 in 2020, 0.65 in 2021).")
w()
w(f"**2. Retention matters, but about half as much per unit of returning share as before the portal.** At a given S−1 rating, +0.10 of returning production (offense and defense, total) goes with "
  f"**{co(A1720['ret_all'], 'ret_all', 0.1)}** rating points in 2017-2020, **{co(ra['B']['ret_all'], 'ret_all', 0.1)}** in 2021-2023 and **{co(ra['C']['ret_all'], 'ret_all', 0.1)}** in 2024-2026 "
  f"(drop A→B {DT[W]['ret_all']['B-A']['diff'] * 0.1:+.2f} ± {DT[W]['ret_all']['B-A']['se'] * 0.1:.2f}, A→C {DT[W]['ret_all']['C-A']['diff'] * 0.1:+.2f} ± {DT[W]['ret_all']['C-A']['se'] * 0.1:.2f}; B vs C no difference). "
  f"Mean returning share is {R['means']['A']['ret_all']:.2f} (A), {R['means']['B']['ret_all']:.2f} (B), {R['means']['C']['ret_all']:.2f} (C); a one-SD swing in returning share is worth about 2.8 points in 2017-2020 and 1.4 in 2021-2026. Era B's drop in the coefficient is not just 2021: without it, B is still about half of A's (Q2 table). "
  f"Offense carried the effect before ({co(ra['A']['ret_off'], 'ret_off', 0.1)} per +0.10, 2015-2020); in 2024-2026 it is **defense** ({co(ra['C']['ret_def'], 'ret_def', 0.1)}) while offense is {co(ra['C']['ret_off'], 'ret_off', 0.1)}. "
  f"**Returning starting QB:** alone it is worth {co(ra['A']['qb'], 'ret_qb')} / {co(ra['B']['qb'], 'ret_qb')} / {co(ra['C']['qb'], 'ret_qb')} points (A / B / C), but with total returning share in the model it adds nothing "
  f"({co(ra['A']['qb_ret_all'], 'ret_qb')} / {co(ra['B']['qb_ret_all'], 'ret_qb')} / {co(ra['C']['qb_ret_all'], 'ret_qb')}): the QB effect is largely part of the returning-share effect. "
  f"**Incoming transfer QB with starting experience** (B, C; n = {R['Q2']['qb_cells']['B']['ret0_tqb1']['n'] + R['Q2']['qb_cells']['B']['ret1_tqb1']['n']} and {R['Q2']['qb_cells']['C']['ret0_tqb1']['n'] + R['Q2']['qb_cells']['C']['ret1_tqb1']['n']} teams): "
  f"{co(ra['B']['tqb'], 'tqb')} (B) and {co(ra['C']['tqb'], 'tqb')} (C) beyond the returning-QB flag: positive, 1.6 SE and 1.5 SE, so suggestive only. The clearest case is a team that **lost** its starter: with an experienced transfer QB it ends "
  f"{R['Q2']['qb_cells']['B']['ret0_tqb1']['mean_resid'] - R['Q2']['qb_cells']['B']['ret0_tqb0']['mean_resid']:+.1f} ± {np.hypot(R['Q2']['qb_cells']['B']['ret0_tqb1']['se_resid'], R['Q2']['qb_cells']['B']['ret0_tqb0']['se_resid']):.1f} (B) and "
  f"{R['Q2']['qb_cells']['C']['ret0_tqb1']['mean_resid'] - R['Q2']['qb_cells']['C']['ret0_tqb0']['mean_resid']:+.1f} ± {np.hypot(R['Q2']['qb_cells']['C']['ret0_tqb1']['se_resid'], R['Q2']['qb_cells']['C']['ret0_tqb0']['se_resid']):.1f} (C) points better than one without, roughly level with a team that kept its starter.")
w()
b3, c3 = Q3[W]["B"], Q3[W]["C"]
w(f"**3. Transfers in help and transfers out hurt, about equally in both portal eras; the flows are twice as big since 2024.** Holding S−1 rating, +0.10 of incoming transfer production (their production at the old team, as a share of the new team's own S−1 total) goes with "
  f"**{co(b3['both'], 'tin_all', 0.1)}** points in 2021-2023 and **{co(c3['both'], 'tin_all', 0.1)}** in 2024-2026; +0.10 of own production lost to transfer / departure goes with "
  f"**{co(b3['both'], 'tout_all', 0.1)}** and **{co(c3['both'], 'tout_all', 0.1)}** (both terms in one model). The era-C minus era-B differences are inside 1 SE (tin {DT[W]['BC_tin_tout']['tin_all']['diff'] * 0.1:+.2f} ± {DT[W]['BC_tin_tout']['tin_all']['se'] * 0.1:.2f}, "
  f"tout {DT[W]['BC_tin_tout']['tout_all']['diff'] * 0.1:+.2f} ± {DT[W]['BC_tin_tout']['tout_all']['se'] * 0.1:.2f}). Both flows are much bigger now (mean transfers-in share {R['Q3']['means']['B']['tin_all']:.2f} → {R['Q3']['means']['C']['tin_all']:.2f}; out {R['Q3']['means']['B']['tout_all']:.2f} → {R['Q3']['means']['C']['tout_all']:.2f}), "
  "so the portal now accounts for much of the year-to-year change. Caution: the transfers-out share and the returning share overlap (what leaves is not returning); with returning share in the model the tout coefficient flips sign "
  f"({co(b3['both_ret'], 'tout_all', 0.1)} in B, {co(c3['both_ret'], 'tout_all', 0.1)} in C) while tin stays positive ({co(b3['both_ret'], 'tin_all', 0.1)}, {co(c3['both_ret'], 'tin_all', 0.1)}). Read 'tin matters; tout is mostly what returning share already says'. "
  "By side: in 2021-2023 the effect is defensive (tin def, tout def); in 2024-2026 incoming offensive and defensive transfers both help, and outgoing defense hurts most (table below).")
w()
w(f"**4. Recruiting classes predict rating gains by about the same amount in every era.** One SD of the 4-class recruiting average (z) goes with **{co(Q4[W]['A']['zrec'], 'zrec')}** (A), **{co(Q4[W]['B']['zrec'], 'zrec')}** (B), **{co(Q4[W]['C']['zrec'], 'zrec')}** (C) points of rating change at a given S−1 rating; "
  f"era differences ≤ 1 SE (B−A {DT[W]['zrec']['B-A']['diff']:+.2f} ± {DT[W]['zrec']['B-A']['se']:.2f}, C−A {DT[W]['zrec']['C-A']['diff']:+.2f} ± {DT[W]['zrec']['C-A']['se']:.2f}). With returning share in the model it is still {co(Q4[W]['A']['zrec_ret'], 'zrec')} / {co(Q4[W]['B']['zrec_ret'], 'zrec')} / {co(Q4[W]['C']['zrec_ret'], 'zrec')}. "
  f"On the prior-free ratings the portal-era effect is a little larger (A {co(Q4[S]['A']['zrec'], 'zrec')}, B {co(Q4[S]['B']['zrec'], 'zrec')}, C {co(Q4[S]['C']['zrec'], 'zrec')}; C−A {DT[S]['zrec']['C-A']['diff']:+.2f} ± {DT[S]['zrec']['C-A']['se']:.2f}, 2.3 SE). "
  "The working-model figure includes a small mechanical part (the R term puts about 0.35 points per SD into the finals); the check shows the effect is not an artefact of it. "
  "Nothing here shows recruiting mattering less in 2024-2026, so the CR-2b-3 fade (2024-2025) is not a change in the underlying relation; by season the effect is 4.3 (2024), 3.0 (2025), 4.7 (2026).")
w()
q5 = R["Q5"]["mae"]
w(f"**5. (Exploratory) Fitting the prior on 2021+ seasons only does not beat fitting on all earlier seasons.** Walk-forward 2023-2026, FBS-v-FBS MAE {q5['2023-2026']['since21']:.3f} (2021+ fit) vs {q5['2023-2026']['all']:.3f} (all earlier): "
  f"{q5['2023-2026']['since21_vs_all']['d_mae']:+.3f} ± {q5['2023-2026']['since21_vs_all']['se']:.3f}; 2023-2025 only {q5['2023-2025']['since21_vs_all']['d_mae']:+.3f} ± {q5['2023-2025']['since21_vs_all']['se']:.3f}. "
  f"In weeks 0-2 (n 385) the 2021+ fit is {q5['2023-2026']['since21_vs_all_wk02']['d_mae']:+.2f} ± {q5['2023-2026']['since21_vs_all_wk02']['se']:.2f} (1.8 SE), mostly from 2026 ({q5['2026 (partial)']['since21_vs_all_wk02']['d_mae']:+.2f} ± {q5['2026 (partial)']['since21_vs_all_wk02']['se']:.2f}, 100 games). "
  "Both fits pick similar constants (κ 0.6-0.7, lags 1 and 3/4, γ 4-6). The 2021+ fit rests on 2-5 seasons.")
w()
w("**What this says together.** The carry-over of strength has not changed; what changed is **how** it carries over: fewer players return (0.61 → 0.43), returning share predicts the change about half as strongly per unit, and the portal flows that replace the lost production now explain part of the change. "
  "Recruiting keeps its effect. None of this is a causal claim: all coefficients are associations, and several (returning share, transfers out) are correlated with each other and with the S−1 rating.")
w()

# ── Q1 ───────────────────────────────────────────────────────────────────────────────────────
w("## Q1 Carry-over: rating S on rating S−1")
w()
rows = []
for e in ERAS:
    for tag, nm in ((W, "working"), (S, "season-only")):
        m = q1[tag][e]
        xv = "rp" if tag == W else "sp"
        rows.append([EN[e], nm, m["n"], f"{cv(m, xv):.3f} ± {sev(m, xv):.3f}", f"{m['b'][0]:+.2f} ± {m['se'][0]:.2f}", f"{m['r2']:.3f}", f"{m['sd_x'][0]:.2f}", f"{m['resid_sd']:.2f}"])
tbl(["era", "ratings", "n", "slope ± SE", "intercept", "R²", "SD of rating S−1", "residual SD"], rows)
rows = []
for tag, nm in ((W, "working"), (S, "season-only")):
    xv = "rp" if tag == W else "sp"
    rows.append([nm, f"{cv(Q1[tag]['A_ex2020'], xv):.3f} ± {sev(Q1[tag]['A_ex2020'], xv):.3f}", f"{cv(Q1[tag]['B_ex2021'], xv):.3f} ± {sev(Q1[tag]['B_ex2021'], xv):.3f}"] +
                [f"{d_[tag][p]['slope_diff']:+.3f} ± {d_[tag][p]['se']:.3f}" for p in ("B-A", "C-A", "C-B")])
tbl(["ratings", "A without 2020", "B without 2021", "B − A", "C − A", "C − B"], rows)
w("By season S (slope ± SE): working " + "; ".join(f"{s} {cv(m, 'rp'):.2f} ± {sev(m, 'rp'):.2f}" for s, m in Q1[W]["season"].items()) + ". Season-only " +
  "; ".join(f"{s} {cv(m, 'sp'):.2f}" for s, m in Q1[S]["season"].items()) + ".")
w()
w(f"Volatility of the rating change S − (S−1): working SD {R['vol']['A']['sd_d']:.2f} / {R['vol']['B']['sd_d']:.2f} / {R['vol']['C']['sd_d']:.2f}, mean |change| {R['vol']['A']['mean_abs_d']:.2f} / {R['vol']['B']['mean_abs_d']:.2f} / {R['vol']['C']['mean_abs_d']:.2f}; "
  f"season-only SD {R['vol']['A']['sd_ds']:.2f} / {R['vol']['B']['sd_ds']:.2f} / {R['vol']['C']['sd_ds']:.2f} (A / B / C). "
  "Working slopes (about 0.88) exceed the season-only ones (about 0.72) partly because the working finals contain the prior (weight k/(k+games) ≈ 0.2-0.25) and partly because season-only ratings are noisier; the era comparison is what matters, and it is flat in both.")
w()

# ── Q2 ───────────────────────────────────────────────────────────────────────────────────────
w("## Q2 Retention: change in rating vs returning share, controlling for rating S−1")
w()
w("Regression of (rating S − rating S−1) on rating S−1 and the feature. Coefficient shown per **+0.10** of share, and per era SD of the feature. A: ret_off 2015-2020, ret_def / ret_all 2017-2020 (no defensive box before 2016 seasons).")
w()
for tag, nm in ((W, "Working-model ratings (headline)"), (S, "Season-only ratings (check)")):
    w(f"**{nm}**")
    w()
    rows = []
    for feat in ("ret_off", "ret_def", "ret_all"):
        for e in ERAS:
            m = (Q2[tag]["A_1720"] if e == "A" and feat != "ret_off" else Q2[tag][e])[feat] if e == "A" and feat != "ret_off" else Q2[tag][e][feat]
            rows.append([feat, EN[e], m["n"], co(m, feat, 0.1), f"{cv(m, feat) * sdx(m, feat):+.2f}", f"{sdx(m, feat):.3f}", f"{z(m, feat):.1f}"])
    tbl(["feature", "era", "n", "Δ rating per +0.10 ± SE", "per era SD (pts)", "era SD", "|z|"], rows)
w("**Era differences in the returning-share coefficient** (per +0.10; era e1 minus e2; same controls; team-clustered). Working ratings:")
w()
rows = []
for feat in ("ret_all", "ret_off", "ret_def"):
    rows.append([feat] + [f"{DT[W][feat][p]['diff'] * 0.1:+.2f} ± {DT[W][feat][p]['se'] * 0.1:.2f}" for p in ("B-A", "C-A", "C-B")] + [f"{DT[S][feat][p]['diff'] * 0.1:+.2f} ± {DT[S][feat][p]['se'] * 0.1:.2f}" for p in ("B-A", "C-A", "C-B")])
tbl(["feature", "B−A", "C−A", "C−B", "B−A (season-only)", "C−A (season-only)", "C−B (season-only)"], rows)
x = DT[W]["ret_all_ex2020_ex2021"]
w(f"Without the two COVID-affected years (A = 2017-2019, B = 2022-2023): total returning share per +0.10 is {x['B-A']['b_e2'] * 0.1:+.2f} (A), {x['B-A']['b_e1'] * 0.1:+.2f} (B), {x['C-A']['b_e1'] * 0.1:+.2f} (C); B−A {x['B-A']['diff'] * 0.1:+.2f} ± {x['B-A']['se'] * 0.1:.2f}, C−A {x['C-A']['diff'] * 0.1:+.2f} ± {x['C-A']['se'] * 0.1:.2f}. "
  f"Era B without 2021 alone: {co(ra['B']['ret_all_ex2021'], 'ret_all', 0.1)} per +0.10 (with 2021: {co(ra['B']['ret_all'], 'ret_all', 0.1)}). 2021 is the weakest year for this relation (extra eligibility year, stale rosters).")
w()
w("**Returning starting QB** (1 = last year's pass-attempts leader is on the S roster; transfer QB = an S roster member who led another team's S−1 passers with ≥ 50 attempts, 2021+). Coefficients in rating points.")
w()
rows = []
for e in ERAS:
    rows.append([EN[e], co(ra[e]["qb"], "ret_qb"), co(ra[e]["qb_ret_all"], "ret_qb"), co(ra[e]["qb_ret_all"], "ret_all", 0.1) if e != "A" else co(ra[e]["qb_ret_all"], "ret_all", 0.1),
                 co(ra[e]["tqb"], "ret_qb") if ra[e]["tqb"] else "–", co(ra[e]["tqb"], "tqb") if ra[e]["tqb"] else "–", n_of(ra[e]["tqb"]) if ra[e]["tqb"] else n_of(ra[e]["qb"])])
tbl(["era", "ret QB (alone)", "ret QB (+ ret_all)", "ret_all per +0.10 in that model", "ret QB (with transfer QB)", "transfer QB", "n"], rows)
w("Cells (2021+; residual = mean of (Δ rating − fit on rating S−1) in the cell; SE of the cell mean):")
w()
rows = []
for e in ("B", "C"):
    for key, lab in (("ret1_tqb0", "starter returns, no transfer QB"), ("ret1_tqb1", "starter returns + transfer QB"), ("ret0_tqb0", "starter gone, no transfer QB"), ("ret0_tqb1", "starter gone + transfer QB")):
        cell = R["Q2"]["qb_cells"][e].get(key)
        if cell:
            rows.append([EN[e], lab, cell["n"], f"{cell['mean_d']:+.2f}", f"{cell['mean_resid']:+.2f} ± {cell['se_resid']:.2f}", f"{cell['mean_rp']:+.1f}", "small (n < 30)" if cell["n"] < 30 else ""])
tbl(["era", "cell", "n", "mean Δ rating", "mean residual ± SE", "mean rating S−1", "flag"], rows)
w("Teams with a transfer QB who is a returning-starter team too (n 23 and 14) are few and have unusually low S−1 ratings in B (−2.4), so that cell is not interpreted. "
  "The transfer-QB flag counts anyone who led his old team's passers with ≥ 50 attempts, including FCS teams only seen in games against FBS opponents.")
w()

# ── Q3 ───────────────────────────────────────────────────────────────────────────────────────
w("## Q3 Portal (2021+): transfers in and out")
w()
w("tin = the incoming players' S−1 production at their old teams (mean of the six categories, as a share of the new team's own S−1 total); tout = share of the team's own S−1 production that left (id- or portal-confirmed). Coefficients per +0.10 of share, rating points.")
w()
rows = []
for tag, nm in ((W, "working"), (S, "season-only")):
    for e in ("B", "C"):
        d = Q3[tag][e]
        rows.append([nm, EN[e], d["both"]["n"], co(d["tin_all"], "tin_all", 0.1), co(d["tout_all"], "tout_all", 0.1), co(d["both"], "tin_all", 0.1), co(d["both"], "tout_all", 0.1),
                     co(d["both_ret"], "tin_all", 0.1), co(d["both_ret"], "tout_all", 0.1), co(d["both_ret"], "ret_all", 0.1)])
    d = Q3[tag]["BC"]["both"]
    rows.append([nm, "2021-2026", d["n"], "", "", co(d, "tin_all", 0.1), co(d, "tout_all", 0.1), "", "", ""])
tbl(["ratings", "era", "n", "tin alone", "tout alone", "tin (both)", "tout (both)", "tin (+ret)", "tout (+ret)", "ret_all (+tin, tout)"], rows)
w("Offense / defense split (both flows in one model, working ratings): " + "; ".join(
    f"{EN[e]}: tin off {co(Q3[W][e]['both_off_def'], 'tin_off', 0.1)}, tin def {co(Q3[W][e]['both_off_def'], 'tin_def', 0.1)}, tout off {co(Q3[W][e]['both_off_def'], 'tout_off', 0.1)}, tout def {co(Q3[W][e]['both_off_def'], 'tout_def', 0.1)}" for e in ("B", "C")) + ".")
w()
w(f"Era B without 2021 (both flows, working): tin {co(Q3[W]['B']['both_ex2021'], 'tin_all', 0.1)}, tout {co(Q3[W]['B']['both_ex2021'], 'tout_all', 0.1)}. "
  f"Mean flows: tin {R['Q3']['means']['B']['tin_all']:.2f} / {R['Q3']['means']['C']['tin_all']:.2f}, tout {R['Q3']['means']['B']['tout_all']:.2f} / {R['Q3']['means']['C']['tout_all']:.2f} (B / C); mean players in per team {R['Q3']['means']['B']['tin_n']:.1f} → {R['Q3']['means']['C']['tin_n']:.1f}, out {R['Q3']['means']['B']['tout_n']:.1f} → {R['Q3']['means']['C']['tout_n']:.1f} (B → C). "
  "Transfers in rest on id-detected movers only (portal rows carry no ids); transfers out add portal-listed departures matched by name (8-12% of FBS portal rows unmatched, CR-2b-1).")
w()

# ── Q4 ───────────────────────────────────────────────────────────────────────────────────────
w("## Q4 Recruiting: change in rating vs the 4-class recruiting z")
w()
rows = []
for tag, nm in ((W, "working"), (S, "season-only")):
    for e in ERAS:
        d = Q4[tag][e]
        rows.append([nm, EN[e], d["zrec"]["n"], co(d["zrec"], "zrec"), f"{d['zrec']['r2']:.3f}", co(d["zrec_ret"], "zrec"), co(d["zrec_ret"], "ret_all", 0.1), n_of(d["zrec_ret"])])
tbl(["ratings", "era", "n", "per SD of z ± SE", "R²", "per SD (+ ret_all)", "ret_all per +0.10 (same model)", "n (+ret)"], rows)
w(f"Era differences per SD: working B−A {DT[W]['zrec']['B-A']['diff']:+.2f} ± {DT[W]['zrec']['B-A']['se']:.2f}, C−A {DT[W]['zrec']['C-A']['diff']:+.2f} ± {DT[W]['zrec']['C-A']['se']:.2f}, C−B {DT[W]['zrec']['C-B']['diff']:+.2f} ± {DT[W]['zrec']['C-B']['se']:.2f}; "
  f"season-only {DT[S]['zrec']['B-A']['diff']:+.2f} ± {DT[S]['zrec']['B-A']['se']:.2f}, {DT[S]['zrec']['C-A']['diff']:+.2f} ± {DT[S]['zrec']['C-A']['se']:.2f}, {DT[S]['zrec']['C-B']['diff']:+.2f} ± {DT[S]['zrec']['C-B']['se']:.2f}. "
  f"Without 2020 (A = 2015-2019): {co(DT[W]['A_ex2020']['zrec'], 'zrec')}; B without 2021: {co(DT[W]['B_ex2021']['zrec'], 'zrec')}.")
w()
w("By season S (per SD ± SE), working: " + "; ".join(f"{s} {co(m, 'zrec')}" for s, m in Q4[W]["season"].items()) + ".")
w()

# ── Q5 ───────────────────────────────────────────────────────────────────────────────────────
w("## Q5 (exploratory, no bar) Walk-forward 2023-2026: prior constants fit on 2021+ vs all seasons")
w()
w("For each test season the MC + R prior constants (lag weights step 0.2, κ, new-coach c, fade k, recruiting γ) are the argmin of pooled FBS-v-FBS MAE over the fit seasons: **all** = every counted season before it (2014-2019, 2021-); **2021+** = only counted seasons from 2021 before it (2 seasons for 2023, 3, 4, 5 for 2026). "
  "A joint grid (not the CR-2a / CR-2b-3 grids): κ {0.5…1.15}, c {0.5, 0.7, 0.9, 1.0}, k {2…8}, γ {0…6}; the grid's evaluation matches the solver (max difference "
  f"{R['Q5']['grid_vs_solver']:.1e}). MC and R (CR-2b-3, one γ) are the fixed-constant references from the earlier reports.")
w()
rows = []
for g in ("2023", "2024", "2025", "2026 (partial)", "2023-2025", "2023-2026"):
    v = q5[g]
    rows.append([g, v["n"], f"{v['MC']:.3f}", f"{v['R_cr2b3']:.3f}", f"{v['all']:.3f}", f"{v['since21']:.3f}", f"{v['since21_vs_all']['d_mae']:+.3f} ± {v['since21_vs_all']['se']:.3f}",
                 f"{v['bias_all']:+.2f}", f"{v['bias_since21']:+.2f}"])
tbl(["test", "n", "MC", "R (CR-2b-3)", "fit on all", "fit on 2021+", "2021+ − all", "bias all", "bias 2021+"], rows)
rows = []
for g in ("2023", "2024", "2025", "2026 (partial)", "2023-2025", "2023-2026"):
    v = q5[g]
    rows.append([g, v["wk02_n"], f"{v['wk02_MC']:.3f}", f"{v['wk02_R_cr2b3']:.3f}", f"{v['wk02_all']:.3f}", f"{v['wk02_since21']:.3f}", f"{v['since21_vs_all_wk02']['d_mae']:+.3f} ± {v['since21_vs_all_wk02']['se']:.3f}",
                 f"{v['bias_wk02_all']:+.2f}", f"{v['bias_wk02_since21']:+.2f}"])
w("Weeks 0-2 only:")
w()
tbl(["test", "n", "MC", "R (CR-2b-3)", "fit on all", "fit on 2021+", "2021+ − all", "bias all", "bias 2021+"], rows)
rows = []
for nm in ("all", "since21"):
    for y, pk in R["Q5"]["picks"][nm].items():
        rows.append([nm, y, len(pk["train"]), pk["w"], pk["kappa"], pk["c"], pk["k"], pk["gamma"], f"{pk['obj']:.3f}"])
w("Chosen constants:")
w()
tbl(["fit set", "test season", "fit seasons", "w (lag 1-4)", "κ", "c", "k", "γ", "training MAE"], rows)
w("Flags: the 2021+ fit for 2023 rests on 2 seasons (3, 4, 5 later); γ = 6, the grid's top, is picked once (the 2025 test fit); 2026 is partial (no bowls); weeks 0-2 cells are about 100 games per season. The pooled 2021+ − all difference is within noise. The weeks 0-2 gap (-0.18 over 2023-2026, 1.8 SE) is mostly 2026 (-0.47 ± 0.21); 2023 and 2024 lean the same way (-0.15, -0.17, under 1 SE each) and 2025 does not (+0.07). Both fits beat the fixed MC and CR-2b-3 R constants by about 0.1, but they pick γ 4-6 against R's 1.5, so that gain is a refit of γ, not an era effect.")
w()
w("## Caveats")
w()
w("- Associations, not causes. Returning share, transfers out, transfers in and the S−1 rating are correlated with each other; coefficients move when they are entered together (Q3).")
w("- Rating error: S−1 and S ratings carry sampling error (about 13 games), which attenuates slopes and adds noise to every change regression, the same in every era. The working ratings add a prior; the season-only check removes it.")
w("- 2020 and 2021 are COVID-affected (short schedules, extra eligibility, stale rosters); 2026 is partial. Era comparisons are shown with and without them where the answer could depend on it (A without 2020, B without 2021).")
w("- Era A has no defensive features before 2017 and rosters that are partial in 2015-2016 (CR-2b-1).")
w("- Nothing in `L1_V0`, `cfb_rate_l1` or the site changed.")

(HERE.parent / "era1_results.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
