"""S3 reports from the per-season caches written by `scorecard_s3 --compute`. See s3.py."""
from __future__ import annotations

import json
import math
import pickle
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from backtesting.scorecard import s3

LABEL = {"null": "Null (home court + newcomer count)", "mpr": "MPR (current model)", "mpr_box": "MPR box prior only",
         "em": "EvanMiya BPR", "ffi": "Player FFI (index z)", "ffi4": "Player FFI, 4 factor margins (fitted weights)"}
STAGE1_TOP10_2026 = {"Cameron Boozer", "Yaxel Lendeborg", "Keaton Wagler", "Ja'Kobi Gillespie", "Joshua Dent",
                     "Hannes Steinbach", "Bennett Stirtz", "AJ Dybantsa", "Jeremy Fears Jr.", "Christian Anderson"}
TORVIK_NOTE = ("Torvik player data (PRPG!, BPM, any WAR): not used. One request to `getadvstats.php?year=2025&csv=1` "
               "on 2026-12-15 returned HTTP 405 with a CloudFront captcha challenge (S0 had already found Torvik's "
               "pages behind a browser check). It was not retried or worked around, and Torvik publishes no player "
               "bulk file next to the team bundles. So there is no Torvik PRPG/BPM lineup comparison and no Torvik "
               "WAR closure; whether Torvik's player table carries a WAR column was not checked.")


