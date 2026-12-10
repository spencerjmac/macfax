"""
CFB Phase 1 detail (CFB-2b). Invariants pinned here:
- The running score comes from scoring plays only (type + text), never the source's per-play score fields.
- Tries are read from all three text formats: "(X KICK)" / "(... Two-Point Conversion)", the gamebook's
  "kick attempt good" / "pass attempt Successful" (the last attempt counts after a retake), and failures.
- Return touchdowns go to the defense; a turnover touchdown the source types as an offensive play is
  given to the team its text's end zone says scored.
- Unflagged plays never score (the source repeats some touchdowns as unflagged rows).
- Drives and plays are replaced per game (a rerun keeps one row per id) and CFBGame finals are untouched.
"""

from datetime import datetime, timezone

from django.test import SimpleTestCase, TestCase

from cfb import ingest_detail as D
from cfb.models import (CFBDrive, CFBGame, CFBGameLine, CFBGamePlayCheck, CFBPlay, CFBPlayer, CFBPlayerGameStats,
                        CFBPollRanking, CFBTeam, CFBTeamExternalId)
from cfb.pbp_score import derive_running_score, endzone_abbr, frozen_clock, score_event, try_points


class TryPointsTests(SimpleTestCase):
    def test_parenthetical_format(self):
        self.assertEqual(try_points("Beau Pribula run for 14 yds for a TD (Robert Meyer KICK)"), 1)
        self.assertEqual(try_points("Jamaal Jarrett 70 Yd Interception Return (Ryon Sayeri Kick)"), 1)
        self.assertEqual(try_points("X 5 Yd Run (Connor Calvert PAT blocked)"), 0)
        self.assertEqual(try_points("X 27 Yd pass from Y (Rocco Becht Pass to Carson Hansen for Two-Point Conversion)"), 2)
        self.assertEqual(try_points("X 1 Yd Run (Two-Point Run Conversion Failed)"), 0)
        self.assertEqual(try_points("X pass complete to Y for 3 yds for a TD (Two-Point Conversion failed)"), 0)
        self.assertEqual(try_points("X pass complete to Y for 5 yds, for a TD"), 0)

    def test_gamebook_format(self):
        self.assertEqual(try_points("... TOUCHDOWN, clock 08:23 #31 C.Talty kick attempt good (H: #32 A, LS: #55 B)"), 1)
        self.assertEqual(try_points("... TOUCHDOWN, clock 09:35 #2 M.Williams pass attempt Successful"), 2)
        self.assertEqual(try_points("... TOUCHDOWN, clock 00:00 #38 B.Boehm kick attempt failed (H: #32 C)"), 0)
        # A retake after a penalty: the last attempt counts
        self.assertEqual(try_points("... TOUCHDOWN #1 N.Fifita pass attempt failed #1 N.Fifita pass attempt failed "
                                    "PENALTY SMU Pass Interference. NO PLAY #19 M.Salgado kick attempt good"), 1)


class ScoreEventTests(SimpleTestCase):
    def test_types(self):
        self.assertEqual(score_event("Field Goal Good", True, "x").points, 3)
        self.assertEqual(score_event("Safety", True, "Team Safety").side, "defense")
        self.assertEqual(score_event("Interception Return Touchdown", True, "X 49 Yd Interception Return (Y Kick)"),
                         score_event("Fumble Return Touchdown", True, "Z 0 Yd Fumble Return (Y Kick)"))
        self.assertEqual(score_event("Interception Return Touchdown", True, "x (Y Kick)").side, "defense")
        self.assertEqual(score_event("Defensive 2pt Conversion", True, "Kelley Jones Defensive PAT Conversion").points, 2)
        self.assertIsNone(score_event("Rush", False, "run for 1 yd"))

    def test_flagged_play_read_from_text(self):
        ev = score_event("Rush", True, "Taurean Henderson rush for 3 yards for a TOUCHDOWN.")
        self.assertEqual((ev.side, ev.points), ("offense", 6))
        self.assertEqual(score_event("Punt", True, "punt for 35 yards, returned by M for 50 yards for a TOUCHDOWN.").side,
                         "defense")

    def test_unflagged_never_scores(self):
        self.assertIsNone(score_event("Rush", False, "T run for 61 yds to the MTSU 0, for a TD (N KICK)"))


def play(off, deff, ptype, scoring, text):
    return {"offense_id": off, "defense_id": deff, "play_type": ptype, "scoring": scoring, "text": text}


