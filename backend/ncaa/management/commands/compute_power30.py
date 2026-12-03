"""
Management command: compute_power30
Power 30 composite ranking as of a date, with head-to-head moves, to a CSV. Writes nothing to the DB.

Inputs: the compute_resume rows for the date (SOR, WAB, game value; ratings solved with the BPR prior)
and as-of AdjEM from compute_adjusted_ratings --as-of with and without the BPR prior. Math:
ncaa.analytics.power30.

Usage:
    python manage.py compute_power30 --season 2026 --as-of 2026-03-15 --out power30_2026-03-15.csv
"""

import csv
from datetime import date, time

from django.core.management.base import BaseCommand, CommandError

from ncaa.analytics.power30 import INPUTS, QS_KEYS, build_power30, series_wins
from ncaa.management.commands.compute_resume import margin_cap_arg, resume_as_of, solve_as_of
from ncaa.models import Team

COLUMNS = (["season", "as_of", "rank", "team_id", "team_slug", "composite", "composite_rank",
            "resume_score", "resume_rank", "power_score", "power_rank"]
           + [c for k in INPUTS + ("qs",) for c in (k, f"z_{k}")]
           + ["in_pool", "h2h_moved", "h2h_over_team_id", "games",
              "pillar_r", "vif", "pool_n", "pool_composite_sd", "h2h_threshold", "h2h_moves",
              "pool_size", "resume_weight", "sor_weight", "wab_weight", "gv_weight", "qs_weight", "tau",
              "sor_bench_rank", "bubble_rank", "gv_bench_rank", "margin_cap", "use_bpr_prior"])
FLOATS = {"composite", "resume_score", "power_score", "pillar_r", "vif", "pool_composite_sd", "h2h_threshold",
          *INPUTS, *(f"z_{k}" for k in INPUTS), "qs", "z_qs"}


def power30_inputs(season_year: int, as_of: date, *, sor_rank: int = 25, bubble_rank: int = None, gv_rank: int = 5,
                   margin_cap=15.0, late_games_until: time = None) -> dict:
    """Everything build_power30 needs for a date: résumé inputs per team, season-series wins, and the as-of
    ratings with and without the BPR prior ({team_id: {"aor", "adr", "pace"}})."""
    res = resume_as_of(season_year, as_of, sor_rank=sor_rank, bubble_rank=bubble_rank, gv_rank=gv_rank,
                       margin_cap=margin_cap, late_games_until=late_games_until)
    no_prior, _ = solve_as_of(season_year, as_of, no_bpr_prior=True, late_games_until=late_games_until)
    teams = {}
    for r in res["rows"]:
        t = r["team_id"]
        np_r = no_prior.get(t)
        teams[t] = {"games": r["games"], "sor_logit": r["sor_logit"], "wab": r["wab"],
                    "game_value": r["game_value"], "adj_em_prior": r["adj_em"],
                    "adj_em_no_prior": (np_r["aor"] - np_r["adr"]) if np_r else None,
                    **{k: r[k] for k in QS_KEYS}, "wins": r["wins"], "losses": r["losses"],
                    "q1_l": r["q1_l"], "sor_p": r["sor_p"]}
    keep = ("aor", "adr", "pace")
    return {"teams": teams, "wins": series_wins(res["games"]), "use_bpr_prior": res["use_bpr_prior"],
            "params": res["params"],
            "ratings_prior": {t: {k: r[k] for k in keep} for t, r in res["ratings"].items()},
            "ratings_no_prior": {t: {k: r[k] for k in keep} for t, r in no_prior.items()}}