def _j(o):
    if isinstance(o, dict):
        return {str(k): _j(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_j(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not math.isfinite(float(o)) else round(float(o), 6)
    if isinstance(o, np.integer):
        return int(o)
    return o


def load(out: Path, y: int) -> dict:
    with open(out / "cache" / f"{y}.pkl", "rb") as fh:
        return pickle.load(fh)


def lineups(out: Path, stdout) -> dict:
    res = {"A": {}, "B": {}, "share": {}}
    for s, t in s3.PAIRS:
        P = load(out, s)
        mpr = s3.player_ratings(P["rows"], "bpr")
        box = s3.player_ratings(P["rows"], "box_bpr")
        em = P["em"]["ratings"]
        ffp = P["ffi"]["players"]
        ffi = {p: d["wz"] for p, d in ffp.items() if "wz" in d}
        ffi4 = {f: {p: ffp[p][k] for p in ffi} for f, k in (("efg", "efg_impact_margin"), ("tov", "tov_impact_margin"),
                                                            ("reb", "reb_impact_margin"), ("ftr", "ftr_impact_margin"))}
        seg = s3.segments(t)
        res["share"][t] = s3.lineup_share(t)
        cov_a = set(mpr) & set(box) & set(em)
        res["A"][t] = s3.lineup_pair(seg, {"null": None, "mpr": {"r": mpr}, "mpr_box": {"r": box}, "em": {"r": em}},
                                     cov_a, "mpr")
        cov_b = set(mpr) & set(ffi)
        res["B"][t] = s3.lineup_pair(seg, {"null": None, "mpr": {"r": mpr}, "ffi": {"r": ffi}, "ffi4": ffi4},
                                     cov_b, "mpr")
        res["A"][t]["em_matched"] = P["em"]["n_matched"]; res["A"][t]["em_rows"] = P["em"]["n_em"]
        stdout.write(f"lineups {s}->{t}: {res['A'][t]['segments']} segments")
    pooled = {}
    for setn, names in (("A", ("em", "mpr_box", "null")), ("B", ("ffi", "ffi4", "null"))):
        for scope, targets in (("all", [t for _, t in s3.PAIRS]), ("real_lineups", list(s3.REAL_SUB_SEASONS))):
            R = {t: res[setn][t] for t in targets}
            pooled[f"{setn}_{scope}"] = {n: s3.pool_pairs(R, n, "mpr") for n in names}
    res["pooled"] = pooled
    return res


def wadd(out: Path, stdout) -> dict:
    rows = {y: load(out, y)["rows"] for y in s3.WADD_SEASONS}
    rp = {y: s3.replacement(rows[y]) for y in s3.WADD_SEASONS}
    pooled = s3.pooled_repl([rp[y] for y in s3.REAL_SUB_SEASONS])
    out_ = {"replacement_by_season": {y: {"o": v[0], "d": v[1], "n": v[2]} for y, v in rp.items()},
            "replacement_pooled_2025_2026": {"o": pooled[0], "d": pooled[1]}, "shipped": s3.SHIPPED_REPL,
            "seasons": {}}
    for y in s3.WADD_SEASONS:
        if y in s3.REAL_SUB_SEASONS:
            other = [t for t in s3.REAL_SUB_SEASONS if t != y]
            held = s3.pooled_repl([rp[t] for t in other]); how = f"from {other[0]} only (leave this season out)"
        else:
            held = pooled; how = "pooled 2025 + 2026 (this season not used)"
        out_["seasons"][y] = {"replacement": {"o": held[0], "d": held[1], "how": how},
                              "held_out": s3.wadd_closure(y, rows[y], held),
                              "shipped_constants": s3.wadd_closure(y, rows[y], s3.SHIPPED_REPL)}
        stdout.write(f"wadd {y}")
    # Fidelity check against prod: 2026 top 10 by marginal wins (shipped constants) vs the reviewed prod list
    from ncaa.models import Player
    keep = {}
    for r in rows[2026]:
        if r["d1"] and r["mpg"] is not None and r["obpr"] is not None and r["dbpr"] is not None:
            c = keep.get(r["player_id"])
            if c is None or r["mpg"] * (r["gp"] or 0) > c["mpg"] * (c["gp"] or 0):
                keep[r["player_id"]] = r
    mw = sorted(keep.values(), key=lambda r: -(r["mpg"] / 40 * (r["obpr"] - s3.SHIPPED_REPL[0] + r["dbpr"]
                                                                - s3.SHIPPED_REPL[1])))[:10]
    names = dict(Player.objects.filter(id__in=[r["player_id"] for r in mw]).values_list("id", "display_name"))
    top = [names[r["player_id"]] for r in mw]
    out_["top10_2026"] = {"local": top, "in_prod_list": sum(1 for n in top if n in STAGE1_TOP10_2026)}
    return out_


def ffi_closure(out: Path, stdout) -> dict:
    o = {}
    for y in s3.FFI_SEASONS:
        o[y] = s3.ffi_team_closure(y, load(out, y)["ffi"])
        stdout.write(f"ffi closure {y}")
    return o


# ── Markdown ─────────────────────────────────────────────────────────────────────────────────────────────────────

def f(v, d=3):
    return "—" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v:.{d}f}"


def sgn(v, d=3):
    return "—" if v is None or not math.isfinite(v) else f"{v:+.{d}f}"


def md_lineups(L: dict, meta: dict) -> str:
    out = [f"# S3 (1) and (3b): next-season lineup prediction, MPR vs EvanMiya and player FFI", "",
           f"Run {meta['started_utc']} at {meta['commit']}, local DB, read-only session. Season S ratings predict "
           "season S+1 lineup segments: 5 v 5 intervals rebuilt from stints by the RAPM dataset builder (D-I v D-I "
           "games; segments of at least one possession). Target: home margin per 100 possessions, weighted by "
           "possessions. Each forecaster is fitted by weighted least squares on even game ids and scored on odd, "
           "then the reverse: margin per 100 = k × (home five's ratings − away five's) + c × (difference in "
           "players without a rating) + h × home court. Players a forecaster set does not cover carry the fitted "
           "c, identical across the forecasters of a set, so all of them are scored on the same players and "
           "segments. Loss: possession-weighted squared error per 100 possessions. SEs cluster by game; pooled "
           "season-block SEs cluster by target season.", "",
           "- **MPR**: the current code (`run_bpr_season`, truthful targets, centred, write-time caps and "
           "box fallbacks) run on the local DB with its writes captured in memory. It reads earlier seasons' "
           "stored values as the local DB holds them, which differ from prod (see notes).",
           "- **MPR box prior** is trained on EvanMiya ratings of earlier seasons (demeaned per season), so MPR and "
           "EvanMiya are not independent; MPR–EvanMiya r ≈ 0.94 on matched players (2025).",
           "- **EvanMiya**: adjusted BPR from the committed leaderboard dump, matched to our players with the box "
           "training matcher's rule. 2023 lacks ranks 1001–2000; those players fall outside set A that year.",
           "- **Player FFI**: factor RAPM as `compute_player_ffi` runs it (target season, λ by CV); `wz` is the "
           "weighted z the 0–100 index is built from; the 4-margin row lets the fit choose the factor weights.",
           f"- {TORVIK_NOTE}", "",
           "Set A covers players with MPR, box prior and EvanMiya; set B players with MPR and a player FFI "
           "(at least 100 stint possessions each way).", ""]
    out += ["## Target lineups", "", "| Target season | Team-games with substitutions in the stints | Segments | Games | "
            "Set A players / share of on-court possessions | Set B players / share |", "|---|---|---|---|---|---|"]
    for t in sorted(L["A"]):
        a, b = L["A"][t], L["B"][t]
        out.append(f"| {t} | {100 * L['share'][t]:.0f}% | {a['segments']} | {a['games']} | {a['covered_players']} / "
                   f"{100 * a['covered_share']:.0f}% | {b['covered_players']} / {100 * b['covered_share']:.0f}% |")
    out += ["", "Through 2024 the stints hold starters only (ESPN served no substitutions), so a 2022–2024 "
            "\"segment\" is the two starting fives over a whole half. 2025 is mixed; 2026 has full lineups.", ""]
    for setn, title, names in (("A", "MPR vs EvanMiya (set A)", ("null", "mpr", "mpr_box", "em")),
                               ("B", "MPR vs player FFI (set B)", ("null", "mpr", "ffi", "ffi4"))):
        out += [f"## {title}", "", "| Target | Forecaster | wRMSE /100 | MSE removed vs null | Δ MSE vs MPR (SE) | k (folds) |",
                "|---|---|---|---|---|---|"]
        for t in sorted(L[setn]):
            r = L[setn][t]
            for n in names:
                fit = r["fits"][n]
                rem = -r["vs_null"][n]["delta"] / r["null_mse"] * 100 if n != "null" else 0.0
                dv = r["vs_ref"].get(n)
                ks = "; ".join(", ".join(f"{c:.2f}" for c in co[:len(fit["labels"]) - 2]) for co in fit["coefs"]) \
                    if n != "null" else "—"
                dtxt = "—" if dv is None else f"{sgn(dv['delta'], 2)} ({dv['se']:.2f})"
                out.append(f"| {t} | {LABEL[n]} | {fit['rmse']:.2f} | {rem:.2f}% | {dtxt} | {ks} |")
        out += ["", "Pooled over target seasons (negative: the forecaster beats MPR):", "",
                "| Scope | Forecaster | Δ MSE vs MPR | game SE | season-block SE | seasons better than MPR |",
                "|---|---|---|---|---|---|"]
        for scope, lab in (("all", "2022–2026"), ("real_lineups", "2025–2026 (substitution seasons)")):
            for n, v in L["pooled"][f"{setn}_{scope}"].items():
                out.append(f"| {lab} | {LABEL[n]} | {sgn(v['delta'], 2)} | {v['se_game']:.2f} | {f(v['se_block'], 2)} | "
                           f"{v['season_wins']}/{v['of']} |")
        out.append("")
    return "\n".join(out) + "\n"


KEYS = (("schedule_adjusted", "schedule-adjusted, D-I"), ("d1_games", "raw, D-I"), ("all_games", "raw, all"))


def md_wadd(W: dict, meta: dict) -> str:
    out = ["# S3 (2): Wins Added closure, team sums vs team wins", "",
           f"Run {meta['started_utc']} at {meta['commit']}, local DB, read-only session. MPR as in (1). W.Add to "
           "date per player as the site computes it (`compute_market_values` + `wins_added_to_date`): one valued "
           "D-I row per player (most minutes), 1.007 × (mpg/40) × ((O − rO) + (D − rD)) × gp/30. Team sum over "
           "players valued on that team, scaled to 30 team games (x). Targets (y, per 30 games, our DB): "
           "**schedule-adjusted**: D-I wins minus the wins an average D-I team (AdjEM 0) would expect against the "
           "same D-I opponents and sites, by the chain's own logistic σ(0.1343 ΔEM + 0.544 home) on final AdjEM; "
           "**raw**: wins above .500 (all games; D-I games). W.Add prices a player on a league-average schedule "
           "(1.007 wins per EM point), so the schedule-adjusted target is the like-for-like one: slope 1 means "
           "team W.Add sums move one for one with wins, and the intercept is minus a replacement-level team's "
           "wins below average. Raw wins are compressed by schedule (strong teams play strong opponents): the "
           "team AdjEM reference row, x = 1.007 × AdjEM, shows how much.", "",
           "Held out: the replacement level (rO, rD) is re-derived by `derive_market_value`'s rule (minutes-weighted "
           "mean of D-I players outside each team's top 8 by mpg) without the tested season: 2025 uses 2026's, "
           "2026 uses 2025's, 2021–2024 use the pooled 2025 + 2026 level (the shipped rule; those seasons never "
           "entered it). Not held out: WINS_PER_EM 1.007 (logistic fit on 2022–2026 game results) and the chain "
           "slopes 1.0 / 1.0 (chosen on 2025-26 closure against team efficiency).", "",
           f"Replacement level from these runs, pooled 2025 + 2026: O {W['replacement_pooled_2025_2026']['o']:+.3f}, "
           f"D {W['replacement_pooled_2025_2026']['d']:+.3f} (shipped, derived on prod: {s3.SHIPPED_REPL[0]:+.3f} / "
           f"{s3.SHIPPED_REPL[1]:+.3f}). 2026 top 10 by marginal wins here: {W['top10_2026']['in_prod_list']} of 10 "
           "in the reviewed prod list.", "",
           f"{TORVIK_NOTE}", "",
           "| Season | Target | Replacement O / D (source) | Teams | Slope | Intercept | r | RMSE (wins/30) | "
           "Team AdjEM reference: slope / intercept / r / RMSE | Mean x vs mean y (per 30) |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for y, s in W["seasons"].items():
        rp = s["replacement"]
        for key, lab in KEYS:
            c = s["held_out"][key]; ref = s["held_out"][key + "_adjem_reference"]
            out.append(f"| {y} | {lab} | {rp['o']:+.3f} / {rp['d']:+.3f} ({rp['how']}) | {c['n']} | {c['slope']:.3f} | "
                       f"{c['intercept']:+.2f} | {c['r']:.3f} | {c['rmse']:.2f} | {ref['slope']:.3f} / {ref['intercept']:+.2f} / "
                       f"{ref['r']:.3f} / {ref['rmse']:.2f} | {c['mean_x']:+.2f} vs {c['mean_y']:+.2f} |")
    out += ["", "With the shipped constants instead (slope barely moves; the constant shifts every team by about the "
            "same amount):", "", "| Season | Target | Slope | Intercept | r |", "|---|---|---|---|---|"]
    for y, s in W["seasons"].items():
        for key, lab in KEYS:
            c = s["shipped_constants"][key]
            out.append(f"| {y} | {lab} | {c['slope']:.3f} | {c['intercept']:+.2f} | {c['r']:.3f} |")
    out += ["", "Through 2024 MPR is mostly the box prior plus starter-unit RAPM (no substitutions), and 2020–2025 "
            "lack many non-D-I games in our DB (S2), which affects the all-games rows.", ""]
    return "\n".join(out) + "\n"


def md_ffi(F: dict, L: dict, meta: dict) -> str:
    out = ["# S3 (3): Player Four Factor Impact, team closure and lineup prediction", "",
           f"Run {meta['started_utc']} at {meta['commit']}, local DB, read-only session. Player factor RAPM as "
           "`compute_player_ffi` fits it (target season, λ per factor by CV), on the segments it fits (all final "
           "games). Per D-I team with at least 500 segment possessions: raw four-factor margins over its segments "
           "(eFG margin, opponent TOV% − TOV%, ORB% − opponent ORB%, FTR margin; percentage points) vs the "
           "possession-weighted average of its five players' impact margins (own) and of own minus the opponents' "
           "five (the model's own fit of those segments). This closure is in-sample: the impacts were fitted on "
           "these segments. Slope above 1 means the summed impacts understate team margins (ridge shrinkage).", "",
           "| Season | Teams | Factor | Own: slope / r | Own − opp: slope / r |", "|---|---|---|---|---|"]
    for y, c in F.items():
        for fct in s3.FACTORS:
            a, b = c[fct]["own"], c[fct]["own_minus_opp"]
            out.append(f"| {y} | {c['teams']} | {fct} | {a['slope']:.2f} / {a['r']:.3f} | {b['slope']:.2f} / {b['r']:.3f} |")
        out.append(f"| {y} | {c['teams']} | index (team weighted z vs lineup sum of players' wz) | r {c['index']['r']:.3f} | — |")
    out += ["", "Through 2024 the segments are starter units only, so only starters have impacts.", "",
            "## Does it predict lineup results?", "",
            "Next season's lineup margins, set B of the lineup report (same players and segments as MPR):", "",
            "| Scope | Forecaster | Δ MSE vs MPR | game SE | season-block SE | seasons better than MPR |",
            "|---|---|---|---|---|---|"]
    for scope, lab in (("all", "2022–2026"), ("real_lineups", "2025–2026")):
        for n, v in L["pooled"][f"B_{scope}"].items():
            out.append(f"| {lab} | {LABEL[n]} | {sgn(v['delta'], 2)} | {v['se_game']:.2f} | {f(v['se_block'], 2)} | "
                       f"{v['season_wins']}/{v['of']} |")
    out.append("")
    return "\n".join(out) + "\n"


def md_nd1(N: dict, meta: dict) -> str:
    mis = ", ".join(f"{m['team']} ({m['torvik_minus_ours']:+d})" for m in N["mismatched"]) or "none"
    return "\n".join([
        "# S3 (4): 2027 non-D-I games, our DB vs Torvik's records", "",
        f"Run {meta['started_utc']} at {meta['commit']}, local DB, read-only session. Torvik 2027 daily bundle "
        "downloaded 2026-12-15 (one request; Last-Modified 2026-12-14). Torvik's W+L counts every opponent from 2020. "
        f"Our local DB is fully synced through {N['cutoff']} (later days only partly), so both sides are compared "
        f"on that day: our final, played games through {N['torvik_file']} and Torvik's file of that date. Counts "
        "only; no Torvik value.", "",
        "| Item | Count |", "|---|---|",
        f"| D-I teams matched | {N['teams']} (unmatched: {len(N['unmatched_torvik'])} Torvik, {N['unmatched_ours']} ours) |",
        f"| Our games through {N['torvik_file']} | {N['our_games']} |",
        f"| Our non-D-I games | {N['our_non_d1_games']} |",
        f"| Torvik W+L minus our D-I games (Torvik's non-D-I games, plus any D-I game we lack) | {N['torvik_minus_our_d1']} |",
        f"| Torvik W+L minus our all-opponent games | {N['torvik_minus_our_all']:+d} |",
        f"| Teams equal / Torvik more / Torvik fewer | {N['teams_equal']} / {N['teams_torvik_more']} / {N['teams_torvik_fewer']} |",
        f"| Teams that differ | {mis} |",
        f"| Games scheduled but not final through {N['cutoff']} | {N['games_not_final_through_cutoff']} |", "",
        f"Local stored `games_played` (TeamSeasonRatings 2027) is {N['stored_games_played_minus_ours']:+d} games behind "
        "our game rows: the local ratings were last computed before the latest local game sync. That is the local "
        "DB, not prod.", ""]) + "\n"


def run(out: Path, torvik_dir: Path, commit: str, stdout) -> None:
    s3.read_only()
    meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit,
            "caches": {y: {k: load(out, y)[k] for k in ("commit", "computed_utc", "seconds", "truthful")}
                       for y in sorted({s for s, _ in s3.PAIRS} | set(s3.WADD_SEASONS))}}
    N = s3.non_d1_2027(torvik_dir)
    stdout.write("non-D-I 2027 done")
    W = wadd(out, stdout)
    F = ffi_closure(out, stdout)
    L = lineups(out, stdout)
    meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "lineups.md").write_text(md_lineups(L, meta))
    (out / "wadd.md").write_text(md_wadd(W, meta))
    (out / "ffi.md").write_text(md_ffi(F, L, meta))
    (out / "non_d1_2027.md").write_text(md_nd1(N, meta))
    summary = {"meta": meta, "lineups": L, "wadd": W, "ffi_closure": F, "non_d1_2027": N, "torvik_players": TORVIK_NOTE}
    (out / "summary.json").write_text(json.dumps(_j(summary), indent=1))
    stdout.write(f"Done: {out}")
