"""
P1-0: audit of the solver's prior before P1. Read-only on the local database. Writes P1_0_prior_audit.md.

Run from backend/ with the backend venv (Django configured), after the 1b-3 run1, the ADJ-0 provisional rerun
(`adj0/amendA`) and the S1 Torvik bundles exist under ~/Workspace/macfax-runs:

    python P1_0_prior_audit.py <out.md> <work-dir>

Needs backtesting.adj0.buckets (ADJ-0, commit 8962924) and the walk-forward harness.
"""

from __future__ import annotations

import io
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

import django

django.setup()
from django.core.management import call_command  # noqa: E402
from django.db import connection  # noqa: E402

with connection.cursor() as cur:
    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")

from backtesting.adj0 import buckets as bk  # noqa: E402
from backtesting.walkforward import data as wd  # noqa: E402
from ncaa.management.commands.compute_adjusted_ratings import Command as SolveCommand  # noqa: E402
from ncaa.models import PipelineConfig, TeamSeasonProjection  # noqa: E402

RUNS = Path("~/Workspace/macfax-runs").expanduser()
RUN1 = RUNS / "n1-walkforward" / "run1"
RERUN = RUNS / "adj0" / "amendA"
TORVIK = RUNS / "scorecard-s1" / "torvik_raw"
SEASONS = list(range(2014, 2028))
GAMES = (3, 6, 10, 15)


def f(v, nd=3, signed=False):
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


# ── 1a/1b: coverage, and what the as-of solve does ───────────────────────────────────────────────────────────

def cutoff_for(year: int, ids: list[int], g: float):
    """First game day whose cumulative D-I team-games per D-I team reaches g (the solve's avg_games)."""
    d = wd.load_season(year, ids, played_only=True)
    days = np.unique(d.date)
    cum = np.searchsorted(d.date, days, side="right")
    k = len(ids)
    ok = np.nonzero(cum / k >= g)[0]
    if not len(ok):
        return None, None
    i = ok[0]
    return date.fromordinal(int(days[i])), float(cum[i] / k)


def solve_as_of(year: int, cutoff: date):
    cmd = SolveCommand()
    call_command(cmd, season=year, as_of=cutoff, no_write=True, stdout=io.StringIO(), stderr=io.StringIO())
    return cmd


def prior_weights(year: int, ids: list[int], log) -> dict:
    out = {}
    for g in GAMES:
        cutoff, avg = cutoff_for(year, ids, g)
        if cutoff is None:
            out[g] = None
            continue
        cmd = solve_as_of(year, cutoff)
        n_games = {}
        for (tid, gid) in cmd.game_values:
            n_games[tid] = n_games.get(tid, 0) + 1
        avg_ortg = None
        rows = []
        for tid, (sw, k, p_off, p_def) in cmd.team_terms.items():
            rows.append((tid, n_games.get(tid, 0), sw, k, p_off))
        from ncaa.models import NationalAverages
        avg_ortg = NationalAverages.objects.get(season__year=year).avg_ortg
        out[g] = {"cutoff": cutoff.isoformat(), "avg_games": avg, "prior_used": bool(cmd.use_bpr_prior), "rows": rows,
                  "avg_ortg": avg_ortg}
        log(f"  {year} g={g}: {cutoff} avg games {avg:.2f} prior_used={cmd.use_bpr_prior}")
    return out


