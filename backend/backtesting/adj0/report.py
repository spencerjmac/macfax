"""ADJ-0 report: markdown from the JSON summaries of adj0_checks, adj0_pbp, adj0_buckets and the Amendment A rerun."""

from __future__ import annotations

import json
from pathlib import Path


def f(v, nd=3, signed=False):
    if v is None:
        return "—"
    if isinstance(v, float) and v != v:
        return "—"
    return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"


def table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def checks_md(ck: dict, fresh: dict) -> list[str]:
    L = ["## 2. Checks, every season (local database, read-only)", ""]
    # (a)
    L += ["### 2(a). AdjEM = AdjO − AdjD, and the mean", "",
          "D-I teams of each season, stored `TeamSeasonRatings`, full-season rows. `max |diff|` is the largest "
          "|adj_em − (adj_o − adj_d)| over teams; the three columns are stored to 4 places, so 0.0001 is rounding. "
          "`mean − avg_ortg` is the mean AdjO (or AdjD) less that season's stored national average. `poss-wtd` weights "
          "teams by `total_possessions`.", ""]
    rows = []
    for x in ck["identities"]:
        if x["pre"]:
            continue
        pre = next((p for p in ck["identities"] if p["pre"] and p["season"] == x["season"]), None)
        rows.append([x["season"], x["teams"], f(x["max_abs_em_minus_o_minus_d"], 4), f(x["mean_adj_em"], 3, True),
                     f(pre["mean_adj_em"], 3, True) if pre else "—", f(x["sd_adj_em"], 2),
                     f(x["poss_weighted_mean_adj_em"], 2, True), f(x["mean_adj_o_minus_avg_ortg"], 3, True),
                     f(x["mean_adj_d_minus_avg_ortg"], 3, True)])
    L += table(["Season", "Teams", "max abs diff", "Mean AdjEM", "Mean AdjEM (pre-tourn.)", "SD AdjEM", "Poss-wtd mean AdjEM",
                "mean AdjO − avg", "mean AdjD − avg"], rows)
    full = [x for x in ck["identities"] if not x["pre"]]
    allx = ck["identities"]
    L += ["", f"Identity: the largest difference in any season, either row kind, is {max(x['max_abs_em_minus_o_minus_d'] for x in allx):.4f} "
          f"(rounding). Mean AdjEM: |mean| is at most {max(abs(x['mean_adj_em']) for x in allx):.3f} in any season or row kind "
          f"(full-season rows {max(abs(x['mean_adj_em']) for x in full):.3f}); the mean is not constrained by the solve, it is just small. "
          "The possession-weighted mean is +0.3 to +1.1 in every season, because teams with more possessions are better teams (they play more games); "
          "it is not a centring error.", ""]
    # (b)
    L += ["### 2(b). 0.10c status (2020-21 = season 2021, 2021-22 = season 2022) and canceled games", ""]
    sel = [z for z in ck["zero_zero"] if z["season"] in (2012, 2013, 2019, 2020, 2021, 2022, 2023)]
    rows = []
    for z in sel:
        st = z["statuses"]
        rows.append([z["season"], st.get("final", 0), st.get("canceled", 0), st.get("postponed", 0), z["final_0_0"],
                     z["rows_all"], z["rows_played"], f(z["avg_games_all"], 2), f(z["k_all"], 1), z["freeze_all"]])
    L += table(["Season", "final", "canceled", "postponed", "final 0-0", "solve rows (all)", "solve rows (played)", "avg games", "k", "freeze"], rows)
    fr = {x["season"]: x for x in fresh["fresh_vs_stored"]}
    h, s = fresh["hca"], fresh["sigma"]
    L += ["", "Stored values after 0.10c, against the 0.10c rehearsal and apply (prod 2026-12-09; the rehearsal matched local):", ""]
    L += table(["Season", "stored HCA (local)", "0.10c HCA", "stored σ (local)", "0.10c σ", "fresh solve vs stored, largest AdjEM difference"],
               [[2021, f(h["2021"], 3), "2.88", f(s["2021"], 3), "10.79", f(fr[2021]["max_adj_em"], 4)],
                [2022, f(h["2022"], 3), "3.15", f(s["2022"], 3), "10.34", f(fr[2022]["max_adj_em"], 4)]])
    L += ["", "- **Local database:** no game is stored `final` 0-0 in 2005-11 or 2014-27, so the solve's rows equal the played rows in those seasons (k and freeze unchanged). 2021 has 669 canceled and 272 postponed games with their own status, 2022 173 and 216: the 0.10b relabel is in this database. "
          "A fresh `compute_adjusted_ratings --out` for 2021 and 2022 reproduces the stored ratings to 0.0000, and the stored HCA and σ are the post-0.10c values (2.883 / 3.146, 10.787 / 10.343). **0.10c is applied locally.**",
          "- **Production:** applied 2026-12-09 04:45-05:02 UTC per the apply record (HCA 2.8834 / 3.1462); this session did not read production, so that is the record's statement, not a check.",
          "- **Still open:** 2012 has 68 and 2013 has 52 games stored `final` 0-0 that were played (0.10d). The solve skips them as zero-possession rows but counts them in the games average (k stays 150 and freeze 15 either way), and a solve over played games only gives the same ratings (max difference 0.0000).", ""]
    # (c)
    L += ["### 2(c). Fresh production solve against the stored ratings", "",
          "`compute_adjusted_ratings --season Y --out FILE` (writes nothing) against stored full-season `TeamSeasonRatings`. "
          "A difference above 0.01 means the stored rating predates a change to the inputs.", ""]
    rows = [[x["season"], x["common"], x["teams_over_0.01"], f(x["max_adj_o"], 4), f(x["max_adj_d"], 4), f(x["max_adj_em"], 4), f(x["max_adj_tempo"], 4)]
            for x in fresh["fresh_vs_stored"]]
    L += table(["Season", "Teams", "Teams > 0.01", "max AdjO", "max AdjD", "max AdjEM", "max Tempo"], rows)
    L += ["", "Seasons recomputed since the 2026-12-04 game-date repair (2021, 2022, 2026) match exactly. 2008-11, 2014-20 and 2023-25 differ by at most 0.033 in AdjEM, "
          "the size of the 2026-12-04 game-date repair (Eastern dates; recency weights shift by a day): the N1 closure solved those seasons with the pre-repair UTC dates and reproduced the stored ratings to 0.001-0.005 in 2014-19 and 2023-25 (`closure_utc_dates_2026-12-13.txt`). 2005-07 differ by up to 0.27 and 2012-13 by up to 0.37 (older ingests, and the 120 real games stored 0-0). "
          "2027 is the season in progress and its stored rows are from the last nightly, before more games.", ""]
    # (d)
    L += ["### 2(d). Neutral-site flags", "",
          "Twenty-one known neutral games, resolved by date (±1 day) and team in the local database. The list is from memory of the results, not an independent source; "
          "the stored score is printed so the game's identity can be checked. `rows` is the two `home_away` values; `rule` is `game_site()` for both rows.", ""]
    rows = [[x["date"], x["teams"], x["known"], x.get("db_score", "—"), "yes" if x.get("score_matches") else "no" if x["found"] else "—",
             x.get("neutral_site", "—"), x.get("rows", "—"), "/".join(x.get("site_by_rule", [])) or "—"] for x in ck["neutral_spot"]]
    L += table(["Date", "Teams", "Known as", "Stored score", "Score = recalled", "neutral_site", "rows", "rule"], rows)
    n_ok = sum(1 for x in ck["neutral_spot"] if x["found"] and x.get("neutral_site") and x.get("site_by_rule") == ["neutral"])
    n_id = sum(1 for x in ck["neutral_spot"] if x["found"] and x.get("score_matches"))
    L += ["", f"{n_ok} of {len(ck['neutral_spot'])} are flagged neutral with both rows `N` and treated as neutral by the solver; {n_id} of them match the recalled score "
          "(the other, Iowa v Purdue 2022 Big Ten final, is stored 75-66, which is the real score; the recalled one was wrong).", ""]
    L += ["Flag against rows over D-I v D-I played final games, every season:", ""]
    rows = [[x["season"], x["rows"], x["flag"], f(100 * x["neutral_share"], 1) + "%", x["flag_only"], x["rows_only"], x["rows_only_with_elevation"]]
            for x in ck["neutral_flags"]]
    L += table(["Season", "Team-game rows", "flag set", "share", "flag, rows H/A", "rows N, no flag", "of those, with elevation"], rows)
    sh = {x["season"]: x["neutral_share"] for x in ck["neutral_flags"]}
    L += ["", "The flag and the rows agree in every season (0 in both off-diagonal columns), so the solver's elevation test (flag only) and `game_site` (flag or row) never disagree. "
          f"Share of rows flagged neutral: {100 * sh[2005]:.1f}% in 2005-07 (128 rows a season, so only tournament games), {100 * sh[2008]:.1f}% in 2008, "
          f"then {100 * min(sh[y] for y in range(2009, 2026)):.1f}-{100 * max(sh[y] for y in range(2009, 2026)):.1f}% in 2009-2025 "
          f"and {100 * sh[2026]:.1f}% in 2026. 2005-07 look under-flagged (regular-season neutral-site games read as home games); 2008's share is above every later season. Neither is explained by this check.", ""]
    return L