class RunningScoreTests(SimpleTestCase):
    def test_running_score_and_events(self):
        plays = [
            play(1, 2, "Rush", False, "run for 3"),
            play(1, 2, "Rushing Touchdown", True, "A run for 4 yds for a TD (K KICK)"),
            play(2, 1, "Field Goal Good", True, "FG GOOD"),
            play(2, 1, "Interception Return Touchdown", True, "B 49 Yd Interception Return (K Kick)"),
        ]
        after, events = derive_running_score(plays, home_id=1)
        self.assertEqual(after, [(0, 0), (7, 0), (7, 3), (14, 3)])
        self.assertEqual([(e["index"], e["team_id"], e["points"]) for e in events], [(1, 1, 7), (2, 2, 3), (3, 1, 7)])

    def test_turnover_touchdown_side_from_end_zone(self):
        # Texas (1) scores on Arkansas (2): the end zone ARK00 belongs to Arkansas. Later Arkansas has the ball,
        # fumbles, Texas returns it to the ARK00: the source types it "Fumble Recovery (Own)" with Arkansas on
        # offense, but the end zone says Texas scored.
        plays = [
            play(1, 2, "Passing Touchdown", True, "pass complete to X caught at ARK00, for 8 yards to the ARK00 "
                 "TOUCHDOWN, clock 07:05 #49 M.Shipley kick attempt good"),
            play(2, 1, "Fumble Recovery (Own)", True, "K.Jackson sacked for loss of 7 yards to the TEX48, fumble by "
                 "K.Jackson recovered by TEX #18 L.Lefau at TEX48 #18 L.Lefau return 52 yards to the ARK00 "
                 "TOUCHDOWN, clock 11:30 #49 M.Shipley kick attempt good"),
        ]
        after, _ = derive_running_score(plays, home_id=1)
        self.assertEqual(after[-1], (14, 0))

    def test_end_zone_abbreviation(self):
        self.assertEqual(endzone_abbr("rush middle for 2 yards gain to the PSU00 TOUCHDOWN, clock 08:47"), "PSU")
        self.assertEqual(endzone_abbr("run for 30 yds to the ORST 0, for a TD (Dylan Lynch KICK)"), "ORST")
        self.assertIsNone(endzone_abbr("run for 3 yds to the PSU 40"))

    def test_frozen_clock(self):
        self.assertTrue(frozen_clock([600, 600, 600, 600]))
        self.assertFalse(frozen_clock([600, 600, 600]))
        self.assertFalse(frozen_clock([600, 590, 600, 600]))
        self.assertFalse(frozen_clock([600, None, 600, 600]))


class ParserTests(SimpleTestCase):
    def setUp(self):
        self.sides = D.GameSides(401, 10, 20, "Home U", "Away St")

    def test_parse_play_maps_names_within_the_game(self):
        row = {"id": "401102999902", "driveId": "4011", "gameId": 401, "driveNumber": 1, "playNumber": 2,
               "offense": "Away St", "defense": "Home U", "period": 2, "clock": {"minutes": 1, "seconds": 5},
               "down": 3, "distance": 7, "yardline": 60, "yardsToGoal": 40, "yardsGained": 5, "scoring": False,
               "playType": "Rush", "playText": "run for 5", "ppa": 0.12, "offenseScore": 99, "defenseScore": 99}
        p = D.parse_play(row, self.sides)
        self.assertEqual((p["offense_id"], p["defense_id"], p["clock"], p["drive_espn_id"]), (20, 10, 65, 4011))
        self.assertNotIn("offenseScore", p)
        self.assertNotIn("offense_score", p)
        row["offense"] = "Someone Else"
        row["defense"] = "Nobody"
        self.assertIsNone(D.parse_play(row, self.sides))

    def test_parse_drive_falls_back_to_home_flag(self):
        row = {"id": "40111", "gameId": 401, "driveNumber": 1, "offense": "Renamed", "isHomeOffense": True,
               "startTime": {"minutes": 15, "seconds": 0}, "elapsed": {"minutes": 2, "seconds": 3}}
        d = D.parse_drive(row, self.sides)
        self.assertEqual((d["offense_id"], d["defense_id"], d["start_clock"], d["elapsed"]), (10, 20, 900, 123))

    def test_player_stat_rows_skip_team_aggregates(self):
        row = {"id": 401, "teams": [{"homeAway": "home", "categories": [{"name": "rushing", "types": [
            {"name": "YDS", "athletes": [{"id": "5001", "name": "A B", "stat": "45"},
                                         {"id": "-1001", "name": " Team", "stat": "-3"}]},
            {"name": "CAR", "athletes": [{"id": "5001", "name": "A B", "stat": "9"}]}]}]}]}
        out, skipped = D.player_stat_rows(row, {"home": 10, "away": 20})
        self.assertEqual(out, {(10, 5001): {"name": "A B", "stats": {"rushing": {"YDS": "45", "CAR": "9"}}}})
        self.assertEqual(skipped["no_player_id"], 1)


