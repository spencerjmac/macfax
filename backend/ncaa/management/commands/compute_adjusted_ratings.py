"""
Management command: compute_adjusted_ratings
Computes adjusted offensive/defensive ratings using iterative opponent-adjustment

Usage:
    python manage.py compute_adjusted_ratings --season 2026 --iterations 3
    python manage.py compute_adjusted_ratings --season 2024 --as-of 2024-02-17 --out ratings.csv
"""

import csv
import logging
import math
from collections import defaultdict
from datetime import date, time
from django.core.cache import cache

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q, Count, Case, When, IntegerField, F

from ncaa.analytics.ratings_prior import prior_k
from ncaa.models import (
    Season,
    Team,
    Game,
    TeamGameStats,
    TeamSeasonMetrics,
    TeamSeasonRatings,
    NationalAverages,
)
from ncaa.seasons import resolve_season_year
from ncaa.models.games import game_minutes_for, game_site
from ncaa.utils.d1 import d1_q
from ncaa.utils.game_time import late_game_ids, through_q

logger = logging.getLogger(__name__)


def season_records(season_year: int, cutoff=None) -> dict:
    """team_id -> (games, wins) from Game scores: final games with both scores, 0-0 (canceled) excluded,
    game_date <= cutoff when given. Every opponent counts (the displayed record)."""
    qs = Game.objects.filter(season_year=season_year, status="final", home_score__isnull=False,
                             away_score__isnull=False).exclude(home_score=0, away_score=0)
    if cutoff:
        qs = qs.filter(game_date__lte=cutoff)
    out: dict = {}
    for h, a, hs, as_ in qs.values_list("home_team_id", "away_team_id", "home_score", "away_score"):
        for tid, won in ((h, hs > as_), (a, as_ > hs)):
            g, w = out.get(tid, (0, 0))
            out[tid] = (g + 1, w + int(won))
    return out


