"""
Season loaders for the walk-forward (N1, task 1b-2). Read-only: nothing here writes to the database.

load_season builds the arrays the vectorised solve reads, with the production solve's row filter
(compute_adjusted_ratings :427-443): team-game rows of final games in the season where both the team and the
opponent are D-I in that season. With played_only (the walk-forward), games that were not played (canceled,
postponed, final 0-0) are dropped too; for 2014-2026 no final 0-0 game exists, so the two filters agree.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timezone
from pathlib import Path

import numpy as np
from django.db.models import Q

from backtesting.walkforward.solver import SeasonData
from ncaa.models import Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonRatings
from ncaa.models.games import game_minutes_for
from ncaa.utils.d1 import d1_q, d1_team_ids
from ncaa.utils.played_games import played_games_q

DATA_DIR = Path(__file__).resolve().parent / "data"
PROJECTION_SEASONS = (2020, 2022, 2023, 2024, 2025, 2026)
# Seasons whose frozen projection is left out of the run (flat prior, no projection baseline). Empty = the
# pre-registered run. Set by walkforward_ratings --drop-projection (ADJ-0 provisional rerun of ruling 1b-3 (b)).
DROP_PROJECTION: set[int] = set()


def production_team_set(year: int) -> list[int]:
    """The production solve's team set (:285): D-I in the season with a full-season metrics row."""
    season = Season.objects.get(year=year)
    return sorted(Team.objects.filter(d1_q(season, ""), season_metrics__season=season,
                                      season_metrics__is_pre_tournament=False).values_list("id", flat=True))


def d1_team_set(year: int) -> list[int]:
    """The walk-forward's team set: D-I membership in the season only (1b-1 note 4a)."""
    return sorted(d1_team_ids(year))


