"""
CFB ratings API: /api/cfb/ratings/.

Pinned: defaults to the latest stored season and date; FBS teams only, in stored rank order; the record counts
every completed game on or before the as-of Eastern date (FCS opponents included, later and unfinished games
not); sos_played is the average opponent rating with road games harder and home games easier by the stored
home-field edge; adjusted points average out to the same number for and against; logo_url is only ever the
self-hosted file (cfb/logos.py), "" without one; 404 with nothing stored, 400 on bad parameters; no win
probabilities anywhere.
"""
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from cfb.models import CFBGame, CFBTeam, CFBTeamRating, CFBTeamSeason

HFA = 3.0
PARAMS = {"cap": 100.0, "lam": 3.0, "kappa": 0.7, "lam_fcs": 2.0}
RATINGS = {"A": 10.0, "B": 4.0, "C": -2.0, "D": -12.0, "F": -34.0}   # F is FCS
LEVEL = {"A": "fbs", "B": "fbs", "C": "fbs", "D": "fbs", "F": "fcs"}


def utc(month, day, hour=18):
    return datetime(2026, month, day, hour, tzinfo=timezone.utc)


class CFBRatingsApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.team = {}
        for i, name in enumerate(RATINGS, start=1):
            cls.team[name] = CFBTeam.objects.create(espn_id=1000 + i, slug=name.lower(), school=f"Team {name}",
                                                    logo_url=f"https://logos.test/{name}.png")
            CFBTeamSeason.objects.create(season=2026, team=cls.team[name], level=LEVEL[name],
                                         conference="Big Test" if name in "AB" else "Other")
        n = iter(range(1, 100))

        def game(home, away, hp, ap, when, neutral=False, completed=True):
            CFBGame.objects.create(espn_id=next(n), season=2026, week=1, season_type="regular", start_date=when,
                                   completed=completed, home_team=cls.team[home], away_team=cls.team[away],
                                   home_points=hp if completed else None, away_points=ap if completed else None,
                                   home_level=LEVEL[home], away_level=LEVEL[away], is_neutral=neutral)

        game("A", "B", 31, 20, utc(9, 5))
        game("C", "A", 17, 27, utc(9, 12), neutral=True)
        game("B", "C", 24, 21, utc(9, 19))
        game("D", "F", 35, 10, utc(9, 26))
        game("A", "D", 45, 7, utc(10, 3))
        game("C", "D", 28, 14, utc(10, 10))
        game("B", "A", 14, 24, utc(10, 17))          # after the first stored date below
        game("A", "C", 30, 10, utc(10, 24), completed=False)   # not played
        for as_of in (date(2026, 10, 10), date(2026, 10, 24)):
            for rank, name in enumerate(["A", "B", "C", "D", "F"], start=1):
                CFBTeamRating.objects.create(
                    model="l1-v0", season=2026, as_of=as_of, team=cls.team[name], rating=RATINGS[name],
                    rank=rank if name != "F" else None, games=3, level=LEVEL[name], hfa=HFA, params=PARAMS)
        CFBTeamRating.objects.create(model="l1-v0-proposed", season=2027, as_of=date(2027, 1, 1),
                                     team=cls.team["A"], rating=1.0, rank=1, games=1, level="fbs", hfa=HFA,
                                     params=PARAMS)

    def get(self, **params):
        return APIClient().get("/api/cfb/ratings/", params, HTTP_HOST="localhost")

    def teams(self, **params):
        response = self.get(**params)
        self.assertEqual(response.status_code, 200)
        return response.json(), {t["name"]: t for t in response.json()["teams"]}

    def test_defaults_to_latest_season_and_date_of_the_model(self):
        body, _ = self.teams()
        self.assertEqual((body["model"], body["season"], body["as_of"]), ("l1-v0", 2026, "2026-10-24"))
        self.assertEqual(body["hfa"], HFA)
        self.assertEqual([a["as_of"] for a in body["available"]], ["2026-10-24", "2026-10-10"])

    def test_fbs_only_in_rank_order_with_fields(self):
        body, by_name = self.teams()
        self.assertEqual([t["name"] for t in body["teams"]], ["Team A", "Team B", "Team C", "Team D"])
        a = by_name["Team A"]
        self.assertEqual((a["rank"], a["team_id"], a["slug"], a["conference"], a["rating"]), (1, 1001, "a", "Big Test", 10.0))
        self.assertEqual(a["logo_url"], "")   # no self-hosted file for it: never the stored CDN link

    def test_logo_url_is_the_self_hosted_file_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "1001.png").write_bytes(b"png")
            with mock.patch("cfb.logos.LOGO_DIR", Path(tmp)):
                _, by_name = self.teams()
        self.assertEqual(by_name["Team A"]["logo_url"], "/static/logos/cfb/1001.png")
        self.assertEqual(by_name["Team B"]["logo_url"], "")
        self.assertFalse([t for t in by_name.values() if t["logo_url"].startswith("http")])

    def test_record_counts_games_through_the_date(self):
        _, late = self.teams(as_of="2026-10-24")
        _, early = self.teams(as_of="2026-10-10")
        self.assertEqual((late["Team A"]["record"], late["Team B"]["record"]), ("4-0", "1-2"))
        self.assertEqual((early["Team A"]["record"], early["Team B"]["record"]), ("3-0", "1-1"))
        self.assertEqual(late["Team D"]["record"], "1-2")   # the win over FCS Team F counts
        self.assertEqual(early["Team A"]["wins"] + early["Team A"]["losses"], 3)

    def test_sos_played_adjusts_for_site(self):
        _, by_name = self.teams(as_of="2026-10-10")
        # A: home v B, neutral v C, home v D (D's game is dated 10-03)
        self.assertAlmostEqual(by_name["Team A"]["sos_played"], ((4 - HFA) + (-2) + (-12 - HFA)) / 3, places=1)
        # B: away at A (+HFA), home v C (-HFA)
        self.assertAlmostEqual(by_name["Team B"]["sos_played"], ((10 + HFA) + (-2 - HFA)) / 2, places=1)
        # D: home v FCS F counts at F's rating, away at A (+HFA), away at C (+HFA)
        self.assertAlmostEqual(by_name["Team D"]["sos_played"], ((-34 - HFA) + (10 + HFA) + (-2 + HFA)) / 3, places=1)

    def test_adjusted_points_balance_and_order(self):
        _, by_name = self.teams(as_of="2026-10-10")
        pf = [t["adj_points_for"] for t in by_name.values()]
        pa = [t["adj_points_against"] for t in by_name.values()]
        self.assertAlmostEqual(sum(pf) / len(pf), sum(pa) / len(pa), delta=0.11)
        self.assertGreater(by_name["Team A"]["adj_points_for"], by_name["Team D"]["adj_points_for"])
        self.assertLess(by_name["Team A"]["adj_points_against"], by_name["Team D"]["adj_points_against"])

    def test_season_with_no_ratings_is_404_and_bad_params_400(self):
        self.assertEqual(self.get(season=2024).status_code, 404)
        self.assertEqual(self.get(as_of="2026-01-01").status_code, 404)
        self.assertEqual(self.get(season="abc").status_code, 400)
        self.assertEqual(self.get(as_of="10/24/2026").status_code, 400)

    def test_nothing_stored_is_404(self):
        CFBTeamRating.objects.all().delete()
        self.assertEqual(self.get().status_code, 404)

    def test_no_probabilities(self):
        body, _ = self.teams()
        keys = set(body) | {k for t in body["teams"] for k in t}
        self.assertFalse([k for k in keys if "prob" in k or "pct" in k or "odds" in k], keys)
