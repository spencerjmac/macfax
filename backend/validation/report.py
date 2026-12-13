"""
Forecast-log report (registry N2): grade the locked pregame snapshots against finals and baselines.

Read-only. Nothing here reads GameValidationResult or ValidationSummary: every number is computed from the
snapshot row and the game's stored final score, so the report does not depend on the nightly scoring step.

Which snapshots are graded (all of these):
  1. PredictionSnapshot with season_year = the season, snapshot_type 'pregame' and is_locked;
  2. its game is dated (game_date, US Eastern) inside the window asked for;
  3. the game was played: status 'final' with both scores, not canceled or postponed, not stored 0-0;
  4. the snapshot was locked before the game could have started: before the listed tip-off, or, when no
     time is listed, before 10:00 ET on the game date (the same rule snapshot_predictions logs by).
The log holds one row per (game, model_version), so a game appears once per version. snapshot_predictions
only logs D-I v D-I games. A game postponed and played later keeps its original forecast; those are graded
and counted ('locked_2plus_days_early').

Model numbers are the stored ones (margin and total to 0.1, probability to 0.001): what was published.

Baselines, per game, from data dated before the game only. Each uses the snapshot's own HCA and sigma (the
production values on the morning of the forecast) and the game's stored neutral-site flag, and turns a
margin into a probability with the production Normal CDF.
  home_court   margin = HCA (0 on a neutral floor).
  last_season  the production forecast formula on last season's final ratings (AdjO, AdjD, tempo) with last
               season's national average efficiency.
  preseason    the same formula on a frozen preseason projection (AdjO, AdjD), with last season's tempo and
               national average (a projection has neither). The values are a file in validation/data, keyed
               on ESPN team ids, not TeamSeasonProjection: the stored rows are rewritten by later runs. Used
               only if the file's computed date is before the season's first game. A game with a team that
               has no row is left out of this baseline; the report counts those games and names the teams.
  constant     (totals) mean combined score of the season's played D-I v D-I games dated before the game.

Differences are model minus baseline on the games both cover, with a paired standard error: the SD of the
per-game difference over sqrt(n); a jackknife for the RMSE difference. Games are treated as independent.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from django.db.models import Min

from api.matchup_engine import compute_win_probability, forecast_game_unrounded
from ncaa.models import Game, NationalAverages, Season, Team, TeamExternalId, TeamSeasonRatings
from ncaa.utils.d1 import d1_q
from ncaa.utils.game_time import ET, listed_tip
from ncaa.utils.played_games import played_games_q
from validation.models import PredictionSnapshot
from validation.management.commands.snapshot_predictions import NO_TIP_START_ET

BASELINES = ("home_court", "last_season", "preseason")
PROB_FLOOR = 1e-7
CALIBRATION_BINS = 10
STALE_DAYS = 2
# Season -> the frozen preseason projection (N2 ruling, 2026-12-13). Source: docs/model_status/evidence/N2.
FROZEN_PRESEASON = {2027: Path(__file__).resolve().parent / "data" / "preseason_2027_projection.csv"}
SELECTION_COUNTS = ("locked_in_window", "graded", "graded_neutral", "locked_2plus_days_early",
                    "graded_without_hca_or_sigma", "preseason_excluded_games", "excluded_not_played",
                    "excluded_not_final", "excluded_locked_after_start")


def locked_before_start(snapshot, game) -> bool:
    locked = snapshot.locked_at or snapshot.predicted_at
    tip = listed_tip(game.start_time_utc, game.raw_json)
    if tip is None:
        tip = datetime.combine(game.game_date, NO_TIP_START_ET, ET)
    return locked < tip


# ── Baseline inputs ──────────────────────────────────────────────────────────

def last_season_inputs(season_year: int):
    """({team_id: (adj_o, adj_d, tempo)}, national avg ortg, note) from the season before."""
    prev = season_year - 1
    ratings = {
        r["team_id"]: (r["adj_o"], r["adj_d"], r["adj_tempo"])
        for r in TeamSeasonRatings.all_objects.filter(season__year=prev, is_pre_tournament=False)
        .values("team_id", "adj_o", "adj_d", "adj_tempo")
    }
    avg = NationalAverages.objects.filter(season__year=prev).values_list("avg_ortg", flat=True).first()
    if not ratings or not avg:
        return {}, None, f"unavailable: no final ratings or national average for {prev}"
    written = max(
        TeamSeasonRatings.all_objects.filter(season__year=prev, is_pre_tournament=False)
        .values_list("computed_at", flat=True)
    )
    return ratings, avg, f"{len(ratings)} final {prev} ratings, last written {written.astimezone(ET):%Y-%m-%d}"


def preseason_inputs(season_year: int, last: dict):
    """({team_id: (adj_o, adj_d, tempo)}, note) from the frozen file; empty unless it predates the season."""
    path = FROZEN_PRESEASON.get(season_year)
    if path is None:
        return {}, f"unavailable: no frozen preseason file for {season_year}"
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    computed = max(date.fromisoformat(r["computed_date"]) for r in rows)
    first = (Game.objects.filter(played_games_q(), season_year=season_year)
             .aggregate(d=Min("game_date"))["d"])
    if first is None:
        return {}, f"unavailable: no games stored for {season_year}, so nothing to date the projection against"
    if computed >= first:
        return {}, f"unavailable: {path.name} was computed {computed}, on or after the first game ({first})"

    teams = defaultdict(list)
    for team_id, espn_id in (TeamExternalId.objects
                             .filter(source="espn", external_id__in=[r["espn_team_id"] for r in rows])
                             .values_list("team_id", "external_id")):
        teams[espn_id].append(team_id)
    out, unmatched = {}, []
    for r in rows:
        if r["espn_team_id"] not in teams:
            unmatched.append(r["espn_team_id"])
        for team_id in teams.get(r["espn_team_id"], []):
            if team_id in last:
                out[team_id] = (float(r["projected_adj_o"]), float(r["projected_adj_d"]), last[team_id][2])
    note = (f"{path.name}: {len(rows)} frozen rows, computed {computed} (before the first game, {first}); "
            f"{len(out)} teams matched")
    if unmatched:
        note += f"; ESPN ids with no team here: {', '.join(unmatched)}"
    return out, note


def constant_totals(season_year: int):
    """A function date -> mean total of the season's played D-I v D-I games dated before it (or None)."""
    season = Season.objects.get(year=season_year)
    rows = sorted(
        Game.objects.filter(
            d1_q(season, "home_team"), d1_q(season, "away_team"), played_games_q(),
            season_year=season_year, status="final", home_score__isnull=False, away_score__isnull=False,
        ).values_list("game_date", "home_score", "away_score")
    )
    dates = np.array([d.toordinal() for d, _, _ in rows])
    running = np.cumsum([h + a for _, h, a in rows]) if rows else np.zeros(0)

    def before(day: date):
        n = int(np.searchsorted(dates, day.toordinal(), side="left"))
        return float(running[n - 1] / n) if n else None

    return before


