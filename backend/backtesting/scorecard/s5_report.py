"""S5 reports. See s5.py."""
from __future__ import annotations

import json
from pathlib import Path

from backtesting.scorecard.s4_report import _j, f, sg


def _paired_rows(P: dict, panel: str, labels: list[str]) -> list[str]:
    out = ["| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated "
           "(game SE, block SE) | Seasons better |", "|---|---|---|---|---|---|---|"]
    for b in labels[1:]:
        p, c = P[panel]["paired"][f"MPR - {b}"], P[panel]["paired"][f"MPR - {b} (calibrated)"]
        out.append(f"| {b} | {p['seasons_n']} | {p['games']} | **{sg(p['delta'], 2)}** ({f(p['se_game'], 2)}, "
                   f"{f(p['se_block'], 2)}) | {p['season_wins']}/{p['seasons_n']} | {sg(c['delta'], 2)} "
                   f"({f(c['se_game'], 2)}, {f(c['se_block'], 2)}) | {c['season_wins']}/{c['seasons_n']} |")
    return out


def _season_rows(R: dict, labels: list[str]) -> list[str]:
    head = " | ".join(f"{c} gain (players, slot share)" for c in labels)
    out = [f"| Source → target | Games | MSE zero | {head} | " + " | ".join(f"MPR − {b} (game SE)" for b in labels[1:])
           + " |", "|---|---|---|" + "---|" * (2 * len(labels) - 1)]
    for row in R["seasons"]:
        y = row["source"]
        diffs = []
        for b in labels[1:]:
            if row["partial"]:
                p = R["paired"].get(f"MPR - {b} (partial {row['target']})")
                diffs.append(f"{sg(p['delta'], 2)} ({f(p['se_game'], 2)})" if p else "—")
            else:
                s = next(x for x in R["paired"][f"MPR - {b}"]["seasons"] if x["season"] == y)
                diffs.append(f"{sg(s['delta'], 2)} ({f(s['se'], 2)})")
        cells = " | ".join(f"{f(row[c]['gain'], 2)} ({row[c]['players']}, {f(row[c]['slot_share'], 3)})"
                           for c in labels)
        tag = " (partial)" if row["partial"] else ""
        out.append(f"| {y} → {row['target']}{tag} | {row['games']} | {f(row['mse_zero'], 1)} | {cells} | "
                   + " | ".join(diffs) + " |")
    out.append("| **Pooled (full seasons)** | | | " + " | ".join(
        f"**{f(R['pooled'][c]['gain'], 2)}** (calibrated {f(R['pooled'][c]['gain_calibrated'], 2)})" for c in labels)
        + " |" + " |" * (len(labels) - 1))
    out += ["", "Full-sample slope each source's ratings would need on these stints (1 = scale already right): "
            + ", ".join(f"{c} {f(R['pl'][c]['slope_full_sample'], 2)}" for c in labels) + "."]
    return out