def share_table(per_season: dict, decay: float) -> dict:
    """For each target n (0, 3, 6, 10, 15) pooled over seasons: k, sum of weights, prior-term weight k/(Σw+k), the
    projection part (× alpha) where the season's solve used a projection and the team has one."""
    res = {}
    for n in (0,) + GAMES:
        ks, sws, shares, proj_shares = [], [], [], []
        for y, d in per_season.items():
            for g, v in d.items():
                if v is None:
                    continue
                for tid, ng, sw, k, p_off in v["rows"]:
                    # n = 0 teams come from the g = 3 date (they have not played yet); n > 0 from the date where the
                    # league average equals n
                    if (n == 0 and g == 3 and ng == 0) or (n > 0 and g == n and ng == n):
                        ks.append(k)
                        sws.append(sw)
                        sh = k / (sw + k)
                        shares.append(sh)
                        has_proj = v["prior_used"] and abs(p_off - v["avg_ortg"]) > 1e-9
                        alpha = max(0.0, 1.0 - n / decay)
                        proj_shares.append(sh * alpha if has_proj else 0.0)
        res[n] = {"teams": len(shares), "k": float(np.mean(ks)) if ks else None, "sum_w": float(np.mean(sws)) if sws else None,
                  "share": float(np.mean(shares)) if shares else None,
                  "proj_share": float(np.mean(proj_shares)) if proj_shares else None,
                  "share_min": float(np.min(shares)) if shares else None, "share_max": float(np.max(shares)) if shares else None}
    return res


# ── 2: ADJ-0 tables split by prior seasons ───────────────────────────────────────────────────────────────────

def split_tables(S1, R1, S2, R2, groups: dict) -> dict:
    out = {}
    gp_bins = bk.GP_BINS
    for name, years in groups.items():
        years = tuple(years)
        r1 = bk.by_bins(S1, R1, years, "gp_all", gp_bins)
        r2 = bk.by_bins(S2, R2, years, "gp_all", gp_bins)
        n1 = bk.by_bins(S1, R1, years, "month", [(11, 11, "Nov")])
        n2 = bk.by_bins(S2, R2, years, "month", [(11, 11, "Nov")])
        d1 = bk.by_bins(S1, R1, years, "month", [(12, 12, "Dec")])
        out[name] = {"gp": list(zip(r1, r2)), "nov": list(zip(n1, n2)), "dec": list(zip(d1, bk.by_bins(S2, R2, years, "month", [(12, 12, "Dec")])))}
    return out


def split_md(name, years, t) -> list[str]:
    head = ["", "Games", "MAE ours (run1)", "MAE ours (rerun)", "MAE Torvik", "MAE last", "Δ MAE run1 − Torvik", "Δ MAE rerun − Torvik",
            "Brier ours (run1)", "Brier ours (rerun)", "Brier Torvik", "Brier last"]

    def row(label, a, b):
        if not a["n"]:
            return None
        d1, d2 = a["d_abs_model_torvik"], b["d_abs_model_torvik"]

        def pm(d):
            se = max(d["se_game"], d["se_block"] if d["se_block"] == d["se_block"] else 0)
            return f"{d['delta']:+.3f} ± {se:.3f}"
        return [label, a["n"], f(a["model"]["mae"]), f(b["model"]["mae"]), f(a["torvik"]["mae"]), f(a["last"]["mae"]), pm(d1), pm(d2),
                f(a["model"]["brier"], 4), f(b["model"]["brier"], 4), f(a["torvik"]["brier"], 4), f(a["last"]["brier"], 4)]
    rows = [row(a["bin"], a, b) for a, b in t["gp"]]
    rows += [row("Nov (all games)", a, b) for a, b in t["nov"]]
    rows += [row("Dec (all games)", a, b) for a, b in t["dec"]]
    rows = [r for r in rows if r]
    return [f"**{name}** (seasons {', '.join(str(y) for y in years)})", ""] + table(head, rows) + [""]