def pbp_md(pb: dict | None) -> list[str]:
    L = ["### 2(e). Formula possessions against play-by-play, 2015-2026", ""]
    if not pb:
        return L + ["Not run.", ""]
    a = pb["all"]
    L += ["The local database holds no play-by-play table (`GamePlay`, migration 0086, is not applied there), so a seeded sample of D-I v D-I games per season "
          "was fetched from ESPN's summary endpoint (2015-25 by the stored event id; 2026 matched on the scoreboard as `sync_ncaa_pbp` does) and reduced to its box events. "
          "PBP possessions are runs of consecutive events by one team, a new run at each period start (the 3.1 audit's method). It misses a possession with no recorded event, "
          "so it is an independent count, not ground truth. The comparison is per team-game: box formula `FGA − ORB + TOV + 0.44·FTA` against the count of runs.", ""]
    rows = []
    for k, v in pb.items():
        rows.append([k, v["games"], v["team_games"], f(v["box_mean"], 1), f(v["runs_mean"], 1), f(v["diff_mean"], 2, True), f(v["diff_median"], 2, True), f(v["diff_sd"], 2),
                     f(v["ratio"], 3), f(v["feed_complete_share"], 2), f(v["complete_diff_mean"], 2, True), f(v["complete_ratio"], 3)])
    L += table(["Season", "Games", "Team-games", "Box poss", "PBP poss", "PBP − box (mean)", "(median)", "SD", "PBP / box", "Feed has box FGA", "PBP − box (those)", "PBP / box (those)"], rows)
    L += ["", f"Pooled: the play-by-play count is {f(a['diff_mean'], 2, True)} possessions per team-game against the formula ({f(100 * (a['ratio'] - 1), 1, True)}%), median {f(a['diff_median'], 2, True)}, SD {f(a['diff_sd'], 2)} (two 2018 games whose feed holds almost no plays account for most of the spread), {f(100 * a['within_3'], 0)}% of team-games within ±3; "
          f"on the {f(100 * a['feed_complete_share'], 0)}% of team-games where the feed has the box's field-goal attempts the gap is {f(a['complete_diff_mean'], 2, True)} ({f(100 * (a['complete_ratio'] - 1), 1, True)}%).", ""]
    return L


