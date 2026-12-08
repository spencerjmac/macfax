"""GET /api/teams/{slug}/schedule/: remaining games, forecasts, projected record and remaining SOS."""

from datetime import date, datetime, timezone
from io import StringIO
from unittest import mock

from django.core.management import call_command

from api.matchup_engine import forecast_game
from api.tests.base import IsolatedCacheTestCase
from ncaa.analytics.team_schedule import remaining_sos
from ncaa.models import (
    Game, NationalAverages, PipelineConfig, Season, Team, TeamGameStats, TeamSeasonRatings,
)
from validation.models import PredictionSnapshot

YEAR = 2099   # never "completed"


class TeamScheduleTests(IsolatedCacheTestCase):
    def setUp(self):
        super().setUp()
        self.season = Season.objects.create(year=YEAR, display_name="2098-99", is_current=True)
        NationalAverages.objects.create(
            season=self.season, avg_ortg=108.0, avg_pace=69.0, avg_efg=50.0, avg_tov=17.0, avg_orb=29.0,
            avg_ftr=33.0, total_possessions=1000, total_games=10, hca_points=4.19, prediction_sigma=10.8,
        )
        self.teams, self.ratings = {}, {}
        # slug: (adj_o, adj_d, tempo, rank, wins, losses)
        for slug, (o, d, tempo, rank, w, l) in {
            "aaa": (118.0, 100.0, 70.0, 20, 8, 1),
            "bbb": (112.0, 104.0, 68.0, 60, 6, 3),
            "ccc": (101.0, 110.0, 66.0, 250, 2, 7),
        }.items():
            team = self.teams[slug] = Team.objects.create(slug=slug, name=slug.upper(), is_d1=True)
            self.ratings[slug] = TeamSeasonRatings.objects.create(
                team=team, season=self.season, adj_o=o, adj_d=d, adj_em=o - d, adj_tempo=tempo,
                rank_adj_em=rank, wins=w, losses=l, games_played=w + l,
            )
        self.teams["xxx"] = Team.objects.create(slug="xxx", name="Tiny College", is_d1=False)
        self.n = 0

    def game(self, home, away, day, status="scheduled", neutral=False, tip=None, scores=(None, None)):
        self.n += 1
        return Game.objects.create(
            source_game_id=f"g{self.n}", season_year=YEAR, game_date=day, home_team=self.teams[home],
            away_team=self.teams[away], status=status, neutral_site=neutral, start_time_utc=tip,
            home_score=scores[0], away_score=scores[1],
        )

    def full_slate(self):
        tip = datetime(YEAR - 1, 12, 10, 3, 0, tzinfo=timezone.utc)
        self.game("aaa", "bbb", date(YEAR - 1, 12, 9), tip=tip)
        self.game("ccc", "aaa", date(YEAR - 1, 12, 20))
        self.game("bbb", "aaa", date(YEAR, 1, 5), neutral=True)
        self.game("aaa", "xxx", date(YEAR - 1, 12, 15))
        self.game("bbb", "ccc", date(YEAR, 1, 8))
        self.game("aaa", "ccc", date(YEAR - 1, 11, 1), status="final", scores=(80, 60))
        self.game("aaa", "ccc", date(YEAR - 1, 11, 2), status="canceled")

    def get(self, slug, **params):
        response = self.client.get(f"/api/teams/{slug}/schedule/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_remaining_games_in_date_order_with_site_rank_and_quadrant(self):
        self.full_slate()
        games = self.get("aaa", season=YEAR)["games"]
        self.assertEqual([(g["date"][5:], g["opponent"]["slug"], g["site"]) for g in games],
                         [("12-09", "bbb", "home"), ("12-15", "xxx", "home"),
                          ("12-20", "ccc", "away"), ("01-05", "bbb", "neutral")])
        self.assertEqual([g["opponent"]["rank"] for g in games], [60, None, 250, 60])
        self.assertEqual([g["quadrant"] for g in games], ["Q2", None, "Q4", "Q2"])
        self.assertEqual(games[0]["tip_time_utc"], f"{YEAR - 1}-12-10T03:00:00Z")
        self.assertIsNone(games[2]["tip_time_utc"])

    def test_forecast_is_forecast_game_and_matches_the_forecast_log(self):
        self.full_slate()
        first = self.get("aaa", season=YEAR)["games"][0]
        a, b = self.ratings["aaa"], self.ratings["bbb"]
        f = forecast_game(adj_o_a=a.adj_o, adj_d_a=a.adj_d, adj_em_a=a.adj_em, tempo_a=a.adj_tempo,
                          adj_o_b=b.adj_o, adj_d_b=b.adj_d, adj_em_b=b.adj_em, tempo_b=b.adj_tempo,
                          nat_avg_ortg=108.0, hca_points=4.19, sigma=10.8, site="home")
        self.assertEqual(first["win_prob"], f["prob_a"])
        self.assertEqual(first["projected_score"], {"team": f["pts_a"], "opponent": f["pts_b"]})
        call_command("snapshot_predictions", season=YEAR, date=f"{YEAR - 1}-12-09", stdout=StringIO())
        snap = PredictionSnapshot.objects.get(game_id=first["game_id"])
        self.assertEqual((first["win_prob"], first["projected_score"]["team"]),
                         (snap.home_win_probability, snap.projected_home_score))

    def test_both_teams_see_the_same_game_from_their_side(self):
        self.full_slate()
        pages = {slug: {g["game_id"]: g for g in self.get(slug, season=YEAR)["games"]} for slug in ("aaa", "bbb", "ccc")}
        shared = 0
        for slug, games in pages.items():
            for game_id, g in games.items():
                opp = g["opponent"]["slug"]
                if opp == "xxx":
                    continue
                other = pages[opp][game_id]
                self.assertAlmostEqual(g["win_prob"], 1 - other["win_prob"], places=9)
                self.assertEqual(g["projected_score"]["team"], other["projected_score"]["opponent"])
                shared += 1
        self.assertEqual(shared, 8)   # four D-I games, each on two pages

    def test_closure_projected_wins_equal_losses_over_d1_games(self):
        self.full_slate()
        summaries = [self.get(slug, season=YEAR)["summary"] for slug in ("aaa", "bbb", "ccc")]
        self.assertAlmostEqual(sum(s["d1_expected_wins"] for s in summaries),
                               sum(s["d1_expected_losses"] for s in summaries), places=2)
        self.assertEqual(sum(s["d1_games_remaining"] for s in summaries), 8)

    def test_projected_record_counts_a_non_d1_game_as_a_win(self):
        self.full_slate()
        data = self.get("aaa", season=YEAR)
        s = data["summary"]
        probs = sum(g["win_prob"] for g in data["games"] if g["win_prob"] is not None)
        self.assertEqual((s["wins"], s["losses"], s["games_remaining"]), (8, 1, 4))
        self.assertEqual((s["d1_games_remaining"], s["non_d1_games_remaining"]), (3, 1))
        self.assertAlmostEqual(s["projected_wins"], 8 + probs + 1, places=2)
        self.assertAlmostEqual(s["projected_losses"], 1 + 3 - probs, places=2)
        wins, losses = (int(x) for x in s["projected_record"].split("-"))
        self.assertEqual((wins, wins + losses), (int(8 + probs + 1 + 0.5), 13))

    def test_remaining_sos_is_the_compute_sos_formula(self):
        """compute_sos on a played slate and remaining_sos on the same slate unplayed give the same numbers."""
        slate = [self.game("aaa", "bbb", date(YEAR - 1, 12, 9), status="final", scores=(70, 60)),
                 self.game("ccc", "aaa", date(YEAR - 1, 12, 20), status="final", scores=(50, 60)),
                 self.game("bbb", "ccc", date(YEAR, 1, 5), status="final", neutral=True, scores=(70, 60))]
        for g in slate:
            for team, opp, side, pts in ((g.home_team, g.away_team, "H", g.home_score),
                                         (g.away_team, g.home_team, "A", g.away_score)):
                TeamGameStats.objects.create(game=g, team=team, opponent=opp, home_away=side, pts=pts)
        with mock.patch("ncaa.analytics.luck.unshrunk_ratings", return_value={}):
            call_command("compute_sos", season=YEAR, stdout=StringIO())
        stored = {r.team_id: (r.sos_win_pct, r.sos_rank) for r in TeamSeasonRatings.objects.filter(season=self.season)}
        Game.objects.filter(season_year=YEAR).update(status="scheduled")
        ratings = {r.team_id: r for r in TeamSeasonRatings.objects.filter(season=self.season)}
        sos = remaining_sos(YEAR, set(ratings), ratings, PipelineConfig.get_config())
        for team_id, (pct, rank) in stored.items():
            self.assertAlmostEqual(sos[team_id], pct, places=9)
            summary = self.get(Team.objects.get(id=team_id).slug, season=YEAR)["summary"]
            self.assertEqual((summary["remaining_sos_rank"], summary["remaining_sos_teams"]), (rank, 3))

    def test_no_remaining_games(self):
        data = self.get("aaa", season=YEAR)
        self.assertEqual(data["games"], [])
        self.assertEqual(data["summary"]["projected_record"], "8-1")
        self.assertIsNone(data["summary"]["remaining_sos_rank"])

    def test_a_finished_season_has_no_remaining_games(self):
        Season.objects.create(year=2013, display_name="2012-13")
        Game.objects.create(source_game_id="old", season_year=2013, game_date=date(2013, 1, 1),
                            home_team=self.teams["aaa"], away_team=self.teams["bbb"], status="scheduled")
        self.assertEqual(self.get("aaa", season=2013)["games"], [])

    def test_default_season_and_bad_requests(self):
        self.assertEqual(self.get("aaa")["season_year"], YEAR)
        self.assertEqual(self.client.get("/api/teams/aaa/schedule/?season=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/teams/aaa/schedule/?season=1900").status_code, 404)
        self.assertEqual(self.client.get("/api/teams/nope/schedule/").status_code, 404)
