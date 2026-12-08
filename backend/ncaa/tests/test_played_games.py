"""
Canceled games (stored 'final' with 0-0) are not games: the gamelog API leaves them out, so the team
page's Game Log and Résumé never see them.

The fixture is Howard 2020-21 from prod: 5 games played and 21 canceled (14 against Q4-ranked
opponents, 7 against Q3). The web's Résumé counts any non-"W" result as a loss, so the canceled
rows ("-") read as Q3 0-9, Q4 1-14; without them: Q2 0-1, Q3 0-2, Q4 1-0.
"""
from datetime import date, timedelta

from django.test import TestCase
from rest_framework.test import APIClient

from ncaa.models import Game, Season, Team, TeamGameStats, TeamSeasonRatings
from ncaa.utils.played_games import played_games_q

# (date, opponent, opponent rank (None: unrated), site from Howard, Howard pts, opponent pts)
PLAYED = [
    (date(2020, 11, 26), "Belmont", 75, "N", 78, 95),
    (date(2020, 11, 27), "Queens", None, "N", 71, 85),
    (date(2020, 11, 28), "George Mason", 128, "N", 70, 84),
    (date(2020, 12, 6), "Bellarmine", 147, "H", 63, 84),
    (date(2020, 12, 18), "Hampton", 304, "H", 81, 76),
]
# (opponent rank, site) of the 21 canceled games
CANCELED = [(109, "H"), (172, "A"), (181, "A"), (181, "H"), (181, "H"), (186, "A"), (186, "A"), (186, "A"),
            (186, "A"), (186, "H"), (190, "H"), (246, "H"), (281, "A"), (281, "A"), (281, "H"), (281, "H"),
            (326, "H"), (344, "A"), (344, "A"), (344, "H"), (344, "H")]


class HowardGamelogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2021, display_name="2020-21")
        cls.howard = Team.objects.create(slug="howard", name="Howard", is_d1=True)
        cls.n = 0
        for day, name, rank, site, pts, opp_pts in PLAYED:
            cls._game(cls._team(name, rank), day, site, pts, opp_pts)
        for i, (rank, site) in enumerate(CANCELED):
            cls._game(cls._team(f"Opp {rank}", rank), date(2020, 12, 20) + timedelta(days=i), site, 0, 0)

    @classmethod
    def _team(cls, name, rank):
        team, created = Team.objects.get_or_create(slug=name.lower().replace(" ", "-"),
                                                   defaults={"name": name, "is_d1": True})
        if created and rank is not None:
            TeamSeasonRatings.all_objects.create(team=team, season=cls.season, is_pre_tournament=False,
                                                 adj_o=100.0, adj_d=100.0, adj_em=0.0, adj_tempo=68.0,
                                                 rank_adj_em=rank)
        return team

    @classmethod
    def _game(cls, opp, day, site, pts, opp_pts):
        cls.n += 1
        home, away = (opp, cls.howard) if site == "A" else (cls.howard, opp)
        hs, as_ = (opp_pts, pts) if site == "A" else (pts, opp_pts)
        g = Game.objects.create(season_year=2021, game_date=day, home_team=home, away_team=away, status="final",
                                home_score=hs, away_score=as_, neutral_site=site == "N", source="espn",
                                source_game_id=f"h{cls.n}")
        TeamGameStats.objects.create(game=g, team=cls.howard, opponent=opp, home_away=site, pts=pts)
        TeamGameStats.objects.create(game=g, team=opp, opponent=cls.howard,
                                     home_away={"H": "A", "A": "H", "N": "N"}[site], pts=opp_pts)

    def _gamelog(self):
        resp = APIClient().get("/api/teams/howard/gamelog/?season=2021")
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        return resp.json()

    def test_only_the_five_played_games(self):
        data = self._gamelog()
        self.assertEqual(data["total_games"], 5)
        self.assertEqual([g["opponent_name"] for g in data["game_log"]], [p[1] for p in PLAYED])
        self.assertNotIn("-", [g["result"] for g in data["game_log"]])

    def test_resume_quadrant_records(self):
        # the web's own rule: a row with a quadrant and a result is a win if "W", else a loss
        records = {q: [0, 0] for q in ("Q1", "Q2", "Q3", "Q4")}
        for g in self._gamelog()["game_log"]:
            if g["quadrant"] and g["result"]:
                records[g["quadrant"]][0 if g["result"] == "W" else 1] += 1
        self.assertEqual(records, {"Q1": [0, 0], "Q2": [0, 1], "Q3": [0, 2], "Q4": [1, 0]})

    def test_an_opponents_log_drops_them_too(self):
        resp = APIClient().get("/api/teams/opp-181/gamelog/?season=2021")
        self.assertEqual((resp.json()["total_games"], resp.json()["game_log"]), (0, []))


class PlayedGamesQTests(TestCase):
    def test_only_final_0_0_is_dropped(self):
        Season.objects.create(year=2021, display_name="2020-21")
        a = Team.objects.create(slug="a", name="A", is_d1=True)
        b = Team.objects.create(slug="b", name="B", is_d1=True)
        cases = {"canceled": ("final", 0, 0), "played": ("final", 70, 60), "shutout side": ("final", 2, 0),
                 "scheduled": ("scheduled", None, None), "in progress 0-0": ("in_progress", 0, 0),
                 "final, no score": ("final", None, None)}
        for i, (name, (status, hs, as_)) in enumerate(cases.items()):
            g = Game.objects.create(season_year=2021, game_date=date(2021, 1, i + 1), home_team=a, away_team=b,
                                    status=status, home_score=hs, away_score=as_, source="espn",
                                    source_game_id=name)
            TeamGameStats.objects.create(game=g, team=a, opponent=b, home_away="H", pts=hs or 0)
        kept = {name for name in cases} - {"canceled"}
        self.assertEqual(set(Game.objects.filter(played_games_q()).values_list("source_game_id", flat=True)), kept)
        self.assertEqual(set(TeamGameStats.objects.filter(played_games_q("game__"))
                             .values_list("game__source_game_id", flat=True)), kept)


class GamelogGameScoreTests(TestCase):
    """The gamelog sends game_score = game_adj_o - game_adj_d, null for a game the ratings solve skipped."""

    def test_game_score_and_null(self):
        Season.objects.create(year=2021, display_name="2020-21")
        a = Team.objects.create(slug="alpha", name="Alpha", is_d1=True)
        for n, (name, o, d) in enumerate((("Beta", 118.25, 93.95), ("Small College", None, None)), start=1):
            opp = Team.objects.create(slug=name.lower().replace(" ", "-"), name=name, is_d1=o is not None)
            g = Game.objects.create(season_year=2021, game_date=date(2020, 12, n), home_team=a, away_team=opp,
                                    status="final", home_score=80, away_score=70, source="espn",
                                    source_game_id=f"gsc{n}")
            TeamGameStats.objects.create(game=g, team=a, opponent=opp, home_away="H", pts=80,
                                         game_adj_o=o, game_adj_d=d)
        rows = APIClient().get("/api/teams/alpha/gamelog/?season=2021").json()["game_log"]
        self.assertAlmostEqual(rows[0]["game_score"], 24.3)
        self.assertIsNone(rows[1]["game_score"])
