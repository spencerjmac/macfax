"""
CFB games layer (V0-1). Invariants pinned here:
- Levels map from CFBD classifications; anything else is "unknown".
- A conference title game is a regular-season game whose notes name a championship, between two teams of
  the same conference (bowls / CFP notes are postseason; "Kickoff" notes are not championships).
- Membership: a team's level and conference in a season are its most common values across that season's
  game rows; disagreement is noted.
- write_season upserts by ESPN id (a rerun creates nothing new) and keeps one row per game id.
- The raw cache writes atomically and honours the failed-record TTL; the CFBD call counter is per month and
  the client never puts the key in its repr.
"""

import tempfile
from datetime import timedelta
from pathlib import Path

from django.test import SimpleTestCase, TestCase

from cfb.ingest import (duplicate_ids, level_of, parse_game, season_membership, title_from_notes, upsert_teams,
                        write_elo_weekly, write_season)
from cfb.models import CFBDEloWeekly, CFBDGameElo, CFBGame, CFBTeam, CFBTeamExternalId, CFBTeamSeason
from cfb.providers.cache import FetchSkipped, RawCache, cache_name
from cfb.providers.cfbd import CallCounter, CFBDClient
from cfb.providers.espn import scoreboard_events


def game_row(gid, home, away, *, season=2025, week=3, st="regular", hp=21, ap=14, hc="fbs", ac="fbs",
             hconf="SEC", aconf="SEC", notes=None, neutral=False):
    return {"id": gid, "season": season, "week": week, "seasonType": st, "startDate": "2025-09-13T23:30:00.000Z",
            "startTimeTBD": False, "completed": True, "neutralSite": neutral, "conferenceGame": hconf == aconf,
            "homeId": home, "homeTeam": f"T{home}", "homeClassification": hc, "homeConference": hconf,
            "homePoints": hp, "homeLineScores": [7, 7, 0, 7], "awayId": away, "awayTeam": f"T{away}",
            "awayClassification": ac, "awayConference": aconf, "awayPoints": ap, "awayLineScores": [0, 7, 7, 0],
            "notes": notes, "venueId": None, "venue": "Stadium", "attendance": 50000,
            "homePregameElo": 1600, "awayPregameElo": 1500, "homePostgameElo": 1610, "awayPostgameElo": 1490,
            "homePostgameWinProbability": 0.8}


class PureHelperTests(SimpleTestCase):
    def test_levels(self):
        self.assertEqual([level_of(x) for x in ("fbs", "FCS", "ii", "iii", None, "")],
                         ["fbs", "fcs", "ii", "iii", "unknown", "unknown"])

    def test_title_from_notes(self):
        self.assertTrue(title_from_notes("SEC Championship", "regular", "SEC", "SEC"))
        self.assertTrue(title_from_notes("Edward Jones Big 12 Championship", "regular", "Big 12", "Big 12"))
        self.assertFalse(title_from_notes("CFP National Championship Presented by AT&T", "postseason", "SEC", "Big Ten"))
        self.assertFalse(title_from_notes("CAMPING WORLD KICKOFF", "regular", "SEC", "SEC"))
        self.assertFalse(title_from_notes("SEC Championship", "regular", "SEC", "ACC"))
        self.assertFalse(title_from_notes(None, "regular", "SEC", "SEC"))

    def test_parse_game_keeps_source_season_and_ids(self):
        p = parse_game(game_row(401, 333, 61, season=2026, neutral=True, notes="SEC Championship"))
        self.assertEqual((p["espn_id"], p["season"], p["home_id"], p["away_id"]), (401, 2026, 333, 61))
        self.assertTrue(p["is_neutral"])
        self.assertEqual(p["start_date"].utcoffset(), timedelta(0))
        self.assertEqual(p["elo"]["home_pregame_elo"], 1600)

    def test_membership_most_common_with_note(self):
        games = [parse_game(game_row(i, 1, 2 + i)) for i in range(3)]
        games.append(parse_game(game_row(9, 1, 50, hconf="Big 12", aconf="Big 12")))
        m = season_membership(games)
        self.assertEqual(m[1]["conference"], "SEC")
        self.assertIn("conferences", m[1]["note"])
        self.assertEqual(m[2]["note"], "")

    def test_duplicate_ids(self):
        self.assertEqual(duplicate_ids([{"id": 1}, {"id": 2}, {"id": 1}]), [1])

    def test_scoreboard_events(self):
        data = {"events": [{"id": "401", "season": {"year": 2026}, "date": "2026-12-05T01:00Z", "competitions": [{
            "neutralSite": True, "status": {"type": {"completed": True, "name": "STATUS_FINAL"}},
            "notes": [{"headline": "Pac-12 Championship"}],
            "competitors": [{"homeAway": "home", "score": "28", "team": {"id": "68"}},
                            {"homeAway": "away", "score": "17", "team": {"id": "21"}}]}]}]}
        ev = scoreboard_events(data)[0]
        self.assertEqual((ev["id"], ev["home_id"], ev["away_id"], ev["home_score"], ev["away_score"]),
                         (401, 68, 21, 28, 17))
        self.assertTrue(ev["completed"] and ev["neutral"])
        self.assertEqual(ev["notes"], ["Pac-12 Championship"])