def accuracy_md(b: dict) -> list[str]:
    L = ["## 3. Ours against Barttorvik and last season's rating, 2014-2026", "",
         "Games are the 1b-3 walk-forward's (D-I v D-I, played to a final), predicted from ratings dated before the game. Each forecaster's neutral-site margin comes from its own "
         "ratings; HCA and σ are fitted per forecaster on the fold's training seasons (the 12 counted seasons less the held-out one), as in S1 (1), so all three stand on one footing. "
         "MacFax is the 1b-3 tuned run (3a5f082). Games are those all three cover: Torvik's 2014 file starts late (2,073 of 5,508 games), and a team with no last-season rating "
         "has no last-season forecast. Pooled over 13 seasons (2014-2026, 2021 included, 66,838 games); the 12 counted seasons are in the JSON and differ in the third decimal. "
         "Δ is MacFax minus the other, per game, ± the larger of the paired game SE and the season-block SE; negative favours MacFax.", ""]

    def row(x, bin_label):
        m, t, l = x["model"], x["torvik"], x["last"]
        dt, dl = x["d_abs_model_torvik"], x["d_abs_model_last"]
        bt, bl = x["d_brier_model_torvik"], x["d_brier_model_last"]

        def pm(d):
            se = max(d["se_game"], d["se_block"] if d["se_block"] == d["se_block"] else 0)
            return f"{d['delta']:+.3f} ± {se:.3f}" if d["delta"] == d["delta"] else "—"

        def pb(d):
            se = max(d["se_game"], d["se_block"] if d["se_block"] == d["se_block"] else 0)
            return f"{d['delta']:+.4f} ± {se:.4f}"
        return [bin_label, x["n"], f(m["mae"]), f(t["mae"]), f(l["mae"]), pm(dt), pm(dl), f(m["brier"], 4), f(t["brier"], 4), f(l["brier"], 4), pb(bt), pb(bl)]
    head = ["", "Games", "MAE ours", "MAE Torvik", "MAE last", "Δ MAE vs Torvik", "Δ MAE vs last", "Brier ours", "Brier Torvik", "Brier last", "Δ Brier vs Torvik", "Δ Brier vs last"]
    a = b["all13"]
    L += ["### Pooled", ""] + table(head, [row(a["pooled"], "2014-26")])
    L += ["", "### By games played", "",
          "Games played = the smaller of the two teams' counts of final, played games dated before the game, against any opponent. A count against D-I opponents only (the games the solve uses) is in the JSON (`by_gp_d1`) and moves no cell by more than 0.3 in MAE.", ""]
    L += table(["Games played"] + head[1:], [row(x, x["bin"]) for x in a["by_gp"] if x["n"]])
    L += ["", "### By month", ""] + table(["Month"] + head[1:], [row(x, x["bin"]) for x in a["by_month"] if x["n"]])
    L += ["", "How the two cuts overlap (games per cell):", ""]
    cross = b["gp_by_month_counts"]
    months = ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"]
    L += table(["Games played"] + months, [[g] + [cross[g][m] for m in months] for g in cross])
    L += ["", "### By predicted-margin bucket", "",
          "Each forecaster is bucketed by its own predicted margin |m| (fitted HCA included), so the games differ between columns. Bias is favourite-side: "
          "sign(m)·(predicted − actual); positive = the forecast overstates the favourite's margin. `fav win` is the mean forecast probability that the favourite wins / the observed rate.", ""]
    head2 = ["abs(m)", "n ours", "MAE ours", "bias ours", "fav win ours", "n Torvik", "MAE Torvik", "bias Torvik", "fav win Torvik", "n last", "MAE last", "bias last", "fav win last"]
    rows = []
    for x in a["by_margin"]:
        r = [x["bin"]]
        for fc in ("model", "torvik", "last"):
            v = x[fc]
            r += [v["n"], f(v["mae"], 2), f(v["bias_fav"], 2, True), f"{f(v['fav_win_forecast'], 3)} / {f(v['fav_win_observed'], 3)}"]
        rows.append(r)
    L += table(head2, rows)
    L += [""]
    return L