def load_season(year: int, team_ids: list[int], played_only: bool) -> SeasonData:
    season = Season.objects.get(year=year)
    index = {tid: i for i, tid in enumerate(team_ids)}
    elev = dict(Team.objects.filter(id__in=team_ids).values_list("id", "elevation"))

    q = Q(game__season_year=year, game__status="final") & d1_q(season, "team") & d1_q(season, "opponent")
    if played_only:
        q &= played_games_q("game__")
    rows = list(TeamGameStats.objects.filter(q).values(
        "team_id", "opponent_id", "game_id", "game__game_date", "fga", "oreb", "tov", "fta", "pts", "ftm", "fg3m", "fg3a",
        "home_away", "minutes", "game__period_count", "game__went_to_ot", "game__neutral_site",
        "game__elevation"))
    rows.sort(key=lambda r: (r["game__game_date"], r["game_id"], r["team_id"]))
    lookup = {(r["game_id"], r["team_id"]): r for r in rows}

    def f(v):
        return float(v or 0)

    n = len(rows)
    out = {k: np.zeros(n) for k in ("fga", "oreb", "tov", "fta", "pts", "minutes", "game_elev")}
    opp_pts = np.full(n, np.nan)
    opp_fga = np.zeros(n)
    opp_poss = np.zeros(n)
    shot = {k: np.zeros(n) for k in ("ftm", "fg3m", "fg3a", "opp_ftm", "opp_fta", "opp_fg3m", "opp_fg3a")}
    dates = np.zeros(n, np.int64)
    games = np.zeros(n, np.int64)
    team = np.full(n, -1, np.int64)
    opp = np.full(n, -1, np.int64)
    ha = np.empty(n, dtype="<U1")
    neutral = np.zeros(n, bool)
    for i, r in enumerate(rows):
        dates[i] = r["game__game_date"].toordinal()
        games[i] = r["game_id"]
        team[i] = index.get(r["team_id"], -1)
        opp[i] = index.get(r["opponent_id"], -1)
        for k in ("fga", "oreb", "tov", "fta", "pts"):
            out[k][i] = f(r[k])
        for k in ("ftm", "fg3m", "fg3a"):
            shot[k][i] = f(r[k])
        out["minutes"][i] = r["minutes"] or game_minutes_for(r["game__period_count"], r["game__went_to_ot"])
        out["game_elev"][i] = f(r["game__elevation"])
        ha[i] = r["home_away"] or ""
        neutral[i] = bool(r["game__neutral_site"])
        o = lookup.get((r["game_id"], r["opponent_id"]))
        if o is not None:
            opp_pts[i] = f(o["pts"])
            opp_fga[i] = f(o["fga"])
            opp_poss[i] = f(o["fga"]) - f(o["oreb"]) + f(o["tov"]) + 0.44 * f(o["fta"])
            for k in ("ftm", "fta", "fg3m", "fg3a"):
                shot["opp_" + k][i] = f(o[k])

    gq = Game.objects.filter(season_year=year, status="final")
    if played_only:
        gq = gq.filter(played_games_q())
    all_games = sorted(gq.values_list("id", "game_date"))
    all_ids = np.array([g for g, _ in all_games], np.int64)
    row_gidx = np.searchsorted(all_ids, games)
    if n and not np.array_equal(all_ids[np.minimum(row_gidx, len(all_ids) - 1)], games):
        raise ValueError(f"{year}: a team-game row's game is missing from the season's final games")
    return SeasonData(
        year=year, team_ids=np.array(team_ids, np.int64),
        team_elev=np.array([float(elev.get(t) or 0) for t in team_ids]),
        date=dates, game=games, team=team, opp=opp, fga=out["fga"], oreb=out["oreb"], tov=out["tov"],
        fta=out["fta"], pts=out["pts"], opp_pts=opp_pts, opp_fga=opp_fga, opp_poss=opp_poss,
        minutes=out["minutes"], home_away=ha, neutral=neutral, game_elev=out["game_elev"],
        opp_elev=np.zeros(n),
        all_game_ids=all_ids,
        all_game_dates=np.array([d.toordinal() for _, d in all_games], np.int64),
        row_gidx=row_gidx,
        ftm=shot["ftm"], fg3m=shot["fg3m"], fg3a=shot["fg3a"], opp_ftm=shot["opp_ftm"], opp_fta=shot["opp_fta"],
        opp_fg3m=shot["opp_fg3m"], opp_fg3a=shot["opp_fg3a"],
    )


@dataclass
class EvalGames:
    """D-I v D-I games played to a final, one row per game, home side as stored on Game."""
    game: np.ndarray
    date: np.ndarray          # ordinal
    home: np.ndarray          # team index in the season's team set
    away: np.ndarray
    neutral: np.ndarray
    home_score: np.ndarray
    away_score: np.ndarray


def load_eval_games(year: int, team_ids: list[int]) -> EvalGames:
    season = Season.objects.get(year=year)
    index = {tid: i for i, tid in enumerate(team_ids)}
    rows = sorted(Game.objects.filter(
        Q(season_year=year, status="final", home_score__isnull=False, away_score__isnull=False)
        & played_games_q() & d1_q(season, "home_team") & d1_q(season, "away_team")
    ).values_list("game_date", "id", "home_team_id", "away_team_id", "neutral_site", "home_score", "away_score"))
    rows = [r for r in rows if r[2] in index and r[3] in index]
    return EvalGames(
        game=np.array([r[1] for r in rows], np.int64),
        date=np.array([r[0].toordinal() for r in rows], np.int64),
        home=np.array([index[r[2]] for r in rows], np.int64),
        away=np.array([index[r[3]] for r in rows], np.int64),
        neutral=np.array([bool(r[4]) for r in rows]),
        home_score=np.array([r[5] for r in rows], float),
        away_score=np.array([r[6] for r in rows], float),
    )


def stored_nat_avg(year: int):
    return NationalAverages.objects.filter(season__year=year).values(
        "avg_ortg", "avg_pace", "hca_points", "prediction_sigma").first()


def stored_hca_history() -> dict[int, float]:
    return dict(NationalAverages.objects.filter(hca_points__isnull=False)
                .values_list("season__year", "hca_points"))