def main(out_md: Path, work: Path):
    work.mkdir(parents=True, exist_ok=True)
    log = lambda m: print(m, flush=True)   # noqa: E731
    cfg = PipelineConfig.get_config()
    run1 = json.loads((RUN1 / "summary.json").read_text())
    rerun = json.loads((RERUN / "summary.json").read_text())
    L = ["# P1-0: the solver's prior, audited before P1", "",
         "2026-12-15, `main` e4e35ef. Local `macfax` database, read-only; nothing written, nothing deployed, config unchanged. "
         "Script: `P1_0_prior_audit.py` (same folder). Run directories: `~/Workspace/macfax-runs/n1-walkforward/run1` (1b-3 run1), "
         "`~/Workspace/macfax-runs/adj0/amendA` (ADJ-0 provisional rerun, 2020 projection out), `~/Workspace/macfax-runs/p1-0`.", ""]

    # ── what the code does (short) ────────────────────────────────────────────────────────────────────────────
    L += ["## What the prior is, in one place", "",
          "`use_bpr_prior` switches the shrinkage *target* of AdjO and AdjD from the league average to a blend of the team's stored "
          "`TeamSeasonProjection` and the league average: `α = max(0, 1 − n_valid_games / bpr_prior_decay_games)`, `target = α·projection + (1−α)·avg_ortg` "
          "(`compute_adjusted_ratings.py:619-627`). The amount of shrinkage `k` is unchanged. It is on only if the projection covers at least `bpr_prior_min_coverage` "
          "of the D-I team set (`:293-310`); tempo is never projected. The walk-forward's \"prior fade\" is the same `bpr_prior_decay_games` "
          "(`walkforward/run.py:211`, `solver.py:181-193`).", "",
          f"Local `PipelineConfig` (read from the local row; production not read): `use_bpr_prior={cfg.use_bpr_prior}`, `bpr_prior_decay_games={cfg.bpr_prior_decay_games}`, "
          f"`bpr_prior_min_coverage={cfg.bpr_prior_min_coverage}`, k floor/ceiling/decay {cfg.adj_ratings_shrinkage_floor}/{cfg.adj_ratings_shrinkage_ceiling}/{cfg.adj_ratings_shrinkage_decay}, "
          f"recency λ {cfg.recency_lambda}, importance {cfg.importance_enabled}.", ""]

    # ── item 1 ────────────────────────────────────────────────────────────────────────────────────────────────
    log("item 1")
    rows_by_year = {}
    for y in SEASONS:
        ids = wd.production_team_set(y)
        idset = set(ids)
        tids = set(TeamSeasonProjection.objects.filter(projected_season_year=y, projected_adj_o__isnull=False,
                                                       projected_adj_d__isnull=False).values_list("team_id", flat=True))
        rows_by_year[y] = {"d1": len(ids), "rows": len(tids), "covered": len(idset & tids), "ids": ids}
    L += ["## 1. Coverage, and what each run used", "",
          "**(a)** Stored `TeamSeasonProjection` rows with projected AdjO and AdjD, against the solve's team set (D-I that season with a metrics row). "
          "All rows are retro-projections computed 2026-04-29 (2020, 2022-26) or 2026-07-08 (2027); there are none for 2014-19 or 2021.", ""]

    # production as-of solves: prior_used and weights
    log("as-of solves")
    per = {}
    for y in SEASONS:
        per[y] = prior_weights(y, rows_by_year[y]["ids"], log)
    used = {y: {g: (v["prior_used"] if v else None) for g, v in d.items()} for y, d in per.items()}

    fr1 = run1["seasons"]
    rows = []
    for y in SEASONS:
        c = rows_by_year[y]
        cov = c["covered"] / c["d1"] if c["d1"] else 0
        wf = fr1.get(str(y))
        usedset = {u for u in used[y].values() if u is not None}
        used_s = "—" if not usedset else ("yes" if usedset == {True} else "no" if usedset == {False} else "mixed")
        rows.append([y, c["d1"], c["rows"], c["covered"], f"{100 * cov:.1f}%", "≥95%" if cov >= cfg.bpr_prior_min_coverage else "below",
                     used_s, (f"{wf['prior_meta'].get('rows_mapped', 0)} ({100 * wf['prior_meta'].get('coverage', 0):.1f}%)" if wf else "—"),
                     (wf["prior"] if wf else "—")])
    L += table(["Season", "D-I teams", "Projection rows", "Rows on D-I teams", "Coverage", "Guard 95%", "As-of solve (production command) used projection",
                "Walk-forward frozen file: teams mapped", "Walk-forward prior"], rows)
    L += ["", "The production-command column is `compute_adjusted_ratings --as-of` at the four cutoffs of item 3, with the local config; it is `no` wherever there is no stored "
          "projection for the season. The walk-forward reads frozen CSV copies of the same rows through ESPN ids, so its coverage differs by a few teams from the "
          "database's.", ""]

    # (c) what run1 current used
    L += ["**(b)** What the 2014-2026 walk-forward \"current\" actually used. The prior only exists in seasons with a projection file (2020, 2022-26); in the other "
          "seven the solve is flat whatever the fade. Fade is one of four tuned constants, picked per held-out fold (leave-one-season-out over the 12 counted seasons).", ""]
    def fold(s, y, k):
        return s["choices"].get(str(y), s["choices"]["all"])[k]      # 2021 is not a tuned fold: uses the all-seasons pick
    rows = []
    for y in SEASONS[:-1]:
        wf = fr1[str(y)]
        active = wf["prior"] == "projection"
        rows.append([f"{y}†" if str(y) not in run1["choices"] else y, "projection" if active else "flat",
                     f"{fold(run1, y, 'fade'):g}", f(max(0.0, 1 - 3 / fold(run1, y, 'fade')) if active else None, 2),
                     "30", f(0.9 if active else None, 2),
                     (f"{fold(rerun, y, 'fade'):g}" if y != 2020 else "flat (dropped)") if True else "",
                     f(max(0.0, 1 - 3 / fold(rerun, y, 'fade')) if (active and y != 2020) else None, 2),
                     f"{fold(run1, y, 's'):g} / {fold(run1, y, 'lam'):g}"])
    L += table(["Season", "Prior in the walk-forward", "Tuned run1: fade", "run1 projection weight in target at 3 games (α)", "Fixed comparison (committed): fade",
                "α at 3 games", "Provisional rerun: fade", "α at 3 games", "run1 s / λ"], rows)
    L += ["", "† 2021 is not a tuned fold (it is excluded from the counted seasons); its row shows the all-seasons pick, which is not used for any forecast of it.", "",
          "α is the projection's weight inside the prior target at 3 games; the share of the *rating* that the target carries is in item 3. "
          "Run1's tuned fade is 2 games in every fold but 2020's, so for 2022-26 the tuned run's prior is flat after the second game; 2020's own season ran the "
          "broken 2020 projection (adj_em SD 25.7) at fade 200. The committed-constants comparison (fade 30) is the closest thing to the live setting. "
          "The provisional rerun (ADJ-0) used fade 200 for every fold and left 2020 flat.", ""]
    # 2027
    ids27 = rows_by_year[2027]
    L += [f"2027 (the season in progress) has {ids27['rows']} projection rows (computed 2026-07-08) on {ids27['covered']} of {ids27['d1']} D-I teams "
          f"({100 * ids27['covered'] / ids27['d1']:.1f}%); the as-of solve at its cutoffs used the projection: "
          f"{', '.join(f'{g} games: ' + ('yes' if used[2027][g] else 'no' if used[2027][g] is not None else 'no such day') for g in GAMES)}.", ""]

    # ── item 2 ────────────────────────────────────────────────────────────────────────────────────────────────
    log("item 2")
    S1 = bk.load_all(RUN1, TORVIK, log=lambda m: None)
    R1 = bk.fit_records(S1)
    S2 = bk.load_all(RERUN, TORVIK, log=lambda m: None)
    R2 = bk.fit_records(S2)
    prior_years = [y for y in bk.SEASONS if fr1[str(y)]["prior"] == "projection"]
    flat_years = [y for y in bk.SEASONS if fr1[str(y)]["prior"] != "projection"]
    groups = {"Seasons with no projection (flat prior whatever the fade)": flat_years,
              "Seasons with a projection file": prior_years,
              "…of those, 2022-26 (usable projections)": [y for y in prior_years if y != 2020],
              "…and 2020 alone (the broken projection)": [2020]}
    tabs = split_tables(S1, R1, S2, R2, groups)
    L += ["## 2. ADJ-0 tables split by prior", "",
          "Same games, forecasters and fitting as ADJ-0 (`adj0_buckets`; HCA and σ fitted per forecaster per leave-one-season-out fold; games all three cover). "
          "\"ours (run1)\" is the 1b-3 tuned run, whose prior is flat after 2 games in 2022-26. \"ours (rerun)\" is the ADJ-0 provisional rerun, whose prior is the projection "
          "at fade 200 (2020 flat). Torvik and last season are the same in both. The first rows are by games played (the smaller of the two teams' counts), then "
          "November and December over all games. Δ is ours minus Torvik, ± the larger of paired game SE and season-block SE; 2014's Torvik coverage starts late.", ""]
    for name, years in groups.items():
        L += split_md(name, years, tabs[name])

    # ── item 3 ────────────────────────────────────────────────────────────────────────────────────────────────
    log("item 3")
    sh = share_table(per, cfg.bpr_prior_decay_games)
    L += ["## 3. How much of a team's rating the prior carries, live config", "",
          "From the production solve itself (`compute_adjusted_ratings --as-of`, final iteration's `team_terms`): the prior term's weight in "
          "`AdjO = (Σw·AdjO_g + k·prior_off) / (Σw + k)` is `k / (Σw + k)`, with Σw the team's total game weight (possessions × recency × importance). "
          "`k` is the league-wide dynamic constant at that day. For n = 3, 6, 10, 15 the cutoff is the first game day on which the league's team-games per team reaches n, and "
          "teams with exactly n valid games on that day are pooled over seasons 2014-2027; for n = 0, teams that had played no valid game on the n = 3 day. "
          "The prior term is the same weight whether the target is the league average or a projection; the last column is the part of it that is projection "
          "(`α = max(0, 1 − n/30)` times the weight, in seasons whose solve used the projection and for teams that have one; 0 otherwise), averaged over all pooled teams.", ""]
    rows = []
    for n in (0,) + GAMES:
        r = sh[n]
        rows.append([n, r["teams"], f(r["k"], 1), f(r["sum_w"], 0), f"{100 * r['share']:.1f}%" if r["share"] is not None else "—",
                     f"{100 * r['share_min']:.1f}-{100 * r['share_max']:.1f}%" if r["share"] is not None else "—",
                     f"{100 * r['proj_share']:.1f}%" if r["proj_share"] is not None else "—"])
    L += table(["Valid games n", "Team-days pooled", "k", "Σw (mean)", "Prior-term weight in AdjO", "range over teams", "of which projection (all pooled teams)"], rows)
    # by prior-season pooled projection share
    rows = []
    for n in (0,) + GAMES:
        ps = []
        for y, d in per.items():
            if not any(v and v["prior_used"] for v in d.values()):
                continue
            for g, v in d.items():
                if v is None or not v["prior_used"]:
                    continue
                for tid, ng, sw, k, p_off in v["rows"]:
                    if (n == 0 and g == 3 and ng == 0) or (n > 0 and g == n and ng == n):
                        if abs(p_off - v["avg_ortg"]) > 1e-9:
                            ps.append((k / (sw + k)) * max(0.0, 1 - n / cfg.bpr_prior_decay_games))
        rows.append([n, len(ps), f"{100 * np.mean(ps):.1f}%" if ps else "—"])
    L += ["", "Projection weight in the rating, only for teams that have a projection in a season whose solve used it:", ""]
    L += table(["Valid games n", "Teams", "Projection weight in AdjO"], rows)
    L += ["", "Reading the first table: the prior term is large for the first handful of games whatever it points at (it is the league average in the seven seasons without a projection), "
          "and halves around 10 games; the projection's own part is smaller because α decays to zero at 30 games. A rating built from n games with no prior would carry weight 0 on the "
          "prior; this is the weight the data are being asked to overcome.", ""]
    out_md.write_text("\n".join(L) + "\n")
    (work / "p1_0.json").write_text(json.dumps({"shares": sh, "coverage": {y: {k: v for k, v in c.items() if k != "ids"} for y, c in rows_by_year.items()},
                                                "used": {str(y): {str(g): v for g, v in d.items()} for y, d in used.items()}}, indent=1, default=str))
    print("wrote", out_md)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]).expanduser())
