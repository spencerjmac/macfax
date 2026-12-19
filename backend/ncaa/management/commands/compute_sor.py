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

  Ranking: by log P(X >= wins) - log P(X < wins), computed in log space. The probability itself rounds to 1.0
  for weak records, which left the bottom of the table tied or ordered by float noise (it changed between
  runs). Exact ties (teams with no wins) go to the better AdjEM.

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


def log_poisson_binomial(probs) -> np.ndarray:
    """log P(X = j), j = 0..n, for X = the number of successes in independent trials with these probabilities.

    Built one trial at a time (a convolution) in log space, so neither end of the distribution underflows.
    The probabilities are sorted first: the result then does not depend on the order the games arrive in
    (the query has no order, and float sums in a different order differ in the last bits).
    """
    logd = np.full(len(probs) + 1, -np.inf)
    logd[0] = 0.0
    with np.errstate(divide="ignore", invalid="ignore"):
        for p in sorted(probs):
            nxt = logd + np.log1p(-p)
            nxt[1:] = np.logaddexp(nxt[1:], logd[:-1] + np.log(p))
            logd = nxt
    return logd


def _logsumexp(x) -> float:
    return float(np.logaddexp.reduce(x)) if len(x) else -np.inf


def poisson_binomial_tail(probs, k: int) -> float:
    """P(X >= k) for X = the number of successes in independent trials with these probabilities. Exact; the
    tail is summed directly (in log space), so a tiny tail keeps its precision."""
    if k <= 0:
        return 1.0
    if k > len(probs):
        return 0.0
    return float(np.exp(_logsumexp(log_poisson_binomial(probs)[k:])))


def sor_logit(probs, k: int) -> float:
    """log P(X >= k) - log P(X < k): the SOR sort key, increasing in P(X >= k).

    P(X >= k) itself rounds to 1.0 for a weak record (the baseline team almost surely wins that many), so
    weak teams tied or were ordered by float noise. Both logs stay exact at either end of the distribution.
    """
    if k <= 0:
        return np.inf
    if k > len(probs):
        return -np.inf
    logd = log_poisson_binomial(probs)
    return _logsumexp(logd[k:]) - _logsumexp(logd[:k])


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
    eff_weights = cfg.eff_weights(season_year)   # model 2.1: the additive forecast (None = multiplicative)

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
            nat_avg_ortg=nat_avg_ortg, hca_points=hca_points, sigma=sigma, site=gs.site, eff_weights=eff_weights,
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
            "adj_em": r.adj_em, "wins": entry["wins"], "games": len(entry["probs"]),
            "prob": poisson_binomial_tail(entry["probs"], entry["wins"]),
            "logit": sor_logit(entry["probs"], entry["wins"]),
        })
    # Lower P(baseline >= wins) is the better record. Exact ties (no wins: P = 1) go to the better AdjEM.
    result.rows.sort(key=lambda x: (x["logit"], -x["adj_em"], x["team_id"]))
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