def _crit_row(n, name, c1, c2):
    def d(c):
        if c is None:
            return "—"
        if n == "1":
            return (f"Δ {c['delta_mae_vs_last']:+.3f} (needs < {c['threshold']:+.3f}); {c['season_wins']}/{c['of']} seasons; "
                    f"home loses {c['home_season_losses']}/12")
        if n == "2":
            return f"Δ {c['delta_brier_vs_last']:+.4f}; {c['season_wins']}/{c['of']} seasons"
        if n == "3":
            return (f"MAE Δ {c['delta_mae_vs_proj']:+.3f} (needs < {c['threshold']:+.3f}); Brier Δ {c['delta_brier_vs_proj']:+.4f}; "
                    f"{c['n']} games; wins {c['season_wins_mae']}/6")
        if n == "4":
            return f"{c['bins_judged']} bins judged; worst gap {c['worst_gap_pts']:.2f} pts"
        if n == "5":
            return f"bias {c['bias']:+.2f}; MAE {c['mae']:.2f} vs constant {c['const_mae']:.2f}; {c['season_wins']}/{c['of']}"
        return c.get("note", "")

    def numbers_ok(c):
        if c is None:
            return None
        if n == "1":
            return c["delta_mae_vs_last"] < c["threshold"] and c["season_wins"] >= 9 and c["home_loses_every_season"]
        if n == "2":
            return c["delta_brier_vs_last"] < 0 and c["season_wins"] >= 9
        if n == "3":
            return c["delta_mae_vs_proj"] < c["threshold"] and c["delta_brier_vs_proj"] < 0
        if n == "4":
            return c["worst_gap_pts"] <= 3.0
        if n == "5":
            return abs(c["bias"]) <= 1.0 and c["season_wins"] >= 9 and c["mae"] < c["const_mae"]
        return c["pass"]

    def r(c):
        if c is None:
            return "—"
        ok = numbers_ok(c)
        return ("PASS" if c["pass"] else "FAIL") + ("; numbers alone pass" if (ok and not c["pass"]) else "; numbers fail" if not ok else "")
    return [n, name, d(c1), r(c1), d(c2), r(c2)]


