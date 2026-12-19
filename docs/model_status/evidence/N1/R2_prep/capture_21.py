# R2-prep dry run capture (read-only): the stored 2027 state and the forecasts the site would show from it.
# Run from backend/:  CAP_OUT=<file.json> python manage.py shell -c "exec(open('<this file>').read())"
# - config, version; 2027 national averages (avg, HCA, sigma);
# - every 2027 full-season rating row (AdjO/AdjD/AdjEM/tempo, rank, WAB, SOR rank, luck);
# - the forecast of every scheduled 2027 D-I game, through snapshot_predictions' inputs (stored ratings, national
#   averages, PipelineConfig.forecast_weights);
# - the matchup API and team_schedule for a few teams (cache off), which must show the same forecast.
import json
import os

from django.test import override_settings
from rest_framework.test import APIClient

from api.matchup_engine import forecast_game_unrounded
from ncaa.analytics.team_schedule import team_schedule
from ncaa.models import Game, NationalAverages, PipelineConfig, Season, Team, TeamSeasonRatings
from ncaa.utils.d1 import d1_q

OUT = os.environ["CAP_OUT"]
cfg = PipelineConfig.get_config()
season = Season.objects.get(year=2027)
na = NationalAverages.objects.get(season=season)
rows = {r.team.slug: {"team_id": r.team_id, "adj_o": r.adj_o, "adj_d": r.adj_d, "adj_em": r.adj_em,
                      "adj_tempo": r.adj_tempo, "rank": r.rank_adj_em, "wab": r.wab, "sor_rank": r.sor_rank,
                      "luck": r.luck, "computed_at": str(r.computed_at) if hasattr(r, "computed_at") else None}
        for r in TeamSeasonRatings.all_objects.filter(d1_q(season, "team"), season=season, is_pre_tournament=False)
        .select_related("team")}
by_id = {v["team_id"]: v for v in rows.values()}
w = PipelineConfig.forecast_weights(2027)
hca, sigma, avg = na.hca_points or 1.85, na.prediction_sigma or 11.08, na.avg_ortg or 108.0
fc = []
for g in (Game.objects.filter(d1_q(season, "home_team"), d1_q(season, "away_team"), season_year=2027,
                              status="scheduled").select_related("home_team", "away_team").order_by("game_date", "id")):
    h, a = by_id.get(g.home_team_id), by_id.get(g.away_team_id)
    if not h or not a:
        continue
    f = forecast_game_unrounded(adj_o_a=h["adj_o"], adj_d_a=h["adj_d"], adj_em_a=h["adj_em"], tempo_a=h["adj_tempo"],
                                adj_o_b=a["adj_o"], adj_d_b=a["adj_d"], adj_em_b=a["adj_em"], tempo_b=a["adj_tempo"],
                                nat_avg_ortg=avg, hca_points=hca, sigma=sigma,
                                site="neutral" if g.neutral_site else "home", eff_weights=w)
    fc.append({"game_id": g.id, "date": str(g.game_date), "home": g.home_team.slug, "away": g.away_team.slug,
               "margin": f["margin"], "total": f["total"], "prob_home": f["prob_a"]})
api = {}
with override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}},
                       ALLOWED_HOSTS=["*"]):
    c = APIClient()
    for x in fc[:3]:
        r = c.get("/api/matchup/", {"season": 2027, "teamA": x["home"], "teamB": x["away"], "site": "home"})
        body = r.json() if r.status_code == 200 else {}
        fcb = body.get("forecast", {})
        api[f"matchup {x['home']}-{x['away']}"] = {"status": r.status_code, "margin": fcb.get("margin"),
                                                    "prob_a": fcb.get("prob_a"), "total": fcb.get("total"),
                                                    "sigma": body.get("prediction_sigma") or fcb.get("sigma")}
    for x in fc[:2]:
        sch = team_schedule(Team.objects.get(slug=x["home"]), season)
        g0 = next((r for r in sch.get("games", sch.get("rows", [])) if r.get("game_id") == x["game_id"]), None)
        api[f"schedule {x['home']}"] = {"win_prob": (g0 or {}).get("win_prob"), "score": (g0 or {}).get("score")}
json.dump({"model_version": cfg.ratings_model_version, "adj_prior_mode": cfg.adj_prior_mode, "model_21": cfg.model_21,
           "weights_2027": w, "weights_2026": PipelineConfig.forecast_weights(2026),
           "natavg_2027": {"avg_ortg": na.avg_ortg, "avg_pace": na.avg_pace, "hca": na.hca_points,
                           "sigma": na.prediction_sigma},
           "ratings": rows, "forecasts": fc, "api": api}, open(OUT, "w"), indent=1, default=str)
print(f"captured {len(rows)} ratings, {len(fc)} forecasts, model {cfg.ratings_model_version} -> {OUT}")
