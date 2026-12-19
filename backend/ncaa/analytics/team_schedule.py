"""
A team's remaining schedule with forecasts (GET /api/teams/{slug}/schedule/).

Remaining games are the season's 'scheduled' games; a finished season has none. Each D-I v D-I game is
forecast once, from the home side (neutral: no home edge) with the inputs the nightly forecast log uses
(snapshot_predictions: full-season ratings, the season's HCA, sigma and national ORtg), and the visitor's
chance is 1 minus the home team's, so the two teams' pages always agree.

A non-D-I opponent has no rating, so no forecast: the game counts as a win in the projected record (D-I
teams won 99% of these games in 2023-2027) and is left out of the remaining SOS and the quadrants.
"""

from datetime import datetime, timezone
from math import floor

from django.db.models import Q

from api.matchup_engine import forecast_game_unrounded
from api.resume_utils import get_quadrant
from ncaa.analytics.sos import baseline_win_prob
from ncaa.models import Game, NationalAverages, PipelineConfig, TeamSeasonRatings
from ncaa.seasons import season_completed
from ncaa.utils.d1 import d1_team_ids
from ncaa.utils.game_time import listed_tip

SITE_CODE = {"home": "H", "away": "A", "neutral": "N"}


def forecast_home(home, away, neutral: bool, nat, eff_weights=None) -> dict:
    """forecast_game_unrounded for the home side, with snapshot_predictions' inputs (eff_weights: model 2.1's
    PipelineConfig.forecast_weights(season))."""
    return forecast_game_unrounded(
        adj_o_a=home.adj_o, adj_d_a=home.adj_d, adj_em_a=home.adj_em, tempo_a=home.adj_tempo,
        adj_o_b=away.adj_o, adj_d_b=away.adj_d, adj_em_b=away.adj_em, tempo_b=away.adj_tempo,
        nat_avg_ortg=nat.avg_ortg or 108.0,
        hca_points=nat.hca_points or 1.85,
        sigma=nat.prediction_sigma or 11.08,
        site="neutral" if neutral else "home",
        eff_weights=eff_weights,
    )


def remaining_sos(season_year: int, d1_ids: set, ratings: dict, cfg) -> dict:
    """{team_id: mean baseline win probability over its remaining D-I games}."""
    probs = {}
    games = (Game.objects
             .filter(season_year=season_year, status="scheduled",
                     home_team_id__in=d1_ids, away_team_id__in=d1_ids)
             .values_list("home_team_id", "away_team_id", "neutral_site"))
    for home, away, neutral in games:
        for team, opp, site in ((home, away, "H"), (away, home, "A")):
            if opp in ratings:   # as compute_sos: an opponent without ratings is not counted
                probs.setdefault(team, []).append(
                    baseline_win_prob(ratings[opp].adj_em, "N" if neutral else site, cfg))
    return {team: sum(p) / len(p) for team, p in probs.items()}


def team_schedule(team, season) -> dict:
    cfg = PipelineConfig.get_config()
    nat = NationalAverages.objects.filter(season=season).first()
    ratings = {r.team_id: r for r in TeamSeasonRatings.objects.filter(season=season)}
    d1_ids = d1_team_ids(season)
    mine = ratings.get(team.id)

    games = []
    if not season_completed(season.year):
        games = list(Game.objects
                     .filter(Q(home_team=team) | Q(away_team=team), season_year=season.year, status="scheduled")
                     .select_related("home_team", "away_team"))
    tips = {g.id: listed_tip(g.start_time_utc, g.raw_json) for g in games}
    last = datetime.max.replace(tzinfo=timezone.utc)
    games.sort(key=lambda g: (g.game_date, tips[g.id] or last, g.id))

    rows, d1_wins, d1_losses, n_d1, non_d1, unforecast = [], 0.0, 0.0, 0, 0, 0
    for g in games:
        at_home = g.home_team_id == team.id
        opp = g.away_team if at_home else g.home_team
        site = "neutral" if g.neutral_site else ("home" if at_home else "away")
        opp_d1 = opp.id in d1_ids
        opp_rating = ratings.get(opp.id) if opp_d1 else None
        win_prob = score = None
        if not opp_d1:
            non_d1 += 1
        elif mine and opp_rating and nat:
            home, away = (mine, opp_rating) if at_home else (opp_rating, mine)
            f = forecast_home(home, away, g.neutral_site, nat, cfg.eff_weights(season.year))
            home_prob = round(f["prob_a"], 3)
            win_prob = home_prob if at_home else round(1 - home_prob, 3)
            pts = (f["pts_a"], f["pts_b"]) if at_home else (f["pts_b"], f["pts_a"])
            score = {"team": round(pts[0], 1), "opponent": round(pts[1], 1)}
            n_d1 += 1
            d1_wins += win_prob
            d1_losses += 1 - win_prob
        else:
            unforecast += 1
        rank = opp_rating.rank_adj_em if opp_rating else None
        rows.append({
            "game_id": g.id,
            "date": g.game_date,
            "tip_time_utc": tips[g.id],
            "opponent": {"slug": opp.slug, "name": opp.name, "logo_url": opp.logo_url, "rank": rank, "is_d1": opp_d1},
            "site": site,
            "win_prob": win_prob,
            "projected_score": score,
            "quadrant": get_quadrant(rank, SITE_CODE[site]) if rank else None,
        })

    sos = remaining_sos(season.year, d1_ids, ratings, cfg) if rows else {}
    sos_order = sorted(sos, key=lambda t: (sos[t], t))   # lowest win probability = hardest = rank 1

    summary = {
        "wins": mine.wins if mine else 0,
        "losses": mine.losses if mine else 0,
        "games_remaining": len(rows),
        "d1_games_remaining": n_d1 + unforecast,
        "non_d1_games_remaining": non_d1,
        "d1_expected_wins": d1_wins,
        "d1_expected_losses": d1_losses,
        "projected_wins": None,
        "projected_losses": None,
        "projected_record": None,
        "remaining_sos": sos.get(team.id),
        "remaining_sos_rank": sos_order.index(team.id) + 1 if team.id in sos else None,
        "remaining_sos_teams": len(sos_order),
    }
    if mine and not unforecast:
        wins = mine.wins + d1_wins + non_d1
        losses = mine.losses + d1_losses
        shown = floor(wins + 0.5)   # losses from the total, so the record adds up to the games played
        summary.update(projected_wins=round(wins, 2), projected_losses=round(losses, 2),
                       projected_record=f"{shown}-{mine.wins + mine.losses + len(rows) - shown}")

    return {
        "team": {"slug": team.slug, "name": team.name, "logo_url": team.logo_url,
                 "rank": mine.rank_adj_em if mine else None},
        "season_year": season.year,
        "hca_points": nat.hca_points if nat else None,
        "summary": summary,
        "games": rows,
    }
