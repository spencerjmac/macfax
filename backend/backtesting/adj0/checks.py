"""
ADJ-0 check 2: stored-rating identities, 0.10c status, neutral-site flags. Read-only on the database.

  (a) AdjEM = AdjO - AdjD and the means, every season and both row kinds (full season, pre-tournament);
  (b) 0-0 'final' games and 0.10c: how many remain in this database, what they do to the solve's game count
      (shrinkage k, freeze iteration), and what a solve over played games only moves, against the stored ratings;
  (c) a fresh run of compute_adjusted_ratings (--out, writes nothing) against the stored ratings, every season;
  (d) neutral-site flags: 20 known neutral games, and the flag against the rows' home_away every season.
"""

from __future__ import annotations

import csv
import io
import math
import tempfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np


# ── (a) identities ──────────────────────────────────────────────────────────────────────────────────────────

def identities() -> list[dict]:
    from ncaa.models import NationalAverages, TeamSeasonRatings
    from ncaa.utils.d1 import d1_q
    from ncaa.models import Season
    nat = {n.season.year: n for n in NationalAverages.objects.select_related("season")}
    out = []
    for season in Season.objects.order_by("year"):
        for pre in (False, True):
            rows = list(TeamSeasonRatings.all_objects.filter(d1_q(season, "team"), season=season, is_pre_tournament=pre)
                        .values_list("adj_o", "adj_d", "adj_em", "total_possessions", "d1_games_played"))
            rows = [r for r in rows if r[0] is not None and r[1] is not None and r[2] is not None]
            if not rows:
                continue
            o, d, em, poss, g = (np.array([r[i] if r[i] is not None else np.nan for r in rows], float) for i in range(5))
            na = nat.get(season.year)
            w = np.where(np.isnan(poss), 0.0, poss)
            row = {"season": season.year, "pre": pre, "teams": len(rows),
                   "max_abs_em_minus_o_minus_d": float(np.abs(em - (o - d)).max()),
                   "mean_adj_o": float(o.mean()), "mean_adj_d": float(d.mean()), "mean_adj_em": float(em.mean()),
                   "sd_adj_em": float(em.std(ddof=1)),
                   "poss_weighted_mean_adj_em": float((em * w).sum() / w.sum()) if w.sum() > 0 else None,
                   "game_weighted_mean_adj_em": float(np.nansum(em * g) / np.nansum(g)) if np.nansum(g) > 0 else None,
                   "stored_avg_ortg": na.avg_ortg if na else None,
                   "mean_adj_o_minus_avg_ortg": float(o.mean() - na.avg_ortg) if na else None,
                   "mean_adj_d_minus_avg_ortg": float(d.mean() - na.avg_ortg) if na else None}
            out.append(row)
    return out


# ── (b) 0-0 finals and 0.10c ───────────────────────────────────────────────────────────────────────────────

def zero_zero(seasons) -> list[dict]:
    """Per season: game statuses, final 0-0 games, the solve's team-game count with and without them, the
    resulting shrinkage k and freeze iteration (as compute_adjusted_ratings :316-349 does), and the largest
    AdjEM change when the solve runs over played games only (stored metrics as start values, as the production
    full-season path does), against the stored ratings."""
    from django.db.models import Count, Q
    from ncaa.models import Game, PipelineConfig, Season, TeamGameStats
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q
    from backtesting.walkforward import data as wd
    from backtesting.walkforward.closure import production_inputs, stored_metrics_init
    from backtesting.walkforward.solver import solve

    cfg = PipelineConfig.get_config()
    out = []
    for y in seasons:
        season = Season.objects.get(year=y)
        st = dict(Game.objects.filter(season_year=y).values_list("status").annotate(n=Count("id")))
        z = Game.objects.filter(season_year=y, status="final", home_score=0, away_score=0).count()
        base = (Q(game__season_year=y, game__status="final") & d1_q(season, "team") & d1_q(season, "opponent"))
        n_all = TeamGameStats.objects.filter(base).count()
        n_played = TeamGameStats.objects.filter(base & played_games_q("game__")).count()
        ids = wd.production_team_set(y)
        k = len(ids)

        def kf(n):
            avg = n / k
            kk = min(cfg.adj_ratings_shrinkage_ceiling,
                     max(cfg.adj_ratings_shrinkage_floor, cfg.adj_ratings_shrinkage_ceiling - avg * cfg.adj_ratings_shrinkage_decay))
            return avg, kk, max(4, min(20, int(avg / 2.0)))

        a_all, k_all, f_all = kf(n_all)
        a_pl, k_pl, f_pl = kf(n_played)
        row = {"season": y, "statuses": st, "final_0_0": z, "rows_all": n_all, "rows_played": n_played,
               "avg_games_all": a_all, "k_all": k_all, "freeze_all": f_all,
               "avg_games_played": a_pl, "k_played": k_pl, "freeze_played": f_pl}
        if z or n_all != n_played:
            init = stored_metrics_init(y, ids)
            res = {}
            for label, played in (("all_rows", False), ("played_only", True)):
                d = wd.load_season(y, ids, played_only=played)
                s = solve(d, date(y, 12, 31), production_inputs(y, ids, init))
                res[label] = s.aor - s.adr
            stored = {t: (o - dd) for t, (o, dd, _) in wd.stored_final_ratings(y).items()}
            sem = np.array([stored.get(t, np.nan) for t in ids])
            row["max_abs_em_all_rows_vs_stored"] = float(np.nanmax(np.abs(res["all_rows"] - sem)))
            row["max_abs_em_played_vs_stored"] = float(np.nanmax(np.abs(res["played_only"] - sem)))
            row["max_abs_em_played_vs_all_rows"] = float(np.abs(res["played_only"] - res["all_rows"]).max())
            order_all = np.argsort(-res["all_rows"])
            order_pl = np.argsort(-res["played_only"])
            rank_all = np.empty(k, int); rank_all[order_all] = np.arange(k)
            rank_pl = np.empty(k, int); rank_pl[order_pl] = np.arange(k)
            row["max_rank_move_played_vs_all_rows"] = int(np.abs(rank_all - rank_pl).max())
        out.append(row)
    return out


