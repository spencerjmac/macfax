"""
Management command: compute_sor
Computes SOR (Strength of Record) ranks for all D1 teams in a season

SOR Definition:
  For each team, the probability that a baseline team (the mean of the D1 teams ranked #20-30 by AdjEM)
  would win at least as many games as the team did, playing the same schedule.
  Lower probability = better SOR rank (harder schedule + better results).

  Only games where both teams were D1 that season count, on both sides: the team's actual wins and the
  baseline's expected wins come from the same games. The probability is exact (a Poisson-binomial over the
  per-game win probabilities), not a simulation. A team with no D1 game gets no SOR rank.

Usage:
    python manage.py compute_sor --season 2026
    python manage.py compute_sor --season 2026 --dry-run --top 25     # print, write nothing
"""

import logging
from dataclasses import dataclass, field

import numpy as np
from django.core.management.base import BaseCommand
from django.db import transaction

from api.matchup_engine import forecast_game_unrounded
from ncaa.models import NationalAverages, PipelineConfig, Season, TeamGameStats, TeamSeasonRatings
from ncaa.seasons import resolve_season_year
from ncaa.utils.d1 import d1_team_ids
from ncaa.utils.played_games import played_games_q

logger = logging.getLogger(__name__)


def poisson_binomial_tail(probs, k: int) -> float:
    """P(X >= k) for X = the number of successes in independent trials with these probabilities.

    Exact: the distribution is built one trial at a time (a convolution), and the tail is summed directly
    rather than as 1 - cdf, so a tiny tail keeps its precision.
    """
    dist = np.zeros(len(probs) + 1)
    dist[0] = 1.0
    for p in probs:
        nxt = dist * (1.0 - p)
        nxt[1:] += dist[:-1] * p
        dist = nxt
    if k <= 0:
        return 1.0
    if k > len(probs):
        return 0.0
    return float(dist[k:].sum())


@dataclass
class SorResult:
    season_year: int
    baseline: dict                              # the baseline team's ratings and the D1 rank range it used
    rows: list = field(default_factory=list)    # best first: rating_id, team_id, team, wins, games, prob, rank_adj_em
    no_d1_game: int = 0                         # D1 teams with ratings but no D1-vs-D1 game: no SOR rank


def compute_sor_season(season_year: int, cfg=None) -> SorResult:
    """SOR for every D1 team that season, without writing anything. Raises ValueError when it cannot run."""
    cfg = cfg or PipelineConfig.get_config()
    season = Season.objects.get(year=season_year)
    nat_avg = NationalAverages.objects.filter(season=season).first()
    if not nat_avg:
        raise ValueError(f"National averages not found for {season_year}")
    nat_avg_ortg = nat_avg.avg_ortg or cfg.fallback_avg_ortg
    hca_points = nat_avg.hca_points if nat_avg.hca_points is not None else cfg.fallback_hca
    sigma = nat_avg.prediction_sigma if nat_avg.prediction_sigma is not None else cfg.fallback_sigma

    d1_ids = d1_team_ids(season_year)
    ratings = {
        r.team_id: r
        for r in TeamSeasonRatings.objects.filter(season=season, team_id__in=d1_ids).select_related("team")
    }
    if not ratings:
        raise ValueError(f"No D1 teams with ratings for {season_year}")

    # Baseline: D1 teams only, ranked by AdjEM (the stored rank_adj_em can include a non-D1 row)
    by_em = sorted(ratings.values(), key=lambda r: (-r.adj_em, r.team_id))
    baseline_teams = by_em[cfg.sor_baseline_rank_min - 1:cfg.sor_baseline_rank_max]
    used = (cfg.sor_baseline_rank_min, cfg.sor_baseline_rank_max)
    if len(baseline_teams) < 5:
        baseline_teams = by_em[cfg.sor_fallback_rank_min - 1:cfg.sor_fallback_rank_max]
        used = (cfg.sor_fallback_rank_min, cfg.sor_fallback_rank_max)
    if not baseline_teams:
        raise ValueError(f"Cannot compute a baseline team (D1 ranks #{used[0]}-{used[1]} not found)")
    base = {
        "adj_em": float(np.mean([t.adj_em for t in baseline_teams])),
        "adj_o": float(np.mean([t.adj_o for t in baseline_teams])),
        "adj_d": float(np.mean([t.adj_d for t in baseline_teams])),
        "adj_tempo": float(np.mean([t.adj_tempo for t in baseline_teams])),
        "ranks": used,
        "teams": len(baseline_teams),
    }

    # One pass over the season's games: both teams D1 (and rated), a real result.
    stats = (
        TeamGameStats.objects
        .filter(game__season_year=season_year, game__status="final", team_id__in=ratings, opponent_id__in=ratings)
        .filter(played_games_q("game__"))
        .select_related("game")
    )
    per_team: dict = {}
    for gs in stats:
        won = gs.won
        if won is None or gs.team_id == gs.opponent_id:     # a missing score is not a loss
            continue
        opp = ratings[gs.opponent_id]
        # the baseline team plays this team's schedule, in this team's place
        prob = forecast_game_unrounded(
            adj_o_a=base["adj_o"], adj_d_a=base["adj_d"], adj_em_a=base["adj_em"], tempo_a=base["adj_tempo"],
            adj_o_b=opp.adj_o, adj_d_b=opp.adj_d, adj_em_b=opp.adj_em, tempo_b=opp.adj_tempo,
            nat_avg_ortg=nat_avg_ortg, hca_points=hca_points, sigma=sigma, site=gs.site,
        )["prob_a"]
        entry = per_team.setdefault(gs.team_id, {"wins": 0, "probs": []})
        entry["wins"] += 1 if won else 0
        entry["probs"].append(prob)

    result = SorResult(season_year=season_year, baseline=base)
    result.no_d1_game = len(ratings) - len(per_team)
    for team_id, entry in per_team.items():
        r = ratings[team_id]
        result.rows.append({
            "rating_id": r.id, "team_id": team_id, "team": r.team.name, "rank_adj_em": r.rank_adj_em,
            "wins": entry["wins"], "games": len(entry["probs"]),
            "prob": poisson_binomial_tail(entry["probs"], entry["wins"]),
        })
    # exact probabilities tie only at 1.0 (no wins): the better AdjEM rank goes first, then the name
    result.rows.sort(key=lambda x: (x["prob"], x["rank_adj_em"] if x["rank_adj_em"] is not None else 10**6, x["team"]))
    return result