def md_stints(S: dict, meta: dict) -> str:
    cw = S["crosswalk"]
    lo = min(v["poss_share_mapped"] for v in S["raptor_coverage"].values())
    out = ["# S5 (1): NBA MPR vs RAPTOR, PREDATOR and LEBRON on next-season stints", "",
           f"Run {meta['started_utc']} at {meta['commit']}{' (dirty tree)' if meta.get('dirty') else ''}, local DB, "
           "read-only session.", "",
           "- **Scorer:** `nba.analytics.eval_stints`, logic unchanged. It builds two rows per lineup stint from "
           "`build_nba_observations`, excluding quality-flagged games and dropping rows under 2 possessions. Target: "
           "points per 100. Weight: possessions. Prediction = intercept + home sign × HCA + Σ O(offense) − "
           "Σ D(defense). Intercept and HCA are refit per candidate per season; unrated players count as 0.",
           "- **Sparse version:** the sparse re-implementation used here reproduces `eval_stints.score` (mse and "
           "mse_zero) to machine precision on 2015 → 2016.",
           "- **Reading the numbers:** gain = MSE with every rating 0 minus the candidate's MSE (higher is better). "
           "Δ MSE = MPR minus the other source (negative: MPR better). Game SE clusters by game, as in the T.1 "
           "holdout analysis; block SE clusters by season.",
           "- **Next-season:** each source season Y's ratings score season Y+1's stints. 2026 → 2027 uses the "
           "partial 2026-27 season in the local DB. It is reported separately, outside the pooled figures.",
           "- **Same players and stints:** in each panel, every candidate keeps only the players that all of the "
           "panel's sources rate for Y (others count as 0), and every candidate is scored on the same Y+1 stints.",
           "- **Slot share:** the share of possession-weighted offensive player slots in Y+1 that the rated set "
           "covers.",
           "- **Calibrated:** the scorer fits no slope, and the sources differ in spread. The calibrated column "
           "multiplies each candidate's ratings by one slope fitted on the panel's other full target seasons "
           "(leave-one-season-out), then rescores.",
           "- **MPR:** stored local `NBAPlayerSeasonStats` obpr/dbpr (native-1, regular season). Season Y uses data "
           "through Y only: the box model is trained on seasons before Y and the chain priors come from earlier "
           "seasons. Local ratings are not the same as prod's.",
           "- **RAPTOR / PREDATOR:** `historical_RAPTOR_by_player.csv` from GitHub fivethirtyeight/data "
           "(CC BY 4.0), columns raptor_offense/raptor_defense and predator_offense/predator_defense.",
           "  - Per 538, 2014 onward is full player-tracking RAPTOR; 2001–2013 is box score plus single-year "
           "regularised plus-minus.",
           "  - The GitHub files end with 2021-22. 2022-23 is only on projects.fivethirtyeight.com and was not used.",
           "  - 538 fitted these on full seasons with its own model history, so they are end-of-season ratings for "
           "Y, like ours.",
           f"- **Player mapping:** RAPTOR carries Basketball-Reference ids. Each regular-season (player, season, team) "
           f"row was matched by normalised name inside our roster for that season and franchise. Fallbacks: same "
           f"last name and first initial, then season-wide.",
           f"  - {cw['ids_mapped']} ids mapped; {cw['ids_with_conflicting_votes']} with conflicting matches; "
           f"{cw['nba_ids_claimed_twice']} NBA ids claimed twice.",
           f"  - The mapped share of RAPTOR possessions is ≥ {100 * lo:.1f}% every season.",
           "  - LEBRON files carry NBA person ids (`nba_id`; `_id` in 2026).",
           "- **DARKO:** not used. darko.app (home and About pages) states no terms of use or licence for its CSV "
           "downloads, so the S5 condition (stated terms allowing private benchmarking) is not met.", ""]
    for key, title, labels in (("raptor", "MPR vs RAPTOR and PREDATOR, sources 2006–2022 (common players)",
                                ["MPR", "RAPTOR", "PREDATOR"]),
                               ("lebron", "MPR vs LEBRON, sources 2016–2026 (common players)", ["MPR", "LEBRON"]),
                               ("all", "All four, sources 2016–2022 (players all four rate)",
                                ["MPR", "RAPTOR", "PREDATOR", "LEBRON"])):
        out += [f"## {title}", ""]
        out += _paired_rows(S, key, labels)
        out += ["", "Per season:", ""]
        out += _season_rows(S[key], labels)
        out += [""]
    out += ["## Sensitivity: only players with ≥ 500 regular-season minutes in Y", "",
            "Same panels, rated set further limited to players with at least 500 minutes in the source season in "
            "our box scores (everyone else 0 for every source). Checks whether extreme ratings of low-minute "
            "players drive the gaps.", ""]
    for key, labels in (("raptor_500", ["MPR", "RAPTOR", "PREDATOR"]),
                        ("all_500", ["MPR", "RAPTOR", "PREDATOR", "LEBRON"])):
        if key in S:
            out += [f"Sources {S[key]['full_seasons'][0]}–{S[key]['full_seasons'][-1]}:", ""]
            out += _paired_rows(S, key, labels)
            out += ["", "Pooled gains: " + ", ".join(
                f"{c} {f(S[key]['pooled'][c]['gain'], 2)} (calibrated {f(S[key]['pooled'][c]['gain_calibrated'], 2)})"
                for c in labels) + ".", ""]
    out += ["## Each source on its own coverage (informational)", "",
            "Not a same-players comparison: each source keeps every player it rates.", ""]
    for key, labels in (("own_raptor", ["MPR", "RAPTOR"]), ("own_lebron", ["MPR", "LEBRON"])):
        out += _paired_rows(S, key, labels)
        out += [""]
    return "\n".join(out) + "\n"


def _cl(c: dict) -> str:
    return f"{f(c['r'], 3)} | {f(c['slope'], 2)} | {sg(c['intercept'], 1)} | {f(c['rmse'], 2)}"