class CacheAndCounterTests(SimpleTestCase):
    def test_cache_roundtrip_and_failed_ttl(self):
        with tempfile.TemporaryDirectory() as d:
            c = RawCache(Path(d), "cfbd")
            name = cache_name("/games", {"year": 2014, "seasonType": "both"})
            self.assertEqual(name, "games__seasonType-both__year-2014")
            self.assertIsNone(c.read(name))
            c.write(name, '[{"id": 1}]')
            self.assertEqual(c.read(name), [{"id": 1}])
            self.assertEqual([p.name for p in (Path(d) / "cfbd").iterdir()], [f"{name}.json.gz"])
            c.mark_failed("x", 500, "boom")
            with self.assertRaises(FetchSkipped):
                c.check_failed("x")
            c.check_failed("x", retry_failed=True)
            RawCache(Path(d), "cfbd", failed_ttl=timedelta(0)).check_failed("x")

    def test_counter_by_month(self):
        with tempfile.TemporaryDirectory() as d:
            counter = CallCounter(Path(d) / "calls.json")
            self.assertEqual(counter.this_month(), 0)
            counter.increment()
            self.assertEqual(counter.increment(), 2)
            self.assertEqual(counter.read(), {counter.month(): 2})

    def test_client_hides_key(self):
        with tempfile.TemporaryDirectory() as d:
            client = CFBDClient(cache_root=Path(d), api_key="SECRETKEY123")
            self.assertNotIn("SECRETKEY123", repr(client))
            self.assertNotIn("SECRETKEY123", str(vars(client).get("counter")))


class WriteSeasonTests(TestCase):
    def setUp(self):
        self.rows = [game_row(1001, 333, 61), game_row(1002, 61, 2655, ac="fcs", aconf="SWAC"),
                     game_row(1003, 333, 61, week=15, notes="SEC Championship", neutral=True)]
        self.parsed = [parse_game(r) for r in self.rows]
        meta = [{"id": 333, "school": "Alabama", "mascot": "Crimson Tide", "abbreviation": "ALA", "logos": []},
                {"id": 61, "school": "Georgia", "mascot": "Bulldogs", "abbreviation": "UGA", "logos": []}]
        upsert_teams({333, 61, 2655}, meta, {333: "Alabama", 61: "Georgia", 2655: "Tuskegee"})

    def test_write_and_rerun(self):
        res = write_season(2025, self.parsed, {1003: "cfbd_notes"})
        self.assertEqual((res["created"], res["updated"], res["membership"]), (3, 0, 3))
        again = write_season(2025, self.parsed, {1003: "cfbd_notes"})
        self.assertEqual((again["created"], again["updated"]), (0, 3))
        self.assertEqual(CFBGame.objects.count(), 3)
        title = CFBGame.objects.get(espn_id=1003)
        self.assertTrue(title.is_conference_title and title.is_neutral)
        self.assertEqual(title.title_flag_source, "cfbd_notes")
        self.assertFalse(CFBGame.objects.get(espn_id=1001).is_conference_title)
        self.assertEqual(CFBDGameElo.objects.count(), 3)
        self.assertEqual(CFBTeamSeason.objects.get(season=2025, team__espn_id=2655).level, "fcs")
        # Tuskegee has no CFBD metadata: an ESPN id row only
        self.assertEqual(set(CFBTeamExternalId.objects.filter(team__espn_id=2655).values_list("source", flat=True)),
                         {"espn"})
        self.assertEqual(CFBTeamExternalId.objects.filter(source="cfbd").count(), 2)

    def test_elo_weekly_by_school_and_replace(self):
        teams = dict(CFBTeam.objects.values_list("school", "id"))
        res = write_elo_weekly(2025, "regular", 5, [{"team": "Alabama", "elo": 1958, "conference": "SEC"},
                                                    {"team": "Nowhere", "elo": 1200}], teams)
        self.assertEqual((res["rows"], res["unmatched"]), (1, ["Nowhere"]))
        write_elo_weekly(2025, "regular", 5, [{"team": "Alabama", "elo": 1960}], teams)
        self.assertEqual(list(CFBDEloWeekly.objects.values_list("elo", flat=True)), [1960.0])