def amendment_md(sm: dict | None, run1: dict, log_hint: str) -> list[str]:
    L = ["## 4. The 1b-3 \"Amendment A\" rerun", ""]
    L += ["**There is no recorded Amendment A and no recorded rerun.** A search of every branch and worktree (`audit/n1-asof`, `audit/n2-live`, `audit/scorecard`, `main`), `docs/model_status/`, "
          "the pre-registration (`prereg/N1_walkforward.md`) and `~/Workspace/macfax-runs/n1-walkforward/` finds one walk-forward run (run1, 2026-12-13, commit 3a5f082), no amendment text and no second run. "
          "The 1b-3 findings note (`notes/1b-3_walkforward_findings.md`) lists the rulings still needed: (a) accept run1 as the N1 result, (b) rule 2020 out of the projection inputs and rerun with an amendment recording why and when, (c) rebuild the 2020 projection first.", "",
          "What follows is a **provisional rerun of option (b) as written there**: the 2020 frozen projection left out (flat prior in 2020, no projection baseline for 2020), everything else the pre-registration unchanged "
          "(`walkforward_ratings --drop-projection 2020`; the flag changes nothing when empty). It is not the pre-registered run and not an approved amendment; if Amendment A says something else, "
          "this does not answer it. Nothing in `prereg/` was touched. Run directory: `~/Workspace/macfax-runs/adj0/amendA`.", ""]
    if not sm:
        return L + [f"The rerun did not finish in this session ({log_hint}).", ""]
    c1, c2 = run1["tuned"]["criteria"], sm["tuned"]["criteria"]
    names = {"1": "MAE beats last season (> 2 SE, ≥ 9/12, home court loses every season)", "2": "Brier beats last season, ≥ 9/12",
             "3": "Projection seasons: MAE and Brier beat the projection", "4": "Calibration ±3 pts, bins ≥ 500 games",
             "5": "Totals: bias ±1.0, MAE below constant ≥ 9/12", "6": "Closure"}
    L += ["### Criteria, tuned run", ""]
    L += table(["#", "Criterion", "run1 (2020 projection in)", "run1", "rerun (2020 projection out)", "rerun"],
               [_crit_row(n, names[n], c1.get(n), c2.get(n)) for n in "123456"])
    ge1 = [(g["constant"], g["end"], g["value"], len(g["folds"])) for g in run1["grid_edge"]["grid_edge"]]
    ge2 = [(g["constant"], g["end"], g["value"], len(g["folds"])) for g in sm["grid_edge"]["grid_edge"]]
    L += ["", f"Grid edge after extension: run1 {ge1 or 'none'}; rerun {ge2 or 'none'} (constant, end, value, folds at that value).", ""]
    fades1 = {y: run1["choices"][str(y)]["fade"] for y in run1["choices"] if y.isdigit()}
    fades2 = {y: sm["choices"][str(y)]["fade"] for y in sm["choices"] if y.isdigit()}
    L += ["Prior-fade games chosen per fold (held-out season: run1 → rerun):", ""]
    L += table(["Fold"] + [str(y) for y in sorted(fades1)], [["run1"] + [fades1[y] for y in sorted(fades1)], ["rerun"] + [fades2.get(y, "—") for y in sorted(fades1)]])
    for k in ("s", "lam", "pg"):
        a1 = sorted({run1["choices"][y][k] for y in fades1}, key=str)
        a2 = sorted({sm["choices"][y][k] for y in fades2}, key=str)
        L += ["", f"{k}: run1 {a1}; rerun {a2}."]
    p1, p2 = run1["tuned"]["tables"]["pooled"], sm["tuned"]["tables"]["pooled"]
    L += ["", "### Pooled, 12 counted seasons", ""]
    rows = []
    for key, name in (("model", "Model"), ("last", "Last season's rating"), ("flat", "Flat-prior ablation"), ("home", "Home court only")):
        rows.append([name, f(p1[key]["mae"]), f(p2[key]["mae"]), f(p1[key]["brier"], 4), f(p2[key]["brier"], 4)])
    L += table(["", "MAE run1", "MAE rerun", "Brier run1", "Brier rerun"], rows)
    d1, d2 = p1["vs_last"], p2["vs_last"]
    L += ["", f"Model minus last season: MAE {d1['mae']['delta']:+.3f} (block SE {d1['mae']['se_block']:.3f}) → {d2['mae']['delta']:+.3f} (block SE {d2['mae']['se_block']:.3f}); "
          f"Brier {d1['brier']['delta']:+.4f} → {d2['brier']['delta']:+.4f}. Model minus flat-prior ablation: MAE {p1['vs_flat']['mae']['delta']:+.3f} → {p2['vs_flat']['mae']['delta']:+.3f}. "
          f"Projection seasons (criterion 3) now {p2['vs_proj']['mae']['n']} games against {p1['vs_proj']['mae']['n']}; model minus projection MAE {p1['vs_proj']['mae']['delta']:+.3f} → {p2['vs_proj']['mae']['delta']:+.3f}.", "",
          "2020 and the 2022-26 seasons, model MAE and Δ vs last season (SE):", ""]
    ps1 = {x["season"]: x for x in run1["tuned"]["tables"]["per_season"]}
    ps2 = {x["season"]: x for x in sm["tuned"]["tables"]["per_season"]}
    rows = []
    for y in (2020, 2022, 2023, 2024, 2025, 2026):
        a, b = ps1[y], ps2[y]
        rows.append([y, f(a["model"]["mae"]), f(b["model"]["mae"]), f"{a['vs_last']['d_mae']:+.3f} ({a['vs_last']['se_mae']:.3f})", f"{b['vs_last']['d_mae']:+.3f} ({b['vs_last']['se_mae']:.3f})"])
    L += table(["Season", "Model MAE run1", "Model MAE rerun", "Δ vs last run1", "Δ vs last rerun"], rows)
    L += [""]
    return L


