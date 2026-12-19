"""
Management command: compute_resume
Résumé metrics as of a date (SOR, WAB, game value, quadrant W-L) to a CSV. Writes nothing to the DB.

Ratings come from compute_adjusted_ratings --as-of <date> (solved in memory, never a stored snapshot).
Games: final games on or before the date, scored, not 0-0, where both teams were D-I that season
(TeamSeasonMembership). Math: ncaa.analytics.resume.

Usage:
    python manage.py compute_resume --season 2024 --as-of 2024-03-17 --out resume_2024-03-17.csv
"""

import csv
import io
from datetime import date, time

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from ncaa.analytics.resume import build_resume, default_bubble_rank
from ncaa.models import Game, NationalAverages, PipelineConfig, Season, Team
from ncaa.utils.d1 import d1_team_ids
from ncaa.utils.game_time import late_game_ids, through_q

COLUMNS = [
    "season", "as_of", "team_id", "team_slug", "adj_em", "rank_adj_em", "games", "wins", "losses",
    "sor_p", "sor_logit", "sor_rank", "wab", "wab_rank", "game_value", "game_value_rank",
    "q1_w", "q1_l", "q2_w", "q2_l", "q3_w", "q3_l", "q4_w", "q4_l",
    "use_bpr_prior", "sor_bench_team_id", "bubble_team_id", "gv_bench_team_id",
    "sor_bench_rank", "bubble_rank", "gv_bench_rank", "margin_cap",
]


def margin_cap_arg(value: str):
    """--margin-cap: a number, or 'none'/'uncapped' for no cap."""
    return None if value.strip().lower() in ("none", "uncapped") else float(value)


def season_games(season_year: int, as_of: date, d1_ids: set, late_ids=frozenset()) -> list:
    """(team_id, opponent_id, site, team_pts, opp_pts) per side, D-I v D-I that season, on or before as_of
    (plus late_ids, see ncaa.utils.game_time)."""
    qs = (Game.objects.filter(through_q(as_of, late_ids), season_year=season_year, status="final",
                              home_score__isnull=False, away_score__isnull=False,
                              home_team_id__in=d1_ids, away_team_id__in=d1_ids)
          .exclude(home_score=0, away_score=0))
    out = []
    for h, a, hs, as_, neutral in qs.values_list("home_team_id", "away_team_id", "home_score", "away_score",
                                                 "neutral_site"):
        out.append((h, a, "neutral" if neutral else "home", hs, as_))
        out.append((a, h, "neutral" if neutral else "away", as_, hs))
    return out


def solve_as_of(season_year: int, as_of: date, no_bpr_prior: bool = False, late_games_until: time = None) -> tuple:
    """compute_adjusted_ratings --as-of, in memory: ({team_id: rating}, use_bpr_prior)."""
    from ncaa.management.commands.compute_adjusted_ratings import Command as Solver

    solver = Solver()
    call_command(solver, season=season_year, as_of=as_of, no_bpr_prior=no_bpr_prior,
                 late_games_until=late_games_until,
                 stdout=io.StringIO(), stderr=io.StringIO())
    return getattr(solver, "solved", None) or {}, bool(solver.use_bpr_prior)