def rating_margin(home, away, avg_ortg, hca, sigma, neutral) -> float:
    (o_h, d_h, t_h), (o_a, d_a, t_a) = home, away
    return forecast_game_unrounded(
        adj_o_a=o_h, adj_d_a=d_h, adj_em_a=o_h - d_h, tempo_a=t_h,
        adj_o_b=o_a, adj_d_b=d_a, adj_em_b=o_a - d_a, tempo_b=t_a,
        nat_avg_ortg=avg_ortg, hca_points=hca, sigma=sigma, site="neutral" if neutral else "home",
    )["margin"]


# ── Selection ────────────────────────────────────────────────────────────────

def load(season_year: int, date_from: date | None = None, date_to: date | None = None):
    """(graded rows, selection counts, notes on the baselines). See the module docstring for the rules."""
    counts = Counter(dict.fromkeys(SELECTION_COUNTS, 0))
    after_tip = []
    no_preseason = Counter()     # team id -> graded games the preseason baseline loses for want of its row
    last, last_avg, last_note = last_season_inputs(season_year)
    pre, pre_note = preseason_inputs(season_year, last)
    const = constant_totals(season_year)
    qs = (PredictionSnapshot.objects
          .filter(season_year=season_year, snapshot_type="pregame", is_locked=True)
          .select_related("game").order_by("game__game_date", "game_id"))
    if date_from:
        qs = qs.filter(game__game_date__gte=date_from)
    if date_to:
        qs = qs.filter(game__game_date__lte=date_to)

    rows = []
    for s in qs:
        g = s.game
        counts["locked_in_window"] += 1
        if g.status in ("canceled", "postponed") or (g.status == "final" and g.home_score == 0 and g.away_score == 0):
            counts["excluded_not_played"] += 1
            continue
        if g.status != "final" or g.home_score is None or g.away_score is None:
            counts["excluded_not_final"] += 1
            continue
        if not locked_before_start(s, g):
            counts["excluded_locked_after_start"] += 1
            after_tip.append(g.pk)
            continue
        counts["graded"] += 1
        counts["graded_neutral"] += bool(g.neutral_site)
        locked_day = (s.locked_at or s.predicted_at).astimezone(ET).date()
        counts["locked_2plus_days_early"] += (g.game_date - locked_day) >= timedelta(days=STALE_DAYS)

        preds = {"model": (s.projected_home_margin, s.home_win_probability)}
        hca, sigma = s.hca_points, s.sigma_used
        if hca is None or not sigma:
            counts["graded_without_hca_or_sigma"] += 1
        else:
            margins = {"home_court": 0.0 if g.neutral_site else hca}
            for name, table in (("last_season", last), ("preseason", pre)):
                if s.home_team_id in table and s.away_team_id in table:
                    margins[name] = rating_margin(table[s.home_team_id], table[s.away_team_id], last_avg,
                                                  hca, sigma, g.neutral_site)
            missing = [t for t in (s.home_team_id, s.away_team_id) if t not in pre] if pre else []
            counts["preseason_excluded_games"] += bool(missing)
            no_preseason.update(missing)
            for name, m in margins.items():
                preds[name] = (m, float(compute_win_probability(m, sigma)[0]))
        rows.append({
            "game_id": g.pk, "date": g.game_date, "model_version": s.model_version,
            "margin": g.home_score - g.away_score, "total": g.home_score + g.away_score,
            "model_total": s.projected_total, "constant_total": const(g.game_date), "preds": preds,
        })
    names = Team.objects.in_bulk(list(no_preseason))
    excluded = dict(sorted((names[t].name, n) for t, n in no_preseason.items()))
    notes = {"last_season": last_note, "preseason": pre_note, "preseason_excluded_teams": excluded,
             "locked_after_start_game_ids": after_tip}
    return rows, dict(counts), notes