def findings_md(ck, fresh, pb, b, sm, run1) -> list[str]:
    a = b["all13"]
    gp = {x["bin"]: x for x in a["by_gp"]}
    mo = {x["bin"]: x for x in a["by_month"]}
    mg = {x["bin"]: x for x in a["by_margin"]}
    dt = lambda x: x["d_abs_model_torvik"]["delta"]          # noqa: E731
    dl = lambda x: x["d_abs_model_last"]["delta"]            # noqa: E731
    L = ["## Findings", ""]
    L += [f"1. **Identity and mean (2a).** AdjEM = AdjO − AdjD to 0.0001 in every season. Mean AdjEM over D-I teams is within ±{max(abs(x['mean_adj_em']) for x in ck['identities']):.2f} in every season and row kind; it is small but not forced to zero.",
          f"2. **0.10c (2b).** Applied in the local database: no final 0-0 game 2014-2027, 2021 and 2022 stored values equal a fresh solve (0.0000), HCA {f(fresh['hca']['2021'], 2)} / {f(fresh['hca']['2022'], 2)} and σ {f(fresh['sigma']['2021'], 2)} / {f(fresh['sigma']['2022'], 2)} are the post-0.10c values. 2012-13 still carry 120 played games stored 0-0; they do not move the ratings.",
          f"3. **Stored vs fresh (2c).** 2008-11, 2014-20 and 2023-25 stored finals sit 0.02-0.03 AdjEM from a fresh solve, consistent with the 2026-12-04 game-date repair (the N1 closure reproduced them to 0.001-0.005 with the pre-repair UTC dates); 2005-07 and 2012-13 differ by up to 0.27 and 0.37.",
          f"4. **Neutral sites (2d).** 21 of 21 known neutral games are flagged and treated as neutral. Flag and rows agree in every season. 2005-07 flag {100 * ck['neutral_flags'][0]['neutral_share']:.1f}% of rows (128 rows, 64 games a season) against 10-13% from 2009 on, and 2008 flags 15.0%.",
          f"5. **Possessions (2e).** Play-by-play runs exceed the formula by {f(pb['all']['diff_mean'], 2)} per team-game on average ({f(100 * (pb['all']['ratio'] - 1), 1, True)}%; median {f(pb['all']['diff_median'], 2, True)}) over {pb['all']['team_games']} team-games. On the {f(100 * pb['all']['feed_complete_share'], 0)}% where the feed holds the box's field-goal attempts the gap is {f(100 * (pb['all']['complete_ratio'] - 1), 1, True)}%, between {f(100 * (min(v['complete_ratio'] for k, v in pb.items() if k != 'all') - 1), 1, True)}% and {f(100 * (max(v['complete_ratio'] for k, v in pb.items() if k != 'all') - 1), 1, True)}% by season. The formula runs about 1% below a run count, steadily, so it moves every team alike.",
          f"6. **Against Torvik (3).** Pooled 2014-26 MAE {f(a['pooled']['model']['mae'])} vs {f(a['pooled']['torvik']['mae'])} (Δ {dt(a['pooled']):+.3f}), Brier {f(a['pooled']['model']['brier'], 4)} vs {f(a['pooled']['torvik']['brier'], 4)}. "
          f"The gap is early-season: Δ MAE by games played {', '.join(f'{k} {dt(gp[k]):+.2f}' for k in ('0', '1-3', '4-6', '7-10', '11-15', '16-20', '21+'))}; by month Nov {dt(mo['Nov']):+.2f}, Dec {dt(mo['Dec']):+.2f}, Jan {dt(mo['Jan']):+.2f}, Feb {dt(mo['Feb']):+.2f}, Mar {dt(mo['Mar']):+.2f}.",
          f"7. **Against last season's rating (3).** MacFax is behind it for a team's first game (Δ {dl(gp['0']):+.2f}) and games 1-3 (Δ {dl(gp['1-3']):+.2f}), level at 4-6 ({dl(gp['4-6']):+.2f}) and ahead from 7 games on ({dl(gp['7-10']):+.2f} at 7-10, {dl(gp['21+']):+.2f} at 21+). The tuned run's prior fade is 2 games in 11 of 12 folds (run1), which is effectively a flat prior; no forecast here uses last season's rating.",
          f"8. **By predicted margin (3).** Favourite-side bias is small to 20 points and grows past it: ours {f(mg['0-5']['model']['bias_fav'], 2, True)} / {f(mg['5-10']['model']['bias_fav'], 2, True)} / {f(mg['10-15']['model']['bias_fav'], 2, True)} / {f(mg['15-20']['model']['bias_fav'], 2, True)} / {f(mg['20-25']['model']['bias_fav'], 2, True)} / {f(mg['25+']['model']['bias_fav'], 2, True)} for the six buckets, Torvik {f(mg['0-5']['torvik']['bias_fav'], 2, True)} / {f(mg['5-10']['torvik']['bias_fav'], 2, True)} / {f(mg['10-15']['torvik']['bias_fav'], 2, True)} / {f(mg['15-20']['torvik']['bias_fav'], 2, True)} / {f(mg['20-25']['torvik']['bias_fav'], 2, True)} / {f(mg['25+']['torvik']['bias_fav'], 2, True)}. "
          f"At 25+ our favourite is forecast to win {f(mg['25+']['model']['fav_win_forecast'], 3)} of the time and wins {f(mg['25+']['model']['fav_win_observed'], 3)} ({mg['25+']['model']['n']} games); Torvik forecasts {f(mg['25+']['torvik']['fav_win_forecast'], 3)} and observes {f(mg['25+']['torvik']['fav_win_observed'], 3)}.",
          ]
    if sm:
        c2 = sm["tuned"]["criteria"]
        L += [f"9. **Amendment A (4).** No amendment or rerun is recorded. A provisional rerun of ruling (b) (2020 projection out) fails by grid edge again, on the other side: prior fade picks the outermost extended value (200 games) in all 12 folds. Numbers alone would pass criteria 1-4 and fail 5 (totals bias {c2['5']['bias']:+.2f}); 2020 goes from behind last season (model Δ MAE {[x for x in run1['tuned']['tables']['per_season'] if x['season'] == 2020][0]['vs_last']['d_mae']:+.3f}) to ahead of it ({[x for x in sm['tuned']['tables']['per_season'] if x['season'] == 2020][0]['vs_last']['d_mae']:+.3f}); the pooled Δ vs last season is {sm['tuned']['tables']['pooled']['vs_last']['mae']['delta']:+.3f} (run1 {run1['tuned']['tables']['pooled']['vs_last']['mae']['delta']:+.3f})."]
    L += [""]
    return L


def build(adj_dir: Path, run1_summary: Path, amend_summary: Path | None, log_hint: str = "") -> str:
    ck = json.loads((adj_dir / "checks.json").read_text())
    fresh = json.loads((adj_dir / "fresh.json").read_text())
    pb = json.loads((adj_dir / "pbp_summary.json").read_text()) if (adj_dir / "pbp_summary.json").exists() else None
    b = json.loads((adj_dir / "buckets.json").read_text())
    run1 = json.loads(run1_summary.read_text())
    sm = json.loads(amend_summary.read_text()) if amend_summary and amend_summary.exists() else None
    L = ["# ADJ-0: NCAA ratings solver diagnosis, items 2-4", "",
         "Read-only on the local `macfax` database; no constants changed; nothing deployed. Item 1, the solver as coded, is `adj_as_is.md`. "
         "Run 2026-12-15. Raw outputs: `~/Workspace/macfax-runs/adj0/`.", ""]
    L += findings_md(ck, fresh, pb, b, sm, run1)
    L += checks_md(ck, fresh)
    L += pbp_md(pb)
    L += accuracy_md(b)
    L += amendment_md(sm, run1, log_hint)
    return "\n".join(L) + "\n"
