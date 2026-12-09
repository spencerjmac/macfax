"""
Power 30 API: /api/ncaa/power30/ and /api/ncaa/power30/dates/.

Pinned: default season = latest with stored runs, default date = latest stored date; limit default 30,
1..365; fields and QA flags for the date; 400 on bad params, 404 when nothing is stored.
"""
from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from ncaa.models import PowerRanking, PowerRankingRun, Season, Team


def make_rows(season, as_of, teams, prev=None, flags=(), version="v2"):
    PowerRankingRun.objects.create(season=season, as_of_date=as_of, version=version, n_teams=len(teams),
                                   prev_date=prev, qa_flags=list(flags), qa_metrics={"compared": prev is not None})
    for i, t in enumerate(teams, start=1):
        PowerRanking.objects.create(
            season=season, as_of_date=as_of, version=version, team=t, rank=i, score=10.0 - i, sor_value=0.01 * i, sor_z=1.0,
            sor_rank=i, wab_value=5.0 - i, wab_z=1.0, wab_rank=i, gv_value=3.0, gv_z=0.5, gv_rank=i,
            power_rank=i + 1, adj_em=20.0 - i, overall_wins=21 - i, overall_losses=i, di_wins=20 - i, di_losses=i,
            q1_wins=5, q1_losses=i % 3,
            eligible=i != 3, ineligible_reason="" if i != 3 else "self_imposed", prev_rank=(i + 1) if prev else None,
            games_since_prev=[{"date": "2026-11-25", "opponent_id": 1, "opponent": "X", "site": "H",
                               "result": "W", "score": "70-60"}] if prev else [],
            series_vs_neighbors={})


class Power30ApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.s26 = Season.objects.create(year=2026, display_name="2025-26", is_current=False)
        self.s27 = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        self.teams = [Team.objects.create(name=f"Team {i}", slug=f"team-{i}") for i in range(1, 41)]
        make_rows(self.s26, date(2026, 3, 15), self.teams[:35])
        make_rows(self.s27, date(2026, 11, 23), self.teams)
        make_rows(self.s27, date(2026, 11, 30), self.teams, prev=date(2026, 11, 23),
                  flags=["top-30 turnover = 9 > 8"])

    def get(self, url, **params):
        return self.client.get(url, params)

    def test_defaults_latest_season_and_date(self):
        r = self.get("/api/ncaa/power30/")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual((d["season"], d["as_of_date"], d["prev_date"]), (2027, "2026-11-30", "2026-11-23"))
        self.assertEqual((d["label"], d["late_games_until"]), ("through 2026-11-30", ""))
        PowerRankingRun.objects.filter(season=self.s27, as_of_date=date(2026, 11, 30)).update(late_games_until="06:00")
        self.assertEqual(self.get("/api/ncaa/power30/").json()["late_games_until"], "06:00")
        self.assertEqual(len(d["rankings"]), 30)
        self.assertEqual(d["qa"]["flags"], ["top-30 turnover = 9 > 8"])
        row = d["rankings"][0]
        for k in ("rank", "prev_rank", "team", "record", "overall_record", "di_record", "q1_record", "score", "sor_rank", "wab_rank", "gv_rank",
                  "power_rank", "eligible", "games_since_prev", "series_vs_neighbors"):
            self.assertIn(k, row)
        self.assertEqual((row["rank"], row["prev_rank"], row["record"], row["q1_record"]), (1, 2, "20-1", "5-1"))
        self.assertEqual((row["overall_record"], row["di_record"]), ("20-1", "19-1"))
        self.assertEqual(row["team"]["slug"], "team-1")
        self.assertEqual(d["rankings"][2]["ineligible_reason"], "self_imposed")
        self.assertFalse(d["rankings"][2]["eligible"])

    def test_season_date_and_limit(self):
        d = self.get("/api/ncaa/power30/", season=2027, date="2026-11-23", limit=40).json()
        self.assertEqual((d["as_of_date"], len(d["rankings"]), d["qa"]["flags"]), ("2026-11-23", 40, []))
        self.assertIsNone(d["rankings"][0]["prev_rank"])
        d = self.get("/api/ncaa/power30/", season=2026, limit=365).json()
        self.assertEqual((d["as_of_date"], len(d["rankings"])), ("2026-03-15", 35))
        self.assertEqual([x["rank"] for x in d["rankings"]], list(range(1, 36)))

    def test_conference_fields_before_the_membership_files(self):
        d = self.get("/api/ncaa/power30/", season=2026, conference=1)
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d.json()["rankings"][0]["conference_record"], "0-0")

    def test_bad_params(self):
        for params in ({"limit": 0}, {"limit": 366}, {"limit": "x"}, {"season": "abc"}, {"date": "11/30/2026"}):
            self.assertEqual(self.get("/api/ncaa/power30/", **params).status_code, 400, params)

    def test_not_stored(self):
        self.assertEqual(self.get("/api/ncaa/power30/", season=2025).status_code, 404)
        self.assertEqual(self.get("/api/ncaa/power30/", season=2027, date="2026-11-24").status_code, 404)

    def test_dates(self):
        d = self.get("/api/ncaa/power30/dates/").json()
        self.assertEqual(d["season"], 2027)
        self.assertEqual([x["as_of_date"] for x in d["dates"]], ["2026-11-23", "2026-11-30"])
        self.assertEqual([x["qa_alerts"] for x in d["dates"]], [0, 1])
        self.assertEqual(self.get("/api/ncaa/power30/dates/", season=2026).json()["dates"][0]["n_teams"], 35)
        self.assertEqual(self.get("/api/ncaa/power30/dates/", season=2025).json()["dates"], [])