# ── Metrics ──────────────────────────────────────────────────────────────────

def per_game(pred, prob, margin) -> dict:
    pred, prob, margin = (np.asarray(x, float) for x in (pred, prob, margin))
    won = (margin > 0).astype(float)
    p = np.clip(prob, PROB_FLOOR, 1 - PROB_FLOOR)
    err = pred - margin
    return {
        "err": err, "ae": np.abs(err),
        "su": np.where(pred == 0, 0.5, (np.sign(pred) == np.sign(margin)).astype(float)),
        "brier": (prob - won) ** 2,
        "logloss": -(won * np.log(p) + (1 - won) * np.log(1 - p)),
    }


def metrics(g: dict) -> dict:
    return {
        "n": len(g["err"]), "mae": float(g["ae"].mean()), "rmse": float(np.sqrt((g["err"] ** 2).mean())),
        "bias": float(g["err"].mean()), "su": float(g["su"].mean()), "brier": float(g["brier"].mean()),
        "logloss": float(g["logloss"].mean()),
    }


def mean_se(d) -> tuple[float, float | None]:
    d = np.asarray(d, float)
    return float(d.mean()), (float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else None)


def rmse_diff_se(err_a, err_b) -> tuple[float, float | None]:
    a, b = np.asarray(err_a, float) ** 2, np.asarray(err_b, float) ** 2
    n = len(a)
    diff = float(np.sqrt(a.mean()) - np.sqrt(b.mean()))
    if n < 2:
        return diff, None
    leave_out = np.sqrt((a.sum() - a) / (n - 1)) - np.sqrt((b.sum() - b) / (n - 1))
    return diff, float(np.sqrt((n - 1) / n * ((leave_out - leave_out.mean()) ** 2).sum()))