def md_wadd(W: dict, meta: dict) -> str:
    P = W["pooled_within"]
    out = ["# S5 (2): NBA Wins Added closure (and RAPTOR WAR)", "",
           f"Run {meta['started_utc']} at {meta['commit']}{' (dirty tree)' if meta.get('dirty') else ''}, local DB, "
           "read-only session.", "",
           "- **x (W.Add):** team-season Σ stored `wins_added` (local native-1, divisor 27.97, replacement −1.918). "
           "Each player's value is split over his teams by regular-season seconds in our box scores. Per 82 games.",
           "- **Targets:** actual regular-season wins per 82, and schedule-adjusted wins.",
           "  - Schedule-adjusted = (wins − an average team's expected wins on the same schedule) per 82.",
           "  - Expected wins = Σ Φ((−opponent full-season Adjusted Net × league pace / 100 + HCA × site) / 12), with "
           "HCA = the season's mean home margin.",
           "  - NBA schedules are close to balanced, so the two targets differ little.",
           "- **Fit:** OLS of target on x per season (r, slope, intercept, RMSE). Slope 1 means one W.Add is one "
           "win; the intercept is the wins of a zero-W.Add team. Pooled rows remove season means first (season "
           "fixed effects). Reference: the same fit on team Adjusted Net (full season, local re-centred).",
           "- **RAPTOR WAR:** Σ `war_reg_season` from `historical_RAPTOR_by_team.csv`, per 82 games.",
           "  - Regular-season rows only, with team codes mapped to franchises, 2006–2022.",
           "  - W.Add on the same team-seasons is shown beside it.",
           "- **Scope:** this is a closure test and in-sample for every metric: end-of-season ratings against the "
           "same season's wins.", "",
           "## Pooled within-season, full seasons", "",
           "| x | Target | Team-seasons | r | Slope | RMSE |", "|---|---|---|---|---|---|"]
    names = {"wadd": "W.Add 2006–2026", "net": "Adjusted Net 2006–2026 (reference)",
             "wadd_raptor_seasons": "W.Add 2006–2022", "raptor": "RAPTOR WAR 2006–2022"}
    for a in ("wadd", "net", "wadd_raptor_seasons", "raptor"):
        for k in ("wins", "schedule_adjusted"):
            p = P.get(f"{a}|{k}")
            if p:
                out.append(f"| {names[a]} | {k.replace('_', '-')} | {p['n']} | {f(p['r'], 3)} | {f(p['slope'], 2)} | "
                           f"{f(p['rmse'], 2)} |")
    rs = [x for x in W["seasons"] if "wins_raptor_war" in x]
    for k in ("wins", "schedule_adjusted"):
        hi = sum(1 for x in rs if x[k + "_raptor_war"]["r"] > x[k + "_wadd_same_teams"]["r"])
        lo = sum(1 for x in rs if x[k + "_raptor_war"]["rmse"] < x[k + "_wadd_same_teams"]["rmse"])
        out.append(f"\nRAPTOR WAR vs W.Add on the same team-seasons, target {k.replace('_', '-')}: RAPTOR r higher in "
                   f"{hi}/{len(rs)} seasons, RMSE lower in {lo}/{len(rs)}.")
    out += ["", "## Per season", "",
            "| Season | Teams | League Σ W.Add | Mean W.Add | Mean wins | vs wins: r | slope | intercept | RMSE | "
            "vs sched-adj: r | slope | intercept | RMSE | Adj Net r (wins) | RAPTOR WAR vs wins: r | slope | "
            "intercept | RMSE |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in W["seasons"]:
        rw = s.get("wins_raptor_war")
        tag = " (partial)" if s["partial"] else ""
        out.append(f"| {s['season']}{tag} | {s['teams']} | {f(s['league_sum'], 0)} | {f(s['wins']['mean_x'], 1)} | "
                   f"{f(s['wins']['mean_y'], 1)} | {_cl(s['wins'])} | {_cl(s['schedule_adjusted'])} | "
                   f"{f(s['wins_adj_net_reference']['r'], 3)} | " + (_cl(rw) if rw else "— | — | — | —") + " |")
    out += ["", "All figures are per 82 games. 2012 (66 games) and the shortened 2020 and 2021 seasons are scaled to "
            "82. The 2027 row is the partial season so far; it is outside the pooled rows.", ""]
    return "\n".join(out) + "\n"


def write(out: Path, meta: dict, st: dict, wa: dict) -> None:
    (out / "mpr_stints.md").write_text(md_stints(st, meta))
    (out / "wadd_closure.md").write_text(md_wadd(wa, meta))
    (out / "summary_stints.json").write_text(json.dumps(_j({"meta": meta, "stints": st}), indent=1))
    (out / "summary_wadd.json").write_text(json.dumps(_j({"meta": meta, "wadd": wa}), indent=1))