# ── (c) fresh production solve against stored ───────────────────────────────────────────────────────────────

def fresh_vs_stored(seasons) -> list[dict]:
    """compute_adjusted_ratings --season Y --out FILE (no database write) against the stored full-season ratings."""
    from django.core.management import call_command
    from ncaa.models import TeamSeasonRatings
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for y in seasons:
            path = Path(tmp) / f"fresh_{y}.csv"
            call_command("compute_adjusted_ratings", season=y, out=str(path), stdout=io.StringIO())
            fresh = {int(r["team_id"]): r for r in csv.DictReader(open(path))}
            stored = {t: (o, d, em, p) for t, o, d, em, p in TeamSeasonRatings.objects.filter(
                season__year=y, is_pre_tournament=False).values_list("team_id", "adj_o", "adj_d", "adj_em", "adj_tempo")}
            common = [t for t in fresh if t in stored]
            diff = {"adj_o": 0.0, "adj_d": 0.0, "adj_em": 0.0, "adj_tempo": 0.0}
            over = 0
            for t in common:
                f = fresh[t]
                dd = {"adj_o": abs(float(f["adj_o"]) - stored[t][0]), "adj_d": abs(float(f["adj_d"]) - stored[t][1]),
                      "adj_em": abs(float(f["adj_em"]) - stored[t][2]), "adj_tempo": abs(float(f["adj_tempo"]) - stored[t][3])}
                over += max(dd.values()) > 0.01
                for k, v in dd.items():
                    diff[k] = max(diff[k], v)
            out.append({"season": y, "fresh_teams": len(fresh), "stored_teams": len(stored), "common": len(common),
                        "teams_over_0.01": over, **{f"max_{k}": v for k, v in diff.items()}})
    return out


# ── (d) neutral sites ──────────────────────────────────────────────────────────────────────────────────────