def paired(model: dict, base: dict) -> dict:
    out = {"mae": mean_se(model["ae"] - base["ae"]), "rmse": rmse_diff_se(model["err"], base["err"]),
           "bias": mean_se(model["err"] - base["err"])}
    for k in ("su", "brier", "logloss"):
        out[k] = mean_se(model[k] - base[k])
    return out


def calibration(prob, margin) -> list[dict]:
    """Fixed-width bins of the home win probability."""
    prob, won = np.asarray(prob, float), (np.asarray(margin, float) > 0).astype(float)
    idx = np.minimum((prob * CALIBRATION_BINS).astype(int), CALIBRATION_BINS - 1)
    out = []
    for b in range(CALIBRATION_BINS):
        m = idx == b
        row = {"lo": b / CALIBRATION_BINS, "hi": (b + 1) / CALIBRATION_BINS, "n": int(m.sum())}
        if row["n"]:
            row["predicted"], row["observed"] = float(prob[m].mean()), float(won[m].mean())
            row["gap"] = row["observed"] - row["predicted"]
        out.append(row)
    return out


def grade(rows: list[dict], name: str) -> dict | None:
    """Per-game arrays for one forecaster over the rows that have it; None if none do."""
    have = [r for r in rows if name in r["preds"]]
    if not have:
        return None
    return per_game([r["preds"][name][0] for r in have], [r["preds"][name][1] for r in have],
                    [r["margin"] for r in have])


def totals_block(rows: list[dict]) -> dict:
    def stats(err):
        return {"n": len(err), "mae": float(np.abs(err).mean()), "bias": float(err.mean())}

    out = {"model": stats(np.array([r["model_total"] - r["total"] for r in rows], float))}
    have = [r for r in rows if r["constant_total"] is not None]
    if have:
        model = np.array([r["model_total"] - r["total"] for r in have], float)
        const = np.array([r["constant_total"] - r["total"] for r in have], float)
        out["constant"] = stats(const)
        out["model_on_same_games"] = stats(model)
        out["diff"] = {"mae": mean_se(np.abs(model) - np.abs(const)), "bias": mean_se(model - const)}
    return out


def block(rows: list[dict]) -> dict:
    out = {"n": len(rows), "model": metrics(grade(rows, "model")), "baselines": {},
           "calibration": calibration([r["preds"]["model"][1] for r in rows], [r["margin"] for r in rows]),
           "totals": totals_block(rows)}
    for name in BASELINES:
        have = [r for r in rows if name in r["preds"]]
        if not have:
            continue
        model, base = grade(have, "model"), grade(have, name)
        out["baselines"][name] = {"baseline": metrics(base), "model_on_same_games": metrics(model),
                                  "diff": paired(model, base)}
    return out


def build(season_year: int, date_from: date | None = None, date_to: date | None = None) -> dict:
    """The report: per model_version, one block for the whole window and one per calendar month."""
    rows, counts, notes = load(season_year, date_from, date_to)
    versions = {}
    for version in sorted({r["model_version"] for r in rows}):
        mine = [r for r in rows if r["model_version"] == version]
        windows = {"all": block(mine)}
        for month in sorted({f"{r['date']:%Y-%m}" for r in mine}):
            windows[month] = block([r for r in mine if f"{r['date']:%Y-%m}" == month])
        versions[version] = {"first_game": str(min(r["date"] for r in mine)),
                             "last_game": str(max(r["date"] for r in mine)), "windows": windows}
    return {"season": season_year, "from": str(date_from) if date_from else None,
            "to": str(date_to) if date_to else None, "selection": counts, "notes": notes, "versions": versions}