class Power30VersionTests(TestCase):
    """v1 and v2 runs of a date coexist; the API serves the default version (v2) unless ?version= says otherwise."""

    def setUp(self):
        self.client = APIClient()
        self.season = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        self.teams = [Team.objects.create(name=f"Team {i}", slug=f"team-{i}") for i in range(1, 6)]

    def test_default_is_v2_and_v1_is_selectable(self):
        d = date(2026, 12, 6)
        make_rows(self.season, d, self.teams, version="v1")
        make_rows(self.season, d, list(reversed(self.teams)), version="v2")      # v2 orders them the other way
        r = self.client.get("/api/ncaa/power30/").json()
        self.assertEqual((r["version"], r["rankings"][0]["team"]["slug"]), ("v2", "team-5"))
        r = self.client.get("/api/ncaa/power30/", {"version": "v1"}).json()
        self.assertEqual((r["version"], r["rankings"][0]["team"]["slug"]), ("v1", "team-1"))
        self.assertEqual(len(r["rankings"]), 5)                                    # not 10: rows are per version
        self.assertEqual(self.client.get("/api/ncaa/power30/dates/").json()["version"], "v2")
        self.assertEqual(len(self.client.get("/api/ncaa/power30/dates/", {"version": "v1"}).json()["dates"]), 1)

    def test_latest_run_of_the_version(self):
        make_rows(self.season, date(2026, 12, 6), self.teams, version="v2")
        make_rows(self.season, date(2026, 12, 13), self.teams, version="v1")        # later, but v1
        self.assertEqual(self.client.get("/api/ncaa/power30/").json()["as_of_date"], "2026-12-06")
        self.assertEqual(self.client.get("/api/ncaa/power30/", {"version": "v1"}).json()["as_of_date"], "2026-12-13")

    def test_default_never_falls_back_to_the_other_version(self):
        make_rows(self.season, date(2026, 12, 6), self.teams, version="v1")
        self.assertEqual(self.client.get("/api/ncaa/power30/").status_code, 404)
        self.assertEqual(self.client.get("/api/ncaa/power30/", {"season": 2027}).status_code, 404)
        self.assertEqual(self.client.get("/api/ncaa/power30/dates/").status_code, 404)
        self.assertEqual(self.client.get("/api/ncaa/power30/", {"version": "v1"}).status_code, 200)

    def test_bad_version(self):
        self.assertEqual(self.client.get("/api/ncaa/power30/", {"version": "v3"}).status_code, 400)
        self.assertEqual(self.client.get("/api/ncaa/power30/dates/", {"version": "x"}).status_code, 400)

    def test_component_ranks_are_served(self):
        make_rows(self.season, date(2026, 12, 6), self.teams)
        PowerRanking.objects.filter(team=self.teams[0]).update(resume_rank=3, power_pillar_rank=1)
        row = self.client.get("/api/ncaa/power30/").json()["rankings"][0]
        self.assertEqual((row["resume_rank"], row["power_pillar_rank"]), (3, 1))
        self.assertIsNone(self.client.get("/api/ncaa/power30/").json()["rankings"][1]["resume_rank"])


class Power30EmptyTests(TestCase):
    def test_nothing_stored(self):
        self.assertEqual(APIClient().get("/api/ncaa/power30/").status_code, 404)
        self.assertEqual(APIClient().get("/api/ncaa/power30/dates/").status_code, 404)


class Power30ConferenceTests(TestCase):
    """?conference=1 adds each team's membership code and conference record through the as-of date."""

    def setUp(self):
        from ncaa.models import Game
        self.client = APIClient()
        season = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        self.teams = [Team.objects.create(name=n, slug=s) for n, s in (("Houston", "houston"), ("Kansas", "kansas"),
                                                                       ("Nobody", "nobody-u"))]
        make_rows(season, date(2026, 12, 6), self.teams)
        Game.objects.create(season_year=2027, game_date=date(2026, 12, 2), home_team=self.teams[0],
                            away_team=self.teams[1], status="final", home_score=70, away_score=60,
                            is_conference=True, source_game_id="c1")
        Game.objects.create(season_year=2027, game_date=date(2026, 12, 3), home_team=self.teams[1],
                            away_team=self.teams[2], status="final", home_score=70, away_score=60,
                            is_conference=False, source_game_id="c2")

    def test_conference_fields_only_on_request(self):
        plain = self.client.get("/api/ncaa/power30/", {"limit": 365}).json()
        self.assertNotIn("conference", plain["rankings"][0])
        self.assertNotIn("adj_em", plain["rankings"][0])
        self.assertNotIn("conference_games", plain)
        d = self.client.get("/api/ncaa/power30/", {"limit": 365, "conference": 1}).json()
        self.assertEqual([r["adj_em"] for r in d["rankings"]], [19.0, 18.0, 17.0])   # stored with the run
        got = {r["team"]["slug"]: (r["conference"], r["conference_record"]) for r in d["rankings"]}
        self.assertEqual(got["houston"], ("B12", "1-0"))   # membership: ncaa/data/conferences/2027.csv
        self.assertEqual(got["kansas"], ("B12", "0-1"))
        self.assertEqual(got["nobody-u"], (None, "0-0"))   # not in the file; its only game is non-conference
        self.assertEqual(set(d["conference_games"]), {"fallback", "mismatch", "unscored"})
