"""
3.2c: seasons before 2024-25 have placeholder lineups, so the player API serves the box-score MPR for
2020-2024 and nulls the on-court fields for every season before 2025 (api/pre_lineup_mpr.py).
"""
from django.test import SimpleTestCase

from api.pre_lineup_mpr import FACTOR_IMPACT_FIELDS, RAPM_FIT_FIELDS, served_mpr_field
from api.tests.base import IsolatedCacheTestCase
from ncaa.constants import (
    NCAA_FIRST_PLAYER_SEASON, NCAA_FIRST_SUBSTITUTION_SEASON, has_lineup_data, is_box_mpr_season,
)
from ncaa.models import Player, PlayerMarketValue, PlayerSeasonStats, Season, Team


class SeasonRangeTests(SimpleTestCase):
    def test_box_seasons_are_2020_to_2024(self):
        self.assertEqual((NCAA_FIRST_PLAYER_SEASON, NCAA_FIRST_SUBSTITUTION_SEASON), (2020, 2025))
        self.assertEqual([y for y in range(2012, 2030) if is_box_mpr_season(y)], [2020, 2021, 2022, 2023, 2024])
        self.assertEqual([y for y in range(2012, 2030) if has_lineup_data(y)], list(range(2025, 2030)))

    def test_served_field_follows_the_season(self):
        self.assertEqual(served_mpr_field("bpr", 2022), "box_bpr")
        self.assertEqual(served_mpr_field("dbpr", 2022), "box_dbpr")
        self.assertEqual(served_mpr_field("bpr", 2025), "bpr")
        self.assertEqual(served_mpr_field("bpr", 2019), "bpr")
        self.assertEqual(served_mpr_field("pts", 2022), "pts")


# (name, gp, mpg, rapm bpr/obpr/dbpr, box bpr/obpr/dbpr)
ROWS = [
    ("star", 10, 30.0, (20.0, 15.0, 5.0), (4.0, 3.0, 1.0)),    # RAPM inflated by placeholder lineups
    ("mid", 10, 30.0, (3.0, 2.0, 1.0), (2.0, 1.5, 0.5)),
    ("low", 10, 30.0, (-5.0, -3.0, -2.0), (-1.0, -0.5, -0.5)),
    ("nobox", 10, 30.0, (9.0, 6.0, 3.0), (None, None, None)),  # RAPM only: no MPR to serve
    ("bench", 10, 5.0, (30.0, 20.0, 10.0), (9.0, 6.0, 3.0)),   # under the minutes floor (50 < 100)
]