class Command(BaseCommand):
    help = "Compute adjusted offensive/defensive ratings (iterative)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help="Season year (ending year, e.g., 2026 for 2025-26 season) (default: the season in play)",
        )
        parser.add_argument(
            "--iterations",
            type=int,
            default=None,
            help="Maximum number of iterations (default: from PipelineConfig)",
        )
        parser.add_argument(
            "--convergence",
            type=float,
            default=None,
            help="Convergence threshold for max AdjEM change (default: from PipelineConfig)",
        )
        parser.add_argument(
            "--shrinkage",
            type=float,
            default=None,
            help="Shrinkage constant in possessions (default: from PipelineConfig; auto-adjusts by schedule depth)",
        )
        parser.add_argument(
            "--recency-lambda",
            type=float,
            default=None,
            help="Exponential decay rate for recency weighting (default: from PipelineConfig; set to 0 to disable)",
        )
        parser.add_argument(
            "--no-importance",
            action="store_true",
            default=False,
            help="Disable importance weighting (default: enabled)",
        )
        parser.add_argument(
            '--imp-c',
            type=float,
            default=40.0,
            help='Importance: AdjEM gap where base weight drops to 0.5 (default: 40.0)'
        )
        parser.add_argument(
            '--imp-floor',
            type=float,
            default=0.35,
            help='Importance: minimum importance weight (default: 0.35)'
        )
        parser.add_argument(
            '--close-m',
            type=float,
            default=12.0,
            help='Importance: closeness boost scale in margin/100poss (default: 12.0)'
        )
        parser.add_argument(
            '--boost-max',
            type=float,
            default=1.40,
            help='Importance: maximum closeness boost multiplier (default: 1.40)'
        )
        parser.add_argument(
            '--freeze-iter',
            type=int,
            default=0,
            help='Importance: iteration to freeze weights (default: 0). 0 = adaptive based on season length.'
        )
        parser.add_argument(
            "--update-natavg",
            action="store_true",
            default=False,
            help="Overwrite NationalAverages.avg_ortg with mean of computed AdjO (default: off)",
        )
        parser.add_argument(
            "--pre-tournament",
            action="store_true",
            help="If set, compute ratings using only games on or before Selection Sunday.",
        )
        parser.add_argument(
            "--use-bpr-prior",
            action="store_true",
            default=False,
            help="Anchor early-season shrinkage to team BPR projections (default: disabled)",
        )
        parser.add_argument(
            "--no-bpr-prior",
            action="store_true",
            default=False,
            help="Never use the BPR prior, whatever PipelineConfig.use_bpr_prior says",
        )
        parser.add_argument(
            "--no-write",
            action="store_true",
            default=False,
            help="Solve only: keep the ratings on the command (self.solved, team id -> aor / adr / pace) "
                 "and write nothing. compute_sos uses this for luck (--shrinkage 0 --no-bpr-prior).",
        )
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            metavar="YYYY-MM-DD",
            help="Use only games on or before this date (the --pre-tournament rule with any date). The solve "
                 "starts from raw ORtg / DRtg / Pace over those same games. Implies --no-write.",
        )
        parser.add_argument(
            "--late-games-until",
            type=time.fromisoformat,
            default=None,
            metavar="HH:MM",
            help="With --as-of: also use games dated the next day that tipped before HH:MM US Eastern "
                 "(games without a stored tip time are left out)",
        )
        parser.add_argument(
            "--out",
            default=None,
            metavar="FILE",
            help="Write the solved ratings to this CSV (one row per team). Implies --no-write.",
        )
        parser.add_argument(
            "--game-scores-only",
            action="store_true",
            default=False,
            help="Solve the full season and write only the per-game columns (TeamGameStats.game_adj_o / "
                 "game_adj_d). Stored ratings, rankings and national averages are left as they are.",
        )
        parser.add_argument(
            "--prior-mode",
            choices=("projection", "last_seasons"),
            default=None,
            help="Prior: 'projection' (model 1.0) or 'last_seasons' (V, model 2.0); default: "
                 "PipelineConfig.adj_prior_mode. --no-bpr-prior still means a flat prior with the shrinkage "
                 "schedule, whatever the mode.",
        )
        parser.add_argument(
            "--prior-decay-games",
            type=int,
            default=None,
            help="Games over which BPR prior fades to league average (default: from PipelineConfig)",
        )

    def handle(self, *args, **options):
        from ncaa.models import PipelineConfig

        cfg = PipelineConfig.get_config()

        season_year = resolve_season_year(options["season"])
        max_iterations = options["iterations"] or cfg.adj_ratings_iterations
        convergence_threshold = options["convergence"] or cfg.adj_ratings_convergence
        shrinkage_k = options[
            "shrinkage"
        ]  # None = dynamic (from cfg below), float = fixed override
        recency_lambda = options["recency_lambda"] if options["recency_lambda"] is not None else cfg.recency_lambda
        importance_enabled = False if options["no_importance"] else cfg.importance_enabled
        update_natavg = options["update_natavg"]
        is_pre_tournament = options["pre_tournament"]
        prior_mode = options.get("prior_mode") or cfg.adj_prior_mode
        # Season guard: V (last_seasons) only for seasons >= ADJ_PRIOR_V_FIRST_SEASON; an earlier season is
        # solved exactly as under the projection prior, whatever the mode (config or --prior-mode)
        if (prior_mode == PipelineConfig.ADJ_PRIOR_LAST_SEASONS
                and int(season_year) < PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON):
            self.stdout.write(
                f"Season guard: last_seasons prior applies from {PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON}; "
                f"{season_year} uses the projection prior")
            prior_mode = PipelineConfig.ADJ_PRIOR_PROJECTION
        if options.get("no_bpr_prior"):
            prior_mode = "flat"
        # V (last_seasons) replaces the projection prior
        use_bpr_prior = ((options["use_bpr_prior"] or cfg.use_bpr_prior) and not options.get("no_bpr_prior")
                         and prior_mode != PipelineConfig.ADJ_PRIOR_LAST_SEASONS)
        prior_decay_games = options["prior_decay_games"] if options["prior_decay_games"] is not None else cfg.bpr_prior_decay_games
        as_of = options.get("as_of")
        out_path = options.get("out")
        if as_of and is_pre_tournament:
            self.stderr.write("--as-of and --pre-tournament are exclusive (--as-of <Selection Sunday> is the same cutoff)")
            return
        late_until = options.get("late_games_until")
        if late_until and not as_of:
            self.stderr.write("--late-games-until needs --as-of")
            return
        no_write = bool(options.get("no_write") or as_of or out_path)
        game_scores_only = bool(options.get("game_scores_only"))
        if game_scores_only and (no_write or is_pre_tournament):
            self.stderr.write("--game-scores-only writes the full-season per-game values: it cannot be combined "
                              "with --no-write, --as-of, --out or --pre-tournament")
            return

        # --- Importance weight constants ---
        IMP_C = 40.0          # gap (AdjEM pts) where base weight drops to 0.5
        IMP_FLOOR = 0.35      # minimum importance weight
        FREEZE_ITERATION = options["freeze_iter"]
        CLOSE_M = 12.0        # closeness scale (margin per 100 poss)
        BOOST_MAX = 1.40      # max boost for unexpectedly close mismatches
        
        # Get season
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stderr.write(f"Season {season_year} not found")
            return

        # Get national averages
        try:
            nat_avg = NationalAverages.objects.get(season=season)
        except NationalAverages.DoesNotExist:
            self.stderr.write(
                f"National averages not found. Run compute_national_averages first."
            )
            return

        # Last game date that counts: --as-of, else Selection Sunday for --pre-tournament, else none
        cutoff = as_of or (season.selection_sunday_date if is_pre_tournament else None)
        # --late-games-until: games dated the next day that tipped before that time ET count too
        late_ids = late_game_ids(season_year, as_of, late_until) if late_until else frozenset()

        self.stdout.write(f"\nComputing Adjusted Ratings for {season.display_name}")
        if as_of:
            self.stdout.write(f"As of: {as_of} (games on or before)")
        self.stdout.write(f"National Average ORtg: {nat_avg.avg_ortg:.2f}")
        self.stdout.write(f"National Average Pace: {nat_avg.avg_pace:.2f}")
        self.stdout.write(f"Max Iterations: {max_iterations}")
        self.stdout.write(f"Convergence Threshold: {convergence_threshold}")
        if recency_lambda > 0:
            self.stdout.write(
                f"Recency Lambda: {recency_lambda} (half-life ≈ {math.log(2)/recency_lambda:.0f} days)"
            )
        else:
            self.stdout.write("Recency Weighting: disabled (λ=0)")
        self.stdout.write(
            f"Importance Weighting: {'enabled' if importance_enabled else 'disabled'} "
            f"(IMP_C={IMP_C}, IMP_FLOOR={IMP_FLOOR}, freeze@iter {FREEZE_ITERATION})"
        )

        # Bulk-load BPR projections (one-time query, used inside iteration loop)
        proj_ratings = {}
        if use_bpr_prior:
            from ncaa.models import TeamSeasonProjection
            for r in TeamSeasonProjection.objects.filter(
                projected_season_year=season_year,
                projected_adj_o__isnull=False,
                projected_adj_d__isnull=False,
            ).values("team_id", "projected_adj_o", "projected_adj_d"):
                proj_ratings[r["team_id"]] = {
                    "adj_o": r["projected_adj_o"],
                    "adj_d": r["projected_adj_d"],
                }
            self.stdout.write(
                f"BPR prior: {len(proj_ratings)} teams with projections "
                f"(decay over {prior_decay_games} games)"
            )

        # Get all D1 teams with season metrics
        teams = Team.objects.filter(d1_q(season, ""), season_metrics__season=season, season_metrics__is_pre_tournament=is_pre_tournament)

        if teams.count() == 0:
            self.stderr.write("No teams found with season metrics")
            return

        num_d1_teams = teams.count()

        # Coverage guard: auto-disable BPR prior if projection coverage is too low.
        # Count only D1 teams (not extras in proj_ratings from non-D1 teams).
        if use_bpr_prior and num_d1_teams > 0:
            d1_team_ids = {t.id for t in teams}
            n_covered = len(d1_team_ids & proj_ratings.keys())
            coverage = n_covered / num_d1_teams
            if coverage < cfg.bpr_prior_min_coverage:
                self.stdout.write(
                    f"WARNING: BPR prior disabled — only {n_covered}/{num_d1_teams} "
                    f"D1 teams have projections ({coverage:.1%} < {cfg.bpr_prior_min_coverage:.0%} threshold). "
                    f"Falling back to flat prior."
                )
                use_bpr_prior = False
                proj_ratings = {}
            else:
                self.stdout.write(
                    f"BPR prior coverage: {n_covered}/{num_d1_teams} D1 teams ({coverage:.1%}) ✓"
                )

        # V: last seasons' centred final ratings (o, d, tempo), per-team strength in games, no fade
        last_dev: dict = {}
        v_prior = prior_mode == PipelineConfig.ADJ_PRIOR_LAST_SEASONS
        if v_prior:
            from ncaa.analytics.ratings_prior import last_seasons_deviations
            last_dev = last_seasons_deviations(season_year, [t.id for t in teams], cfg.adj_prior_seasons,
                                               cfg.adj_prior_season_rho)
            self.stdout.write(
                f"Last-seasons prior (model 2.0): {len(last_dev)}/{num_d1_teams} teams with a past season "
                f"(seasons {cfg.adj_prior_seasons}, rho {cfg.adj_prior_season_rho:g}); strength "
                f"max({cfg.adj_prior_floor_games:g}, {cfg.adj_prior_k0_games:g} x max(0, 1 - games/"
                f"{cfg.adj_prior_decay_games:g})) games"
                + (" (fixed --shrinkage overrides the strength)" if shrinkage_k is not None else ""))
        v_fixed_k = shrinkage_k   # --shrinkage given: a fixed k for V too
        # Model 2.1 (on top of V, seasons >= MODEL_21_FIRST_SEASON only): luck-neutral game efficiencies
        luck_on = v_prior and cfg.model_21_applies(season_year)
        if cfg.model_21 and int(season_year) < PipelineConfig.MODEL_21_FIRST_SEASON:
            self.stdout.write(
                f"Season guard: model 2.1 applies from {PipelineConfig.MODEL_21_FIRST_SEASON}; "
                f"{season_year} is solved without the luck-neutral rescoring")

        # Calculate dynamic shrinkage k based on average games played
        # Count team-games (NOT matchups - each game counts twice, once per team)
        team_games_filters = Q(
            game__season_year=season_year,
            game__status="final",
        ) & d1_q(season, "opponent") & d1_q(season, "team")
        if cutoff:
            team_games_filters &= through_q(cutoff, late_ids, "game__")

        team_games_count = TeamGameStats.objects.filter(team_games_filters).count()

        avg_games_played = team_games_count / num_d1_teams if num_d1_teams > 0 else 0
        
        # Dynamic k: starts at 300, decays to floor of 150
        # At 16 games (midseason): k ≈ 200
        # At 21+ games: k = 150 (floor)
        # Clamped between 150 and 300 for safety
        if shrinkage_k is None:  # dynamic schedule using PipelineConfig bounds
            shrinkage_k = min(
                cfg.adj_ratings_shrinkage_ceiling,
                max(
                    cfg.adj_ratings_shrinkage_floor,
                    cfg.adj_ratings_shrinkage_ceiling
                    - (avg_games_played * cfg.adj_ratings_shrinkage_decay),
                ),
            )
            self.stdout.write(
                f"Dynamic Shrinkage: k={shrinkage_k:.1f} (avg {avg_games_played:.1f} games/team)"
            )
        else:
            self.stdout.write(
                f"Fixed Shrinkage: k={shrinkage_k:.1f} possessions (user override)"
            )

        if FREEZE_ITERATION <= 0:
            # Adaptive freeze based on avg games played
            # Midseason (15 games) -> freeze at 7. End of season (35 games) -> freeze at 17.
            FREEZE_ITERATION = max(4, min(20, int(avg_games_played / 2.0)))
            self.stdout.write(f"Adaptive Freeze Iteration: {FREEZE_ITERATION} (based on {avg_games_played:.1f} avg games)")
        else:
            self.stdout.write(f"Fixed Freeze Iteration: {FREEZE_ITERATION}")

        self.stdout.write("=" * 60)
        self.stdout.write(f"Processing {num_d1_teams} teams...")

        # --- Recency weighting precomputation (done once, outside iterations) ---
        game_time_weights = {}
        team_time_scale = {}

        if recency_lambda > 0:
            # Use the last game date in the season as the "today" reference so that
            # recency weighting is calibrated within the season (not from wall-clock
            # today, which would give ~zero weight to all games in historical seasons).
            last_game_qs = Game.objects.filter(season_year=season_year, status="final")
            if cutoff:
                last_game_qs = last_game_qs.filter(through_q(cutoff, late_ids))

            last_game = (
                last_game_qs
                .order_by("-game_date")
                .values("game_date")
                .first()
            )
            today = last_game["game_date"] if last_game else date.today()
            if cutoff:
                today = min(today, cutoff)     # a late game (dated cutoff + 1) counts as played on the cutoff

            game_qs = Game.objects.filter(season_year=season_year, status="final")
            if cutoff:
                game_qs = game_qs.filter(through_q(cutoff, late_ids))

            # Exponential decay weight per game
            for g in game_qs.values("id", "game_date"):
                days_ago = max(0, (today - g["game_date"]).days)
                game_time_weights[g["id"]] = math.exp(-recency_lambda * days_ago)
            self.stdout.write(
                f"\nPre-computed recency weights for {len(game_time_weights)} games"
            )

            # Per-team rescale factor: keeps sum(poss * w_time * scale) == sum(poss)
            # so shrinkage denominator stays calibrated to real possessions.
            sum_poss: defaultdict = defaultdict(float)
            sum_poss_w: defaultdict = defaultdict(float)
            tgs_qs = TeamGameStats.objects.filter(
                d1_q(season, "team"),
                d1_q(season, "opponent"),
                game__season_year=season_year,
                game__status="final",
            )
            if cutoff:
                tgs_qs = tgs_qs.filter(through_q(cutoff, late_ids, "game__"))

            for row in tgs_qs.values("team_id", "game_id", "fga", "oreb", "tov", "fta"):
                poss = row["fga"] - row["oreb"] + row["tov"] + 0.44 * (row["fta"] or 0)
                w = game_time_weights.get(row["game_id"], 1.0)
                sum_poss[row["team_id"]] += poss
                sum_poss_w[row["team_id"]] += poss * w

            for tid, total_poss in sum_poss.items():
                denom = sum_poss_w[tid]
                scale = (total_poss / denom) if denom > 0 else 1.0
                team_time_scale[tid] = max(0.80, min(1.25, scale))
            self.stdout.write(
                f"Computed recency rescale factors for {len(team_time_scale)} teams"
            )
        else:
            self.stdout.write(
                "\nRecency weighting disabled — using uniform game weights"
            )
        # -----------------------------------------------------------------------

        # ── Bulk-load all game data before the iteration loop ─────────────────
        # Prevents up to 75 × 365 ≈ 27,000 DB round-trips inside the loop.
        # All iteration math reads from these in-memory dicts — zero DB queries inside the loop.
        self.stdout.write("\nPre-loading game data into memory...")
        _tgs_filter = dict(
            game__season_year=season_year,
            game__status="final",
        )
        _tgs_d1 = d1_q(season, "team") & d1_q(season, "opponent")
        if cutoff:
            _tgs_d1 &= through_q(cutoff, late_ids, "game__")

        # Fixed sort order: every per-team sum below runs in this row order, and float addition is not
        # associative. Without it prod's parallel plan returned the rows in a different order on each run
        # and a repeated solve differed at about 1e-13.
        _all_tgs_rows = list(
            TeamGameStats.objects.filter(_tgs_d1, **_tgs_filter).order_by("game_id", "team_id").values(
                "team_id", "opponent_id", "game_id",
                "fga", "oreb", "tov", "fta", "pts", "ftm", "fg3m", "fg3a",
                "home_away", "minutes", "game__period_count", "game__went_to_ot",
                "game__neutral_site", "game__elevation",
                "opponent__elevation",
            )
        )

        # (game_id, team_id) → row  — for opponent stat lookups
        _stats_lookup: dict = {(r["game_id"], r["team_id"]): r for r in _all_tgs_rows}

        # team_id → list[row]  — for per-team game iteration
        _by_team: dict = defaultdict(list)
        for _r in _all_tgs_rows:
            _by_team[_r["team_id"]].append(_r)

        # elevation per entity — merged from team objects + preloaded opponent__elevation
        _team_elevation: dict = {t.id: (t.elevation or 0) for t in teams}
        for _r in _all_tgs_rows:
            oid = _r["opponent_id"]
            if oid not in _team_elevation:
                _team_elevation[oid] = _r["opponent__elevation"] or 0

        self.stdout.write(
            f"Loaded {len(_all_tgs_rows)} team-game rows across {len(_by_team)} teams"
        )

        # Model 2.1: each row's points rescored before the solve (ncaa.analytics.luck_neutral)
        luck_d: dict = {}
        self.luck = None
        if luck_on:
            from ncaa.analytics.luck_neutral import luck_deltas, prior_season_k
            k_ft, k_3 = prior_season_k(season_year)
            luck_d = luck_deltas(_all_tgs_rows, _stats_lookup, [t.id for t in teams], PipelineConfig.LUCK_R,
                                 k_ft, k_3)
            self.luck = (PipelineConfig.LUCK_R, k_ft, k_3)
            self.stdout.write(
                f"Luck-neutral efficiencies (model 2.1): FT at the shooter's FT%, threes pulled {PipelineConfig.LUCK_R:g} "
                f"toward its 3P%; k_FT {k_ft:.1f}, k_3 {k_3:.1f} (from {int(season_year) - 1})")
        # -----------------------------------------------------------------------

        # Initialize ratings dictionary {team_id: {'aor': float, 'adr': float, 'pace': float}}
        ratings = {}

        # Step 1: Initialize with raw ORtg/DRtg/Pace
        self.stdout.write("\n[1/1] Initializing with raw ratings...")
        if as_of:
            # Stored TeamSeasonMetrics cover the full season or Selection Sunday only, so --as-of starts from
            # raw ratings over the loaded games, computed as compute_team_metrics does
            raw = self._raw_ratings(_all_tgs_rows, _stats_lookup)
            for team in teams:
                ratings[team.id] = raw.get(
                    team.id, {"aor": nat_avg.avg_ortg, "adr": nat_avg.avg_ortg, "pace": nat_avg.avg_pace})
        else:
            for team in teams:
                metrics = TeamSeasonMetrics.all_objects.get(team=team, season=season, is_pre_tournament=is_pre_tournament)
                ratings[team.id] = {
                    "aor": metrics.ortg,
                    "adr": metrics.drtg,
                    "pace": metrics.pace,
                }

        # Importance weight storage
        frozen_importance_weights: dict = {}  # locked after FREEZE_ITERATION
        current_importance_weights: dict = {}  # accumulated during early iterations
        team_imp_scale: dict = (
            {}
        )  # per-team rescale so Σ(poss*w_time*w_imp) ≈ Σ(poss*w_time)

        # Step 2: Iterate until convergence
        converged = False
        iteration = 0
        game_values: dict = {}
        team_terms: dict = {}

        for iteration in range(1, max_iterations + 1):
            self.stdout.write(f"\n[Iteration {iteration}]")

            new_ratings = {}
            # This iteration's per-game values and each team's shrinkage term; the last iteration's are kept
            # (self.game_values / self.team_terms) and are what --game-scores-only and the full write store
            game_values = {}
            team_terms = {}
            max_aem_change = 0.0
            prior_only = []   # teams with box rows but no valid rating game this iteration

            for team in teams:
                team_id = team.id
                team_elev = _team_elevation.get(team_id, 0)

                sum_weighted_aor = 0.0
                sum_weighted_adr = 0.0
                sum_weighted_pace = 0.0
                sum_weights = 0.0
                n_valid_games = 0

                for row in _by_team.get(team_id, []):
                    opp_id = row["opponent_id"]
                    if opp_id not in ratings:
                        continue

                    opp_aor = ratings[opp_id]["aor"]
                    opp_adr = ratings[opp_id]["adr"]
                    opp_pace = ratings[opp_id]["pace"]

                    poss_g = (
                        (row["fga"] or 0)
                        - (row["oreb"] or 0)
                        + (row["tov"] or 0)
                        + 0.44 * (row["fta"] or 0)
                    )
                    if poss_g <= 0:
                        continue

                    opp_row = _stats_lookup.get((row["game_id"], opp_id))
                    if not opp_row:
                        continue

                    n_valid_games += 1
                    if luck_on:
                        d_own, d_opp = luck_d[(row["game_id"], team_id)]
                        raw_oe_g = 100 * (row["pts"] + d_own) / poss_g
                        raw_de_g = 100 * (opp_row["pts"] + d_opp) / poss_g
                    else:
                        raw_oe_g = 100 * row["pts"] / poss_g
                        raw_de_g = 100 * opp_row["pts"] / poss_g
                    # Overtime games last longer: 40 + 5 per OT period (TGS.minutes is not stored)
                    minutes = row["minutes"] or game_minutes_for(row["game__period_count"], row["game__went_to_ot"])
                    raw_pace_g = 40 * poss_g / minutes

                    # Site factors (inlined: avoids property call overhead). game_site: a game with the
                    # neutral flag is neutral even when its rows say H/A (NCAA-sourced 2026+ games)
                    site = game_site(row["home_away"], row["game__neutral_site"])
                    if site == "home":
                        off_site_factor, def_site_factor = 0.9862, 1.0140
                    elif site == "away":
                        off_site_factor, def_site_factor = 1.0140, 0.9862
                    else:
                        off_site_factor, def_site_factor = 1.0, 1.0

                    # Elevation penalty: +0.2 margin/100poss per 1,000 ft for away team
                    if not row["game__neutral_site"]:
                        game_elev = row["game__elevation"] or 0
                        opp_elev = _team_elevation.get(opp_id, 0)
                        elev_diff_team = max(0, game_elev - team_elev) / 1000.0
                        elev_diff_opp = max(0, game_elev - opp_elev) / 1000.0
                        if elev_diff_team > 0:
                            off_site_factor += 0.001 * elev_diff_team
                            def_site_factor -= 0.001 * elev_diff_team
                        if elev_diff_opp > 0:
                            off_site_factor -= 0.001 * elev_diff_opp
                            def_site_factor += 0.001 * elev_diff_opp

                    aor_g = (
                        raw_oe_g * (nat_avg.avg_ortg / opp_adr) * off_site_factor
                        if opp_adr > 0 else raw_oe_g
                    )
                    adr_g = (
                        raw_de_g * (nat_avg.avg_ortg / opp_aor) * def_site_factor
                        if opp_aor > 0 else raw_de_g
                    )
                    pace_g = (
                        raw_pace_g * (nat_avg.avg_pace / opp_pace)
                        if opp_pace > 0 else raw_pace_g
                    )

                    w_time = (
                        game_time_weights.get(row["game_id"], 1.0)
                        * team_time_scale.get(team_id, 1.0)
                        if recency_lambda > 0 else 1.0
                    )

                    imp_key = (team_id, row["game_id"])
                    if not importance_enabled:
                        w_imp = 1.0
                    elif iteration <= FREEZE_ITERATION:
                        team_aem = (
                            ratings[team_id]["aor"] - ratings[team_id]["adr"]
                            if team_id in ratings else 0.0
                        )
                        opp_aem = opp_aor - opp_adr
                        gap = abs(team_aem - opp_aem)
                        base = max(IMP_FLOOR, 1.0 / (1.0 + (gap / IMP_C) ** 2))
                        obs_margin_100 = aor_g - adr_g
                        exp_margin_100 = team_aem - opp_aem
                        closer_than_expected = max(0.0, abs(exp_margin_100) - abs(obs_margin_100))
                        closeness_factor = 1.0 - math.exp(-closer_than_expected / CLOSE_M)
                        boost = 1.0 + (BOOST_MAX - 1.0) * closeness_factor
                        w_imp = min(1.0, base * boost)
                        current_importance_weights[imp_key] = w_imp
                    else:
                        w_imp = frozen_importance_weights.get(imp_key, 1.0)

                    weight = poss_g * w_time * w_imp * team_imp_scale.get(team_id, 1.0)
                    game_values[(team_id, row["game_id"])] = (aor_g, adr_g, weight)
                    sum_weighted_aor += weight * aor_g
                    sum_weighted_adr += weight * adr_g
                    sum_weighted_pace += weight * pace_g
                    sum_weights += weight

                prior_pace = nat_avg.avg_pace
                team_k = shrinkage_k
                # BPR prior blend: alpha=1 at 0 games (full projection), 0 at decay_games (flat)
                if v_prior:
                    dev = last_dev.get(team_id)
                    prior_off = nat_avg.avg_ortg + (dev[0] if dev else 0.0)
                    prior_def = nat_avg.avg_ortg + (dev[1] if dev else 0.0)
                    prior_pace = nat_avg.avg_pace + (dev[2] if dev else 0.0)
                    team_k = v_fixed_k if v_fixed_k is not None else prior_k(
                        nat_avg.avg_pace, n_valid_games, cfg.adj_prior_k0_games, cfg.adj_prior_decay_games,
                        cfg.adj_prior_floor_games)
                elif use_bpr_prior and team_id in proj_ratings:
                    alpha = max(0.0, 1.0 - n_valid_games / prior_decay_games)
                    proj = proj_ratings[team_id]
                    prior_off = alpha * proj["adj_o"] + (1 - alpha) * nat_avg.avg_ortg
                    prior_def = alpha * proj["adj_d"] + (1 - alpha) * nat_avg.avg_ortg
                else:
                    prior_off = nat_avg.avg_ortg
                    prior_def = nat_avg.avg_ortg

                if sum_weights > 0:
                    aor_season = (sum_weighted_aor + team_k * prior_off) / (
                        sum_weights + team_k
                    )
                    adr_season = (sum_weighted_adr + team_k * prior_def) / (
                        sum_weights + team_k
                    )
                    pace_season = (sum_weighted_pace + team_k * prior_pace) / (
                        sum_weights + team_k
                    )
                else:
                    aor_season = prior_off
                    adr_season = prior_def
                    pace_season = prior_pace
                    if _by_team.get(team_id):
                        prior_only.append(team_id)

                team_terms[team_id] = (sum_weights, team_k, prior_off, prior_def)
                new_ratings[team_id] = {
                    "aor": aor_season,
                    "adr": adr_season,
                    "pace": pace_season,
                }

                if team_id in ratings:
                    old_aem = ratings[team_id]["aor"] - ratings[team_id]["adr"]
                    new_aem = aor_season - adr_season
                    aem_change = abs(new_aem - old_aem)
                    max_aem_change = max(max_aem_change, aem_change)

            # Freeze importance weights after FREEZE_ITERATION
            if importance_enabled and iteration == FREEZE_ITERATION:
                frozen_importance_weights = dict(current_importance_weights)
                self.stdout.write(
                    f"  ✓ Importance weights frozen ({len(frozen_importance_weights)} team-game entries)"
                )

                # Compute per-team importance rescale so Σ(poss*w_time*w_imp*scale) == Σ(poss*w_time)
                # This prevents w_imp < 1 from silently tightening the Bayesian prior.
                # Note: poss_team is a @property, so we recompute from box score fields.
                sum_base: defaultdict = defaultdict(float)
                sum_weighted_imp: defaultdict = defaultdict(float)

                for row in _all_tgs_rows:
                    tid = row["team_id"]
                    gid = row["game_id"]
                    poss = (
                        row["fga"]
                        - row["oreb"]
                        + row["tov"]
                        + 0.44 * (row["fta"] or 0)
                    )
                    if poss <= 0:
                        continue
                    w_t = (
                        (
                            game_time_weights.get(gid, 1.0)
                            * team_time_scale.get(tid, 1.0)
                        )
                        if recency_lambda > 0
                        else 1.0
                    )
                    w_i = frozen_importance_weights.get((tid, gid), 1.0)
                    base = poss * w_t
                    sum_base[tid] += base
                    sum_weighted_imp[tid] += base * w_i

                for tid, base_total in sum_base.items():
                    denom = sum_weighted_imp[tid]
                    scale = (base_total / denom) if denom > 0 else 1.0
                    team_imp_scale[tid] = max(0.85, min(1.30, scale))
                self.stdout.write(
                    f"  ✓ Importance rescale computed for {len(team_imp_scale)} teams"
                )

                # Diagnostics
                import statistics as _stats

                wvals = list(frozen_importance_weights.values())
                floor_hits = sum(1 for w in wvals if w <= IMP_FLOOR + 1e-9)
                self.stdout.write(
                    f"  Importance stats: mean={_stats.fmean(wvals):.4f}, "
                    f"median={_stats.median(wvals):.4f}, "
                    f"floor_hit_rate={floor_hits/len(wvals):.4f}"
                )

            # Check for convergence
            self.stdout.write(f"  Max AdjEM change: {max_aem_change:.4f}")

            if max_aem_change < convergence_threshold:
                self.stdout.write(f"  ✓ Converged! (change < {convergence_threshold})")
                converged = True
                # Update ratings one last time before breaking
                ratings = new_ratings
                break

            # Update ratings for next iteration
            ratings = new_ratings

        # A team with box rows but no valid rating game gets the prior (league average without a BPR
        # projection). That is how Georgia 2005-08 came out at adj_em 0 (its opponents' rows pointed at a
        # non-D1 team): name every such team-season.
        fallback_names = sorted(t.name for t in teams if t.id in set(prior_only))
        for name in fallback_names:
            msg = (f"{name} {season_year}{' pre' if is_pre_tournament else ''}: has box rows but no valid rating "
                   f"game; rating fell back to the prior")
            logger.warning(msg)
            self.stdout.write(self.style.WARNING(f"  ⚠ {msg}"))

        # Report convergence status
        if converged:
            self.stdout.write(f"\n✓ Converged after {iteration} iterations")
        else:
            self.stdout.write(
                f"\n⚠ Did not converge after {max_iterations} iterations (max change: {max_aem_change:.4f})"
            )

        self.stdout.write(f"Teams with box rows that fell back to the prior: {len(fallback_names)}")

        # --no-write (or --as-of / --out): hand the solved ratings to the caller, write nothing to the DB
        self.solved = {tid: dict(r) for tid, r in ratings.items()}
        self.use_bpr_prior = use_bpr_prior
        self.prior_mode = "last_seasons" if v_prior else ("projection" if use_bpr_prior else "flat")
        # (team_id, game_id) -> (game_adj_o, game_adj_d, solver weight) and team_id -> (sum of weights, k,
        # prior off, prior def), from the final iteration: (Σ w·o + k·prior_off) / (Σ w + k) is the team's AdjO
        self.game_values = game_values
        self.team_terms = team_terms
        if out_path:
            self._write_csv(out_path, season_year, cutoff, use_bpr_prior, teams, ratings)
            self.stdout.write(f"Wrote {len(ratings)} teams to {out_path}")
        if no_write:
            self.stdout.write("--no-write: ratings kept on the command, nothing saved")
            return
        if game_scores_only:
            self._write_game_scores(season_year, game_values)
            self.stdout.write("--game-scores-only: stored ratings, rankings and national averages untouched")
            return

        # Capture current DB ratings for comparison before overwriting
        old_ratings_db = {
            r.team_id: {
                "adj_em": r.adj_em,
                "adj_o": r.adj_o,
                "adj_d": r.adj_d,
                "name": r.team.name,
            }
            for r in TeamSeasonRatings.all_objects.filter(
                d1_q(season, "team"), season=season, is_pre_tournament=is_pre_tournament
            ).select_related("team")
        }

        # Step 3: Save to database
        self.stdout.write(f"\n[3/3] Saving to database...")

        created = 0
        updated = 0

        # Record = ALL games (D1 + non-D1), decided from Game scores so a game counts whether or not its box
        # rows exist (a win over an opponent with no box row used to count as a loss). Efficiency above still
        # needs box rows.
        record = season_records(season_year, season.selection_sunday_date if is_pre_tournament else None)

        with transaction.atomic():
            for team in teams:
                if team.id not in ratings:
                    continue

                metrics = TeamSeasonMetrics.all_objects.get(team=team, season=season, is_pre_tournament=is_pre_tournament)

                total_games, total_wins = record.get(team.id, (0, 0))
                total_losses = total_games - total_wins

                # D1 games count (from metrics which filters to D1 only)
                d1_games_count = metrics.games

                aor = ratings[team.id]["aor"]
                adr = ratings[team.id]["adr"]
                aem = aor - adr
                adj_pace = ratings[team.id]["pace"]

                rating_obj, is_created = TeamSeasonRatings.all_objects.update_or_create(
                    team=team,
                    season=season,
                    is_pre_tournament=is_pre_tournament,
                    defaults={
                        "adj_o": round(aor, 4),
                        "adj_d": round(adr, 4),
                        "adj_em": round(aem, 4),
                        "adj_tempo": round(adj_pace, 4),
                        "games_played": total_games,  # All games for record
                        "wins": total_wins,
                        "losses": total_losses,
                        "d1_games_played": d1_games_count,  # D1 games only
                        "total_possessions": metrics.total_possessions,
                    },
                )

                if is_created:
                    created += 1
                else:
                    updated += 1

        # Per-game values only from the full-season solve: a pre-tournament run would overwrite the games
        # before Selection Sunday with snapshot values
        if not is_pre_tournament:
            self._write_game_scores(season_year, game_values)

        # Compute rankings — only among D1 teams so non-D1 stale records don't skew numbers
        self.stdout.write(f"Computing rankings...")
        d1_ratings_qs = TeamSeasonRatings.all_objects.filter(
            d1_q(season, "team"), season=season, is_pre_tournament=is_pre_tournament
        )

        all_ratings = d1_ratings_qs.order_by("-adj_em")
        for rank, rating in enumerate(all_ratings, start=1):
            rating.rank_adj_em = rank
            rating.save(update_fields=["rank_adj_em"])

        all_ratings = d1_ratings_qs.order_by("-adj_o")
        for rank, rating in enumerate(all_ratings, start=1):
            rating.rank_adj_o = rank
            rating.save(update_fields=["rank_adj_o"])

        all_ratings = d1_ratings_qs.order_by("adj_d")
        for rank, rating in enumerate(all_ratings, start=1):
            rating.rank_adj_d = rank
            rating.save(update_fields=["rank_adj_d"])

        # Update nat_avg.avg_ortg to match actual average of D1 adjusted ratings
        # Only runs when --update-natavg is passed to prevent run-to-run drift.
        if update_natavg:
            self.stdout.write(f"Updating national average offensive rating...")
            from django.db.models import Avg

            old_avg_ortg = nat_avg.avg_ortg
            actual_avg_adj_o = d1_ratings_qs.aggregate(Avg("adj_o"))["adj_o__avg"]

            if actual_avg_adj_o:
                nat_avg.avg_ortg = round(actual_avg_adj_o, 4)
                nat_avg.save(update_fields=["avg_ortg"])
                self.stdout.write(
                    f"  Updated avg_ortg: {old_avg_ortg:.4f} → {nat_avg.avg_ortg:.4f} "
                    f"(Δ {abs(nat_avg.avg_ortg - old_avg_ortg):.4f})"
                )
        else:
            self.stdout.write(
                "National average ortg unchanged (pass --update-natavg to update)"
            )

        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("SUMMARY")
        self.stdout.write("=" * 60)
        self.stdout.write(f"Created:  {created}")
        self.stdout.write(f"Updated:  {updated}")
        self.stdout.write("=" * 60)

        # Show top 10
        self.stdout.write("\nTop 10 Teams by Adjusted Net Rating:")
        self.stdout.write("=" * 60)
        top_10 = d1_ratings_qs.order_by("-adj_em")[:10]
        for i, rating in enumerate(top_10, start=1):
            self.stdout.write(
                f"{i:2}. {rating.team.name:30} AOR={rating.adj_o:6.2f} ADR={rating.adj_d:6.2f} "
                f"Net={rating.adj_em:+6.2f} Pace={rating.adj_tempo:5.1f}"
            )
        self.stdout.write("=" * 60)

        # Comparison vs previous DB ratings
        if old_ratings_db:
            self.stdout.write("\nBiggest Movers vs Previous Ratings (AdjEM):")
            self.stdout.write("=" * 60)
            movers = []
            for r in d1_ratings_qs.select_related("team"):
                if r.team_id not in old_ratings_db:
                    continue
                old_em = old_ratings_db[r.team_id]["adj_em"]
                delta = r.adj_em - old_em
                movers.append((r.team.name, old_em, r.adj_em, delta))
            movers.sort(key=lambda x: abs(x[3]), reverse=True)
            self.stdout.write(f"{'Team':30} {'Old':>8} {'New':>8} {'Δ':>7}")
            self.stdout.write("-" * 60)
            for name, old_em, new_em, delta in movers[:20]:
                sign = "+" if delta >= 0 else ""
                self.stdout.write(
                    f"{name:30} {old_em:>8.2f} {new_em:>8.2f} {sign}{delta:>6.2f}"
                )
            self.stdout.write("=" * 60)

    def _write_game_scores(self, season_year: int, game_values: dict) -> None:
        """Store the final iteration's per-game values on every TeamGameStats row of the season; a row the
        solve skipped (non-D1 opponent, no box score, not final) gets null. Writes only rows whose values
        change, and touches no other column."""
        changed = []
        n_set = n_cleared = 0
        rows = TeamGameStats.objects.filter(game__season_year=season_year).only(
            "id", "team_id", "game_id", "game_adj_o", "game_adj_d")
        for tgs in rows.iterator(chunk_size=5000):
            vals = game_values.get((tgs.team_id, tgs.game_id))
            o, d = (vals[0], vals[1]) if vals else (None, None)
            if vals:
                n_set += 1
            elif tgs.game_adj_o is not None or tgs.game_adj_d is not None:
                n_cleared += 1
            if tgs.game_adj_o != o or tgs.game_adj_d != d:
                tgs.game_adj_o, tgs.game_adj_d = o, d
                changed.append(tgs)
        with transaction.atomic():
            TeamGameStats.objects.bulk_update(changed, ["game_adj_o", "game_adj_d"], batch_size=2000)
        self.stdout.write(f"Game scores: {n_set} team-games set, {n_cleared} cleared, {len(changed)} rows written")

    @staticmethod
    def _raw_ratings(rows, stats_lookup) -> dict:
        """team_id -> raw aor / adr / pace over games where both teams have a box (fga > 0), as
        compute_team_metrics computes ortg / drtg / pace: game possessions are the mean of both teams'."""
        tot = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])  # pts, pts allowed, possessions, minutes
        for r in rows:
            opp = stats_lookup.get((r["game_id"], r["opponent_id"]))
            if not opp or not r["fga"] or not opp["fga"]:
                continue
            poss_t = r["fga"] - r["oreb"] + r["tov"] + 0.44 * (r["fta"] or 0)
            poss_o = opp["fga"] - opp["oreb"] + opp["tov"] + 0.44 * (opp["fta"] or 0)
            poss = (poss_t + poss_o) / 2
            t = tot[r["team_id"]]
            t[0] += r["pts"]
            t[1] += opp["pts"]
            t[2] += poss
            t[3] += r["minutes"] or game_minutes_for(r["game__period_count"], r["game__went_to_ot"])
        return {
            tid: {"aor": 100 * pts / poss, "adr": 100 * allowed / poss, "pace": 40 * poss / mins}
            for tid, (pts, allowed, poss, mins) in tot.items() if poss > 0 and mins > 0
        }

    @staticmethod
    def _write_csv(path, season_year, cutoff, use_bpr_prior, teams, ratings) -> None:
        slugs = {t.id: t.slug for t in teams}
        ranked = sorted(ratings, key=lambda tid: ratings[tid]["aor"] - ratings[tid]["adr"], reverse=True)
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["season", "as_of", "use_bpr_prior", "team_id", "team_slug", "adj_o", "adj_d", "adj_em",
                        "adj_tempo", "rank_adj_em"])
            for rank, tid in enumerate(ranked, start=1):
                r = ratings[tid]
                w.writerow([season_year, cutoff or "", int(use_bpr_prior), tid, slugs.get(tid, ""),
                            round(r["aor"], 4), round(r["adr"], 4), round(r["aor"] - r["adr"], 4),
                            round(r["pace"], 4), rank])