def prior_hca_for(year: int, history: dict[int, float]) -> float | None:
    """ncaa.analytics.hca.prior_hca: mean stored HCA of the last 3 seasons before `year`."""
    vals = [history[y] for y in sorted((y for y in history if y < year), reverse=True)[:3]]
    return sum(vals) / len(vals) if vals else None


def stored_final_ratings(year: int) -> dict[int, tuple[float, float, float]]:
    return {r[0]: (r[1], r[2], r[3]) for r in TeamSeasonRatings.objects.filter(
        season__year=year, is_pre_tournament=False).values_list("team_id", "adj_o", "adj_d", "adj_tempo")}


# ── Frozen projection files ────────────────────────────────────────────────────────────────────────────────

def projection_path(year: int) -> Path:
    return DATA_DIR / f"projection_{year}.csv"


def espn_ids() -> dict[int, str]:
    """team id -> ESPN id; a team with more than one ESPN id is an error (keys must be one-to-one)."""
    from ncaa.models import TeamExternalId
    out: dict[int, str] = {}
    for tid, ext in TeamExternalId.objects.filter(source="espn").values_list("team_id", "external_id"):
        if tid in out and out[tid] != ext:
            raise ValueError(f"team {tid} has two ESPN ids: {out[tid]}, {ext}")
        out[tid] = ext
    if len(set(out.values())) != len(out):
        raise ValueError("an ESPN id maps to two teams")
    return out


def write_frozen_projection(year: int) -> tuple[Path, int, str]:
    """Freeze the stored projection of `year` (rows written 2026-04-29) into a file keyed on ESPN ids.
    Returns (path, rows, computed dates)."""
    from ncaa.models import TeamSeasonProjection
    espn = espn_ids()
    rows = list(TeamSeasonProjection.objects.filter(
        projected_season_year=year, projected_adj_o__isnull=False, projected_adj_d__isnull=False)
        .values_list("team_id", "team__name", "projected_adj_o", "projected_adj_d", "computed_at",
                     "from_season__year"))
    missing = [r[1] for r in rows if r[0] not in espn]
    if missing:
        raise ValueError(f"{year}: teams without an ESPN id: {missing}")
    rows.sort(key=lambda r: int(espn[r[0]]))
    DATA_DIR.mkdir(exist_ok=True)
    path = projection_path(year)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["espn_team_id", "team_name", "projected_adj_o", "projected_adj_d", "computed_at_utc",
                    "from_season"])
        for tid, name, o, d, at, frm in rows:
            w.writerow([espn[tid], name, repr(float(o)), repr(float(d)), at.astimezone(timezone.utc).isoformat(timespec="seconds"), frm])
    dates = f"{min(r[4] for r in rows).astimezone(timezone.utc):%Y-%m-%d %H:%M} to {max(r[4] for r in rows).astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"
    return path, len(rows), dates


def load_frozen_projection(year: int, team_ids: list[int]) -> tuple[dict[int, tuple[float, float]], dict]:
    """team index -> (projected adj_o, adj_d) from the frozen file, mapped through ESPN ids; plus metadata."""
    path = projection_path(year)
    if year in DROP_PROJECTION:
        return {}, {"file": None, "dropped": True}
    if not path.exists():
        return {}, {"file": None}
    by_espn = {v: k for k, v in espn_ids().items()}
    index = {tid: i for i, tid in enumerate(team_ids)}
    out = {}
    unmapped = []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            tid = by_espn.get(r["espn_team_id"])
            if tid is None:
                unmapped.append(r["espn_team_id"])
                continue
            if tid in index:
                out[index[tid]] = (float(r["projected_adj_o"]), float(r["projected_adj_d"]))
    return out, {"file": path.name, "rows_mapped": len(out), "unmapped": unmapped}


def season_dates(ev: EvalGames) -> list[date]:
    return [date.fromordinal(int(d)) for d in np.unique(ev.date)]