def resume_as_of(season_year: int, as_of: date, *, sor_rank: int = 25, bubble_rank: int = None, gv_rank: int = 5,
                 margin_cap=15.0, no_bpr_prior: bool = False, late_games_until: time = None) -> dict:
    """Résumé rows (one per D-I team that season) and everything they were built from.

    bubble_rank None -> default_bubble_rank(season_year).
    """
    season = Season.objects.filter(year=season_year).first()
    if not season:
        raise CommandError(f"Season {season_year} not found")
    nat = NationalAverages.objects.filter(season=season).first()
    if not nat:
        raise CommandError(f"National averages not found for {season_year}")
    cfg = PipelineConfig.get_config()
    hca = nat.hca_points if nat.hca_points is not None else cfg.fallback_hca
    sigma = nat.prediction_sigma if nat.prediction_sigma is not None else cfg.fallback_sigma
    if bubble_rank is None:
        bubble_rank = default_bubble_rank(season_year)

    ratings, use_bpr_prior = solve_as_of(season_year, as_of, no_bpr_prior, late_games_until)
    d1_ids = d1_team_ids(season)
    games = season_games(season_year, as_of, d1_ids, late_game_ids(season_year, as_of, late_games_until))
    rows, bench = build_resume(games, ratings, sorted(d1_ids), nat_avg_ortg=nat.avg_ortg, hca_points=hca,
                               sigma=sigma, sor_rank=sor_rank, bubble_rank=bubble_rank, gv_rank=gv_rank,
                               margin_cap=margin_cap, eff_weights=cfg.eff_weights(season_year))
    ids = [r["team_id"] for r in rows]
    assert len(ids) == len(set(ids)) == len(d1_ids), "one row per D-I team per date"
    return {"rows": rows, "bench": bench, "ratings": ratings, "games": games, "d1_ids": d1_ids,
            "use_bpr_prior": use_bpr_prior, "unrated": sorted(d1_ids - ratings.keys()),
            "params": {"sor_bench_rank": sor_rank, "bubble_rank": bubble_rank, "gv_bench_rank": gv_rank,
                       "margin_cap": margin_cap}}


class Command(BaseCommand):
    help = "Résumé metrics (SOR, WAB, game value, quadrants) as of a date, to a CSV"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--as-of", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD",
                            help="Games on or before this date")
        parser.add_argument("--out", required=True, metavar="FILE")
        parser.add_argument("--sor-rank", type=int, default=25, help="SOR benchmark: as-of AdjEM rank (default 25)")
        parser.add_argument("--bubble-rank", type=int, default=None,
                            help="WAB bubble: as-of AdjEM rank (default 61; 70 from 2027)")
        parser.add_argument("--gv-rank", type=int, default=5, help="Game value benchmark rank (default 5)")
        parser.add_argument("--margin-cap", type=margin_cap_arg, default=15.0,
                            help="Game value margin cap C (default 15; 'none' = uncapped)")
        parser.add_argument("--no-bpr-prior", action="store_true", default=False,
                            help="Solve the ratings without the BPR prior")

    def handle(self, *args, **opt):
        year, as_of = opt["season"], opt["as_of"]
        res = resume_as_of(year, as_of, sor_rank=opt["sor_rank"], bubble_rank=opt["bubble_rank"],
                           gv_rank=opt["gv_rank"], margin_cap=opt["margin_cap"], no_bpr_prior=opt["no_bpr_prior"])
        if res["unrated"]:
            self.stdout.write(self.style.WARNING(
                f"{len(res['unrated'])} D-I teams have no as-of rating: {res['unrated']}"))
        rows, bench = res["rows"], res["bench"]
        slugs = dict(Team.objects.filter(id__in=[r["team_id"] for r in rows]).values_list("id", "slug"))
        extra = {"season": year, "as_of": as_of.isoformat(), "use_bpr_prior": int(res["use_bpr_prior"]),
                 "sor_bench_team_id": bench["sor"], "bubble_team_id": bench["bubble"],
                 "gv_bench_team_id": bench["gv"], **res["params"]}
        rows.sort(key=lambda r: (r["rank_adj_em"] or 10**6, r["team_id"]))
        with open(opt["out"], "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                out = {**r, **extra, "team_slug": slugs.get(r["team_id"], "")}
                for k in ("adj_em", "sor_p", "sor_logit", "wab", "game_value"):
                    if out[k] is not None:
                        out[k] = round(out[k], 6) if k != "sor_p" else float(f"{out[k]:.6g}")
                w.writerow(out)
        n_games = len(res["games"]) // 2
        self.stdout.write(f"{year} as of {as_of}: {len(rows)} teams, {n_games} D-I games -> {opt['out']}")