class Command(BaseCommand):
    help = 'Compute SOR (Strength of Record) ranks for all D1 teams'

    def add_arguments(self, parser):
        parser.add_argument(
            '--season', type=int, default=None,
            help='Season year (e.g., 2026) (default: the season in play)',
        )
        parser.add_argument(
            '--trials', type=int, default=None,
            help='Ignored: SOR is exact now. Kept so existing callers (update_ncaa_all, the job API) still work',
        )
        parser.add_argument('--dry-run', action='store_true', help='Print the ranking; write nothing')
        parser.add_argument('--top', type=int, default=10, help='How many teams the top and bottom lists show')

    def handle(self, *args, **options):
        cfg = PipelineConfig.get_config()
        season_year = resolve_season_year(options['season'])
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stderr.write(f"❌ Season {season_year} not found")
            return

        self.stdout.write(f"\n{'='*80}")
        self.stdout.write(f"Computing SOR for {season.display_name} (exact, D1 vs D1 games only)")
        self.stdout.write(f"{'='*80}\n")
        try:
            res = compute_sor_season(season_year, cfg)
        except ValueError as e:
            self.stderr.write(f"❌ {e}")
            return

        b = res.baseline
        self.stdout.write(
            f"📏 Baseline team: mean of D1 ranks #{b['ranks'][0]}-#{b['ranks'][1]} ({b['teams']} teams): "
            f"AdjEM {b['adj_em']:.2f}, AdjO {b['adj_o']:.2f}, AdjD {b['adj_d']:.2f}"
        )
        self.stdout.write(f"  • Teams ranked: {len(res.rows)}")
        self.stdout.write(f"  • D1 teams with no D1 game (no SOR rank): {res.no_d1_game}\n")

        if not options['dry_run']:
            ranked = {row["rating_id"]: rank for rank, row in enumerate(res.rows, 1)}
            with transaction.atomic():
                # every row of the season: a team that lost its rank (no D1 game, not D1) is cleared
                rows = list(TeamSeasonRatings.objects.filter(season=season).only("id", "sor_rank"))
                changed = []
                for r in rows:
                    new = ranked.get(r.id)
                    if r.sor_rank != new:
                        r.sor_rank = new
                        changed.append(r)
                TeamSeasonRatings.objects.bulk_update(changed, ["sor_rank"], batch_size=500)
            self.stdout.write(f"  • sor_rank written: {len(changed)} rows changed, {len(ranked)} ranked")

        n = options['top']
        self.stdout.write(f"\n📈 TOP {n} SOR (Best Resumes):")
        for i, row in enumerate(res.rows[:n], 1):
            self.stdout.write(
                f"  {i:2d}. {row['team']:<30} W={row['wins']:2d}/{row['games']:2d}  "
                f"P(baseline >= {row['wins']}) = {row['prob']:.4g}"
            )
        self.stdout.write(f"\n📉 BOTTOM {n} SOR (Worst Resumes):")
        for i, row in enumerate(res.rows[-n:], 1):
            idx = len(res.rows) - n + i
            self.stdout.write(
                f"  {idx:2d}. {row['team']:<30} W={row['wins']:2d}/{row['games']:2d}  "
                f"P(baseline >= {row['wins']}) = {row['prob']:.4g}"
            )
        self.stdout.write(f"\n{'='*80}\n")