class Command(BaseCommand):
    help = "Power 30 composite (résumé + power) with head-to-head moves, as of a date, to a CSV"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--as-of", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD",
                            help="Games on or before this date")
        parser.add_argument("--out", required=True, metavar="FILE")
        parser.add_argument("--pool-size", type=int, default=100,
                            help="Pool = top P by AdjEM rank union top P by WAB rank (default 100)")
        parser.add_argument("--resume-weight", type=float, default=0.60,
                            help="w in composite = w*résumé + (1-w)*power (default 0.60)")
        parser.add_argument("--sor-weight", type=float, default=0.35, help="Résumé weight on SOR (default 0.35)")
        parser.add_argument("--wab-weight", type=float, default=0.30, help="Résumé weight on WAB (default 0.30)")
        parser.add_argument("--gv-weight", type=float, default=0.35,
                            help="Résumé weight on game value (default 0.35)")
        parser.add_argument("--qs-weight", type=float, default=0.0,
                            help="Résumé weight on the quadrant score Q1W + .5 Q2W - Q3L - 2 Q4L (default 0)")
        parser.add_argument("--tau", type=float, default=0.30,
                            help="Head-to-head gap limit, in pool composite SDs (default 0.30)")
        parser.add_argument("--sor-rank", type=int, default=25, help="SOR benchmark: as-of AdjEM rank (default 25)")
        parser.add_argument("--bubble-rank", type=int, default=None,
                            help="WAB bubble: as-of AdjEM rank (default 61; 70 from 2027)")
        parser.add_argument("--gv-rank", type=int, default=5, help="Game value benchmark rank (default 5)")
        parser.add_argument("--margin-cap", type=margin_cap_arg, default=15.0,
                            help="Game value margin cap C (default 15; 'none' = uncapped)")

    def handle(self, *args, **opt):
        year, as_of = opt["season"], opt["as_of"]
        if opt["pool_size"] < 2:
            raise CommandError("--pool-size must be at least 2")
        res = power30_inputs(year, as_of, sor_rank=opt["sor_rank"], bubble_rank=opt["bubble_rank"],
                             gv_rank=opt["gv_rank"], margin_cap=opt["margin_cap"])
        teams = res["teams"]
        try:
            rows, stats = build_power30(teams, res["wins"], pool_size=opt["pool_size"],
                                        w_resume=opt["resume_weight"], w_sor=opt["sor_weight"],
                                        w_wab=opt["wab_weight"], w_gv=opt["gv_weight"], w_qs=opt["qs_weight"],
                                        tau=opt["tau"])
        except ValueError as e:
            raise CommandError(f"{year} as of {as_of}: {e}")

        included = [t for t, d in teams.items() if d["games"]]
        ids = [r["team_id"] for r in rows]
        assert len(ids) == len(set(ids)) == len(included), "one row per team with games"
        assert [r["rank"] for r in rows] == list(range(1, len(rows) + 1)), "ranks 1..N unique"

        slugs = dict(Team.objects.filter(id__in=ids).values_list("id", "slug"))
        extra = {"season": year, "as_of": as_of.isoformat(), "pool_size": opt["pool_size"],
                 "resume_weight": opt["resume_weight"], "sor_weight": opt["sor_weight"],
                 "wab_weight": opt["wab_weight"], "gv_weight": opt["gv_weight"], "qs_weight": opt["qs_weight"],
                 "tau": opt["tau"],
                 "use_bpr_prior": int(res["use_bpr_prior"]), **res["params"],
                 **{k: stats[k] for k in ("pillar_r", "vif", "pool_n", "pool_composite_sd", "h2h_threshold",
                                          "h2h_moves")}}
        with open(opt["out"], "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                out = {**r, **extra, "team_slug": slugs.get(r["team_id"], ""), "games": teams[r["team_id"]]["games"],
                       "in_pool": int(r["in_pool"]), "h2h_moved": int(r["h2h_moved"]),
                       "h2h_over_team_id": r["h2h_over"] or ""}
                out.pop("h2h_over")
                for k in FLOATS:
                    out[k] = round(out[k], 6)
                w.writerow(out)
        self.stdout.write(
            f"{year} as of {as_of}: {len(rows)} teams ({len(stats['excluded'])} 0-game excluded), "
            f"pool {stats['pool_n']}, pillar r {stats['pillar_r']:.3f}, VIF {stats['vif']:.2f}, "
            f"H2H moves {stats['h2h_moves']} -> {opt['out']}")