# (date, team, team, score, score, where). From memory of the results, not an independent source: the DB's
# score and venue are printed beside each so the identity of the game can be checked by eye.
KNOWN_NEUTRAL = [
    ("2015-04-06", "duke", "wisconsin", 68, 63, "NCAA title game, Indianapolis"),
    ("2016-04-04", "villanova", "north-carolina", 77, 74, "NCAA title game, Houston"),
    ("2017-04-03", "north-carolina", "gonzaga", 71, 65, "NCAA title game, Glendale"),
    ("2018-04-02", "villanova", "michigan", 79, 62, "NCAA title game, San Antonio"),
    ("2019-04-08", "virginia", "texas-tech", 85, 77, "NCAA title game, Minneapolis"),
    ("2021-04-05", "baylor", "gonzaga", 86, 70, "NCAA title game, Indianapolis"),
    ("2022-04-04", "kansas", "north-carolina", 72, 69, "NCAA title game, New Orleans"),
    ("2023-04-03", "connecticut", "san-diego-st", 76, 59, "NCAA title game, Houston"),
    ("2024-04-08", "connecticut", "purdue", 75, 60, "NCAA title game, Glendale"),
    ("2025-04-07", "florida", "houston", 65, 63, "NCAA title game, San Antonio"),
    ("2023-04-01", "connecticut", "miami-fl", 72, 59, "Final Four, Houston"),
    ("2023-04-01", "san-diego-st", "florida-atlantic", 72, 71, "Final Four, Houston"),
    ("2022-04-02", "north-carolina", "duke", 81, 77, "Final Four, New Orleans"),
    ("2019-04-06", "texas-tech", "michigan-st", 61, 51, "Final Four, Minneapolis"),
    ("2018-11-06", "duke", "kentucky", 118, 84, "Champions Classic, Indianapolis"),
    ("2018-11-06", "kansas", "michigan-st", 92, 87, "Champions Classic, Indianapolis"),
    ("2017-11-14", "kansas", "kentucky", 65, 61, "Champions Classic, Chicago"),
    ("2019-03-16", "duke", "florida-st", 73, 63, "ACC final, Charlotte"),
    ("2023-03-11", "duke", "virginia", 59, 49, "ACC final, Greensboro"),
    ("2023-03-11", "texas", "kansas", 76, 56, "Big 12 final, Kansas City"),
    ("2022-03-13", "iowa", "purdue", 112, 70, "Big Ten final, Indianapolis"),
]


def neutral_spot() -> list[dict]:
    from ncaa.models import Game, Team, TeamGameStats
    from ncaa.models.games import game_site
    slugs = {t.slug: t.id for t in Team.objects.filter(slug__in={s for k in KNOWN_NEUTRAL for s in k[1:3]})}
    rows = []
    for dstr, a, b, sa, sb, where in KNOWN_NEUTRAL:
        d0 = date.fromisoformat(dstr)
        ta, tb = slugs.get(a), slugs.get(b)
        row = {"date": dstr, "teams": f"{a} v {b}", "known": where, "known_score": f"{sa}-{sb}", "found": False}
        gs = []
        if ta and tb:
            gs = list(Game.objects.filter(game_date__range=(d0 - timedelta(days=1), d0 + timedelta(days=1)),
                                          home_team_id__in=(ta, tb), away_team_id__in=(ta, tb)))
        if len(gs) == 1:
            g = gs[0]
            scores = {g.home_team_id: g.home_score, g.away_team_id: g.away_score}
            tgs = list(TeamGameStats.objects.filter(game=g).values_list("team_id", "home_away"))
            row.update({"found": True, "game_id": g.id, "game_date": g.game_date.isoformat(),
                        "db_score": f"{scores.get(ta)}-{scores.get(tb)}", "score_matches": (scores.get(ta), scores.get(tb)) == (sa, sb),
                        "neutral_site": g.neutral_site, "rows": ",".join(f"{h}" for _, h in sorted(tgs)),
                        "site_by_rule": sorted({game_site(h, g.neutral_site) for _, h in tgs}),
                        "venue": f"{g.venue_name} ({g.venue_city}, {g.venue_state})", "source": g.source})
        else:
            row["note"] = f"{len(gs)} games matched"
        rows.append(row)
    return rows


def neutral_flags(seasons) -> list[dict]:
    """Per season, D-I v D-I box rows of played final games: flag set vs rows 'N'. flag-only: flagged neutral but
    the rows say H/A (NCAA-sourced seasons by design; game_site reads the flag). rows-only: rows say N but the
    flag is unset (game_site reads the rows, but the solve's elevation penalty tests only the flag)."""
    from django.db.models import Count, Q
    from ncaa.models import Season, TeamGameStats
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q
    out = []
    for y in seasons:
        season = Season.objects.get(year=y)
        base = (Q(game__season_year=y, game__status="final") & d1_q(season, "team") & d1_q(season, "opponent")
                & played_games_q("game__"))
        qs = TeamGameStats.objects.filter(base)
        tot = qs.count()
        flag = qs.filter(game__neutral_site=True).count()
        rown = qs.filter(home_away="N").count()
        both = qs.filter(game__neutral_site=True, home_away="N").count()
        elev = qs.filter(home_away="N", game__neutral_site=False, game__elevation__gt=0).count()
        out.append({"season": y, "rows": tot, "flag": flag, "rows_N": rown, "flag_and_N": both,
                    "flag_only": flag - both, "rows_only": rown - both, "rows_only_with_elevation": elev,
                    "neutral_share": flag / tot if tot else None})
    return out