class WriterTests(TestCase):
    def setUp(self):
        self.home = CFBTeam.objects.create(espn_id=10, school="Home U")
        self.away = CFBTeam.objects.create(espn_id=20, school="Away St")
        for t in (self.home, self.away):
            CFBTeamExternalId.objects.create(team=t, source="cfbd", external_id=str(t.espn_id), external_name=t.school)
        self.game = CFBGame.objects.create(
            espn_id=401, season=2025, week=3, season_type="regular",
            start_date=datetime(2025, 9, 13, 23, 30, tzinfo=timezone.utc), completed=True, home_team=self.home,
            away_team=self.away, home_points=7, away_points=3, home_level="fbs", away_level="fbs", is_neutral=False)
        self.games = {401: CFBGame.objects.select_related("home_team", "away_team").get(pk=self.game.pk)}
        self.sides = D.GameSides(401, self.home.pk, self.away.pk, "Home U", "Away St")

    def _plays(self):
        rows = [
            {"id": "4010001", "driveId": "4011", "offense": "Home U", "defense": "Away St", "period": 1,
             "clock": {"minutes": 10, "seconds": 0}, "scoring": True, "playType": "Rushing Touchdown",
             "playText": "A run for 4 yds for a TD (K KICK)"},
            {"id": "4010002", "driveId": "4012", "offense": "Away St", "defense": "Home U", "period": 2,
             "clock": {"minutes": 1, "seconds": 0}, "scoring": True, "playType": "Field Goal Good",
             "playText": "FG GOOD"},
        ]
        plays = [D.parse_play(r, self.sides) for r in rows]
        D.derive_game(plays, self.home.pk)
        drives = [D.parse_drive({"id": "4011", "driveNumber": 1, "offense": "Home U"}, self.sides),
                  D.parse_drive({"id": "4012", "driveNumber": 2, "offense": "Away St"}, self.sides)]
        return {401: drives}, {401: plays}

    def test_drives_and_plays_rerun_keeps_one_row_per_id(self):
        for _ in range(2):
            drives, plays = self._plays()
            res = D.write_drives_and_plays(self.games, drives, plays)
        self.assertEqual((CFBDrive.objects.count(), CFBPlay.objects.count()), (2, 2))
        check = CFBGamePlayCheck.objects.get(game=self.game)
        self.assertTrue(check.matches_final)
        self.assertEqual((check.derived_home, check.derived_away, check.plays_without_drive), (7, 3, 0))
        last = CFBPlay.objects.order_by("sequence").last()
        self.assertEqual((last.home_score, last.away_score, last.score_points, last.score_team_id),
                         (7, 3, 3, self.away.pk))
        self.assertEqual(len(res["checks"]), 1)
        self.game.refresh_from_db()
        self.assertEqual((self.game.home_points, self.game.away_points), (7, 3))

    def test_player_stats_rankings_lines(self):
        rows = [{"id": 401, "teams": [{"homeAway": "away", "categories": [{"name": "passing", "types": [
            {"name": "YDS", "athletes": [{"id": "77", "name": "Q B", "stat": "250"}]}]}]}]}]
        self.assertEqual(D.write_player_game_stats(self.games, rows)["rows"], 1)
        self.assertEqual(D.write_player_game_stats(self.games, rows)["rows"], 1)
        self.assertEqual(CFBPlayerGameStats.objects.get().team_id, self.away.pk)
        self.assertEqual(CFBPlayer.objects.get().espn_id, 77)

        weeks = [{"season": 2025, "seasonType": "regular", "week": 5, "polls": [
            {"poll": "AP Top 25", "ranks": [{"rank": 1, "teamId": 10, "school": "Home U", "points": 1500}]},
            {"poll": "Coaches Poll", "ranks": [{"rank": 1, "teamId": 10, "school": "Home U"}]},
            {"poll": "Playoff Committee Rankings", "ranks": [{"rank": 3, "teamId": 20, "school": "Away St"},
                                                            {"rank": 4, "teamId": 999, "school": "Elsewhere"}]}]}]
        res = D.write_rankings(2025, weeks, {10: self.home.pk, 20: self.away.pk})
        self.assertEqual(res["rows"], 2)
        self.assertEqual(res["unmatched"], {"Elsewhere": 1})
        self.assertEqual(set(CFBPollRanking.objects.values_list("poll", flat=True)), set(CFBPollRanking.POLLS))

        lines = [{"id": 401, "lines": [{"provider": "Bovada", "spread": 3, "overUnder": 51.5},
                                       {"provider": "ESPN Bet", "spread": 2.5}]},
                 {"id": 999, "lines": [{"provider": "Bovada", "spread": 1}]}]
        res = D.write_lines(self.games, lines)
        self.assertEqual((res["rows"], res["skipped"]), (2, {"not_our_game": 1}))
        self.assertEqual(CFBGameLine.objects.get(provider="Bovada").spread, 3.0)

    def test_team_season_values_map_cfbd_school_names(self):
        res = D.write_team_season_values(
            2025, [{"team": "Home U", "rank": 5, "points": 280.1}], [{"team": "Away St", "talent": 700.5}],
            [{"team": "Home U", "percentPPA": 0.6}, {"team": "Not Ours", "percentPPA": 0.1}],
            D.team_by_cfbd_school())
        self.assertEqual(res["team_recruiting"]["rows"], 1)
        self.assertEqual(res["talent"]["rows"], 1)
        self.assertEqual((res["returning"]["rows"], res["returning"]["unmatched"]), (1, ["Not Ours"]))