class BoxMprServingTests(IsolatedCacheTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.team = Team.objects.create(slug="team-a", name="Team A", is_d1=True)
        for year in (2019, 2022, 2025):
            season = Season.objects.create(year=year, display_name=f"{year - 1}-{str(year)[2:]}", is_current=year == 2025)
            for i, (name, gp, mpg, rapm, box) in enumerate(ROWS):
                player = Player.objects.create(espn_athlete_id=f"{name}{year}", display_name=f"{name} {year}")
                PlayerSeasonStats.objects.create(
                    player=player, team=cls.team, season=season, gp=gp, mpg=mpg,
                    bpr=rapm[0], obpr=rapm[1], dbpr=rapm[2], bpr_source="rapm", obpr_source="rapm", dbpr_source="rapm",
                    box_bpr=box[0], box_obpr=box[1], box_dbpr=box[2],
                    off_poss=900.0, def_poss=880.0, mpir=7.0, on_court_ortg=111.0, on_court_ffi=55.0,
                    on_court_off_poss=850.0, on_court_secs_pg=1500.0,
                    **{field: 1.5 for field in FACTOR_IMPACT_FIELDS + RAPM_FIT_FIELDS},
                )
                PlayerMarketValue.objects.create(
                    player=player, season=season, bpr=rapm[0], minutes_share=0.75,
                    marginal_em=2.0, marginal_wins=1.0, value_low=100.0, value_high=200.0,
                    pipeline_version="6.2", constants_hash="testhash",
                )

    def league(self, season, **params):
        response = self.client.get("/api/players/", {"season": season, "min_gp": 1, **params})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def roster(self, season):
        response = self.client.get(f"/api/team/team-a/players/?season={season}")
        self.assertEqual(response.status_code, 200)
        return {row["player_name"]: row for row in response.json()}

    def test_2022_serves_box_mpr_in_place_of_rapm(self):
        star = self.roster(2022)["star 2022"]
        self.assertEqual((star["bpr"], star["obpr"], star["dbpr"]), (4.0, 3.0, 1.0))
        self.assertEqual((star["bpr_source"], star["obpr_source"], star["dbpr_source"]), ("box_bpr", "box_bpr", "box_bpr"))
        # the box columns themselves are still there
        self.assertEqual(star["box_bpr"], 4.0)

    def test_a_player_without_a_box_estimate_has_no_mpr(self):
        nobox = self.roster(2022)["nobox 2022"]
        self.assertEqual((nobox["bpr"], nobox["obpr"], nobox["dbpr"]), (None, None, None))
        self.assertEqual((nobox["bpr_source"], nobox["obpr_source"], nobox["dbpr_source"]), (None, None, None))

    def test_lineup_derived_fields_are_null_in_2022(self):
        star = self.roster(2022)["star 2022"]
        for field in ("on_court_ortg", "on_court_ffi", "on_court_off_poss", "on_court_secs_pg", "off_poss", "def_poss", "mpir", "wins_added"):
            self.assertIsNone(star[field], field)

    def test_on_court_is_null_before_2025_but_2015_19_style_seasons_keep_their_mpr(self):
        star = self.roster(2019)["star 2019"]
        self.assertIsNone(star["on_court_ortg"])
        self.assertIsNone(star["on_court_ffi"])
        # 2015-2019 are masked on the web, the API leaves their MPR and possessions alone
        self.assertEqual((star["bpr"], star["bpr_source"]), (20.0, "rapm"))
        self.assertEqual(star["off_poss"], 900.0)

    def test_2025_is_unchanged(self):
        star = self.roster(2025)["star 2025"]
        self.assertEqual((star["bpr"], star["obpr"], star["dbpr"], star["bpr_source"]), (20.0, 15.0, 5.0, "rapm"))
        self.assertEqual((star["on_court_ortg"], star["on_court_ffi"], star["off_poss"]), (111.0, 55.0, 900.0))

    def test_percentiles_rank_the_box_values(self):
        # pool (floor 100 min): star 4.0, mid 2.0, low -1.0, nobox (no box value: not in the pool); bench is under the floor
        roster = self.roster(2022)
        self.assertEqual(roster["star 2022"]["bpr_percentile"], 1.0)
        self.assertEqual(roster["mid 2022"]["bpr_percentile"], 0.5)
        self.assertEqual(roster["low 2022"]["bpr_percentile"], 0.0)
        self.assertEqual(roster["star 2022"]["obpr_percentile"], 1.0)
        self.assertIsNone(roster["nobox 2022"]["bpr_percentile"])
        self.assertIsNone(roster["bench 2022"]["bpr_percentile"])

    def test_2025_percentiles_still_rank_rapm(self):
        roster = self.roster(2025)
        # rapm pool: star 20, nobox 9, mid 3, low -5
        self.assertEqual(roster["star 2025"]["bpr_percentile"], 1.0)
        self.assertEqual(roster["nobox 2025"]["bpr_percentile"], round(2 / 3, 4))

    def test_league_ordering_by_mpr_sorts_on_the_served_box_value(self):
        names = [r["player_name"] for r in self.league(2022, ordering="-bpr")]
        # box values 9 (bench), 4, 2, -1, then the player with none last
        self.assertEqual(names, ["bench 2022", "star 2022", "mid 2022", "low 2022", "nobox 2022"])
        names = [r["player_name"] for r in self.league(2022, ordering="bpr")]
        self.assertEqual(names, ["low 2022", "mid 2022", "star 2022", "bench 2022", "nobox 2022"])
        names = [r["player_name"] for r in self.league(2022, ordering="-obpr")][:4]
        self.assertEqual(names, ["bench 2022", "star 2022", "mid 2022", "low 2022"])

    def test_league_ordering_2025_still_uses_the_stored_rapm(self):
        names = [r["player_name"] for r in self.league(2025, ordering="-bpr")][:3]
        self.assertEqual(names, ["bench 2025", "star 2025", "nobox 2025"])

    def test_bpr_mode_filters_read_the_served_value(self):
        strict = [r["player_name"] for r in self.league(2022, bpr_mode="strict_bpr")]
        self.assertNotIn("nobox 2022", strict)
        self.assertEqual(len(strict), 4)
        strict_2025 = [r["player_name"] for r in self.league(2025, bpr_mode="strict_bpr")]
        self.assertIn("nobox 2025", strict_2025)

    # 3.2d: the Four Factor Impact fields and the market value (both RAPM-based) for 2020-2024

    def test_factor_impact_fields_are_null_in_2022(self):
        row = self.roster(2022)["star 2022"]
        for field in FACTOR_IMPACT_FIELDS + RAPM_FIT_FIELDS:
            self.assertIn(field, row)
            self.assertIsNone(row[field], field)
        # the league list serves the same serializer
        league_row = next(r for r in self.league(2022) if r["player_name"] == "star 2022")
        for field in FACTOR_IMPACT_FIELDS:
            self.assertIsNone(league_row[field], field)

    def test_factor_impact_fields_are_kept_in_2019_and_2025(self):
        for year in (2019, 2025):
            row = self.roster(year)[f"star {year}"]
            for field in FACTOR_IMPACT_FIELDS + RAPM_FIT_FIELDS:
                self.assertEqual(row[field], 1.5, f"{field} {year}")

    def test_market_value_list_is_unavailable_for_2020_2024(self):
        data = self.client.get("/api/market-value/players/?season=2022").json()
        self.assertEqual(data["season"], 2022)
        self.assertIs(data["available"], False)
        self.assertIn("lineup", data["reason"])
        self.assertEqual((data["count"], data["results"]), (0, []))

    def test_market_value_team_is_unavailable_for_2020_2024(self):
        response = self.client.get("/api/market-value/teams/team-a/?season=2022")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIs(data["available"], False)
        self.assertEqual(data["players"], [])
        self.assertIsNone(data["team_total_value_low"])
        self.assertIsNone(data["team_total_value_high"])
        self.assertEqual(self.client.get("/api/market-value/teams/no-team/?season=2022").status_code, 404)

    def test_market_value_other_seasons_are_unchanged(self):
        for year in (2019, 2025):
            data = self.client.get(f"/api/market-value/players/?season={year}").json()
            self.assertNotIn("available", data)
            self.assertEqual(data["count"], 5)
            team = self.client.get(f"/api/market-value/teams/team-a/?season={year}").json()
            self.assertNotIn("available", team)
            self.assertEqual(len(team["players"]), 5)
            self.assertEqual(team["team_total_value_low"], 500)
