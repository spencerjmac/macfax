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
                        CFBPollRanking, CFBTeam, CFBTeamExternalId, play_based_games)
from cfb.pbp_score import (derive_running_score, endzone_abbr, espn_score_event, frozen_clock, score_event,
                           try_points, wiped_by_own_foul)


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

    def test_game_stored_whole_from_the_source_that_closes(self):
        # CFBD is missing the field goal (does not close); ESPN has both scores (closes): ESPN is stored whole
        drives, plays = self._plays()
        cfbd_plays = [p for p in plays[401] if p["play_type"] != "Field Goal Good"]
        cfbd = D.derive_game(cfbd_plays, self.home.pk)
        espn = D.derive_game(plays[401], self.home.pk)
        src = D.choose_source(cfbd, espn, self.game)
        self.assertEqual(src, "espn")
        D.write_drives_and_plays(self.games, drives, plays, {401: src},
                                 {401: {"cfbd": cfbd, "cfbd_plays": 1, "espn": espn, "espn_plays": 2}})
        check = CFBGamePlayCheck.objects.get(game=self.game)
        self.assertEqual((check.source, check.matches_final, check.cfbd_closes, check.espn_closes),
                         ("espn", True, False, True))
        self.assertEqual((check.cfbd_derived_home, check.cfbd_derived_away), (7, 0))
        self.assertEqual(set(CFBPlay.objects.values_list("source", flat=True)), {"espn"})
        self.assertEqual(set(CFBDrive.objects.values_list("source", flat=True)), {"espn"})

    def test_flagged_game_out_of_play_based_work_kept_for_scores(self):
        # Neither source closes (field goal missing from both): flagged, out of play_based_games, game row kept
        drives, plays = self._plays()
        plays[401] = [p for p in plays[401] if p["play_type"] != "Field Goal Good"]
        c = D.derive_game(plays[401], self.home.pk)
        D.write_drives_and_plays(self.games, drives, plays, {401: "cfbd"},
                                 {401: {"cfbd": c, "cfbd_plays": 1, "espn": None, "espn_plays": None,
                                        "flag_cause": D.CAUSE_MISSING}})
        self.assertFalse(CFBGamePlayCheck.objects.get(game=self.game).matches_final)
        self.assertFalse(play_based_games().filter(pk=self.game.pk).exists())
        self.assertFalse(play_based_games([self.game.season]).exists())
        self.assertTrue(CFBGame.objects.filter(pk=self.game.pk, home_points__isnull=False).exists())
        D.write_drives_and_plays(self.games, *self._plays())
        self.assertTrue(play_based_games([self.game.season]).filter(pk=self.game.pk).exists())


class SourceChoiceTests(SimpleTestCase):
    class G:
        home_points, away_points = 21, 14

    def test_cfbd_first_then_espn_then_flagged(self):
        ok, bad = {"home": 21, "away": 14}, {"home": 14, "away": 14}
        self.assertEqual(D.choose_source(ok, ok, self.G), "cfbd")
        self.assertEqual(D.choose_source(bad, ok, self.G), "espn")
        self.assertEqual(D.choose_source(None, ok, self.G), "espn")
        self.assertEqual(D.choose_source(bad, bad, self.G), "cfbd")      # neither closes: CFBD, flagged
        self.assertEqual(D.choose_source(None, bad, self.G), "espn")
        self.assertIsNone(D.choose_source(None, None, self.G))
        self.assertIsNone(D.closes(None, self.G))

    def test_dedupe_by_id(self):
        rows, dropped, differing = D.dedupe_by_id([{"espn_id": 1, "x": 1}, {"espn_id": 1, "x": 1},
                                                   {"espn_id": 2, "x": 1}, {"espn_id": 2, "x": 2}])
        self.assertEqual((len(rows), dropped, differing), (2, 1, [2]))


class ESPNSummaryParserTests(SimpleTestCase):
    """Field mapping checked against CFBD on shared plays (2025 Washington-Purdue, Arizona-Kansas State)."""

    def summary(self):
        def play(pid, team, typ, text, scoring=False, yl=75, ytg=75):
            return {"id": pid, "sequenceNumber": "1", "type": {"text": typ}, "text": text, "awayScore": 99,
                    "homeScore": 99, "period": {"number": 1}, "clock": {"displayValue": "14:53"},
                    "scoringPlay": scoring, "wallclock": "2025-11-16T00:10:47Z", "statYardage": 5,
                    "teamParticipants": [{"id": "999", "type": "offense"}],
                    "start": {"down": 1, "distance": 10, "yardLine": yl, "yardsToEndzone": ytg, "team": {"id": team}}}
        return {
            "header": {"competitions": [{"competitors": [{"homeAway": "home", "team": {"id": "264"}},
                                                         {"homeAway": "away", "team": {"id": "2509"}}]}]},
            "drives": {"previous": [
                {"id": "4017529022", "team": {"id": "264"}, "result": "TD", "isScore": True, "yards": 75,
                 "offensivePlays": 2, "timeElapsed": {"displayValue": "1:36"},
                 "start": {"period": {"number": 1}, "clock": {"displayValue": "14:53"}, "yardLine": 25},
                 "end": {"period": {"number": 1}, "clock": {"displayValue": "13:17"}, "yardLine": 100},
                 "plays": [play("4017529023", "2509", "Kickoff", "kickoff 60 yards", yl=65, ytg=65),
                           play("40175290214", "264", "Rush", "rush for 75 yards TOUCHDOWN, clock 13:17 "
                                "#95 G.Gross kick attempt good", scoring=True)]},
                {"id": "4017529023", "team": {"id": "2509"}, "result": "PUNT", "isScore": False,
                 "start": {"period": {"number": 1}, "clock": {"displayValue": "13:08"}, "yardLine": 42},
                 "end": {"period": {"number": 1}, "clock": {"displayValue": "11:40"}, "yardLine": 43},
                 "plays": [play("40175290230", "777", "Rush", "x")]},
            ]},
        }

    def test_drives_and_plays(self):
        drives, plays, skipped = D.parse_espn_summary(self.summary(), {264: 10, 2509: 20})
        self.assertEqual([d["espn_id"] for d in drives], [4017529022, 4017529023])
        d1, d2 = drives
        self.assertEqual((d1["offense_id"], d1["defense_id"], d1["is_home_offense"], d1["drive_number"]),
                         (10, 20, True, 1))
        self.assertEqual((d1["start_yards_to_goal"], d1["end_yards_to_goal"], d1["elapsed"], d1["start_clock"]),
                         (75, 0, 96, 893))
        self.assertEqual((d2["start_yards_to_goal"], d2["end_yards_to_goal"]), (42, 43))  # away: yardLine as is
        # Kickoff: offense is the kicking team (start.team), as CFBD; source scores are never read
        k = plays[0]
        self.assertEqual((k["offense_id"], k["defense_id"], k["yard_line"], k["yards_to_goal"], k["clock"]),
                         (20, 10, 65, 65, 893))
        self.assertNotIn("homeScore", k)
        # A play whose start.team is neither side falls back to the drive's team
        self.assertEqual((plays[2]["offense_id"], plays[2]["drive_espn_id"], plays[2]["play_number"]),
                         (20, 4017529023, 1))
        self.assertEqual(skipped, {})
        self.assertEqual(D.derive_game(plays, 10, "espn"), {"home": 7, "away": 0})
        with self.assertRaises(ValueError):          # ESPN fields are never applied to plays derived as CFBD
            D.derive_game(plays, 10, "cfbd")


class DiskFloorTests(SimpleTestCase):
    def test_floor(self):
        from django.test import override_settings

        from cfb.disk import DiskFloorReached, check_floor, free_bytes
        free = free_bytes()
        self.assertGreater(free, 0)
        with override_settings(CFB_DISK_FLOOR_GIB=0):
            self.assertGreater(check_floor(0), 0)
            with self.assertRaises(DiskFloorReached):
                check_floor(free + 1024 ** 3)
        with override_settings(CFB_DISK_FLOOR_GIB=free / 1024 ** 3 + 1):
            with self.assertRaises(DiskFloorReached):
                check_floor(0)


class ESPNFieldScoringTests(SimpleTestCase):
    """ESPN plays are scored from scoringType + pointAfterAttempt + end.team; text only where ESPN says the
    try is "Not Available" or a scoring play has no scoringType."""

    def play(self, espn, typ="Rush", text="x", off=10, de=20, scoring=True):
        return {"offense_id": off, "defense_id": de, "play_type": typ, "scoring": scoring, "text": text,
                "espn": espn}

    def test_no_scoring_type_try_goes_to_end_team(self):
        # Akron @ Indiana 2023, third overtime: the winning two-point pass sits on Akron's drive in both sources;
        # ESPN has no scoringType, end.team Indiana (20 here), and its scoring list credits Indiana
        text = "Tayven Jackson Pass to DeQuece Carter for Two-Point Conversion"
        self.assertEqual(espn_score_event({"end_team_id": 20}, True, "Two Point Pass", text), (2, "try", 20))
        after, events = derive_running_score([self.play({"end_team_id": 20}, "Two Point Pass", text)], home_id=20)
        self.assertEqual((after[-1], events[0]["team_id"], events[0]["by_fields"]), ((2, 0), 20, True))
        # A safety without a scoringType: end.team is the conceding offense, so the text rules keep the side
        self.assertIsNone(espn_score_event({"end_team_id": 10}, True, "Safety", "sacked in the end zone for a SAFETY")[2])

    def test_fields_decide_points_and_team(self):
        # The text has no try, ESPN's field says the extra point was good: 7
        self.assertEqual(espn_score_event({"scoring_type": "TD", "pat_id": 61, "pat_value": 1, "end_team_id": 10},
                                          True, "Rush", "run for 46 yds for a TD"), (7, "td", 10))
        # "Not Available": the text's try decides
        self.assertEqual(espn_score_event({"scoring_type": "TD", "pat_id": 0, "pat_value": 0, "end_team_id": 10},
                                          True, "Rush", "run for 4 yds for a TD (K KICK)")[0], 7)
        # Unflagged: no score, whatever the fields say
        self.assertIsNone(espn_score_event({"scoring_type": "TD", "pat_id": 61, "pat_value": 1}, False, "Rush", ""))
        # A sack-fumble returned by the defense: end.team (the defense) scores, as ESPN's scoring list does
        after, events = derive_running_score([self.play(
            {"scoring_type": "TD", "pat_id": 61, "pat_value": 1, "end_team_id": 20}, "Sack",
            "sacked ... fumbled, recovered by TCU X, return for 0 yards ,")], home_id=10)
        self.assertEqual((after[-1], events[0]["team_id"], events[0]["by_fields"]), ((0, 7), 20, True))
        # Safety: end.team scores even though the row's offense did
        after, _ = derive_running_score([self.play({"scoring_type": "SF", "end_team_id": 10}, "Safety",
                                                   "Team Safety")], home_id=10)
        self.assertEqual(after[-1], (2, 0))

    def test_no_scoring_type_falls_back_to_text(self):
        after, events = derive_running_score([self.play({"scoring_type": None, "end_team_id": 20}, "End of Game",
                                                        "Connor Hawkins 27 Yd Field Goal")], home_id=10)
        self.assertEqual((after[-1], events[0]["by_fields"]), ((3, 0), False))


class TextRuleTests(SimpleTestCase):
    """Text rules from the 2025 closure audit; they apply to CFBD plays and to ESPN's text fallback."""

    def test_field_goal_wiped_by_penalty(self):
        self.assertIsNone(score_event("Field Goal Good", True, "#84 J.McFadden field goal attempt from 29 yards "
                                                                "GOOD (H: #39 B, LS: #51 C), NO PLAY"))
        self.assertIsNone(score_event("Field Goal Good", True, "Tanner Rinker 36 yd FG GOOD for a 1ST down Air Force "
                                                                "Penalty, personal foul (R) to the AF 9 for a 1ST down"))
        # A penalty after a good kick, enforced on the kickoff, leaves the field goal
        self.assertEqual(score_event("Field Goal Good", True, "Max Gilbert 37 yd FG GOOD East Tennessee State "
                                                               "Penalty, unsportsmanlike conduct (M) to the 50").points, 3)

    def test_return_with_written_try(self):
        ev = score_event("Fumble Recovery (Opponent)", True, "Steve Angeli run for a loss of 7 yards Steve Angeli "
                         "fumbled, recovered by TENN Colton Hood , return for 22 yds (Max Gilbert KICK)")
        self.assertEqual((ev.side, ev.points), ("defense", 7))
        # A flagged fumble return with no try and no "TD" is not a score
        self.assertIsNone(score_event("Uncategorized", True, "X fumbled, forced by Y, recovered by Z, Z return for 5"))
        # Recovered and returned by the offense itself: the type's side (offense), not the defense
        ev = score_event("Uncategorized", True, "J. Hoover pass to J. Manjack IV for 44 yds for a 1ST down, J. Hoover "
                         "fumbled, forced by J. Sanks, recovered by J. Dwyer, J. Dwyer returned for a TD (N KICK)")
        self.assertEqual((ev.side, ev.points), ("offense", 7))

    def test_safety_goes_to_the_team_not_kicking_off_next(self):
        plays = [{"offense_id": 2294, "defense_id": 158, "play_type": "Safety", "scoring": True, "text": "Team Safety"},
                 {"offense_id": 158, "defense_id": 2294, "play_type": "Kickoff", "scoring": False, "text": "kickoff"}]
        after, events = derive_running_score(plays, home_id=158)
        self.assertEqual((after[-1], events[0]["team_id"]), ((0, 2), 2294))
        # No kickoff follows: the defense, as before
        after, _ = derive_running_score(plays[:1], home_id=158)
        self.assertEqual(after[-1], (2, 0))

    def test_return_touchdown_wiped_by_the_returning_teams_foul(self):
        text = ("Ben Mahen punt for 52 yds , Marcellus Barnes Jr. returns for 76 yds for a TD SMU Penalty, "
                "Offensive Holding (J) to the ETAM 0")
        self.assertTrue(wiped_by_own_foul(text, ["SMU"]))
        self.assertFalse(wiped_by_own_foul(text, ["East Texas A&M"]))
        self.assertFalse(wiped_by_own_foul("returns for 60 yds for a TD SMU Penalty, (Yards) declined", ["SMU"]))
        self.assertFalse(wiped_by_own_foul("for a TD SMU Penalty, UNS: Unsportsmanlike Conduct (X)", ["SMU"]))
        plays = [{"offense_id": 1, "defense_id": 2, "play_type": "Punt", "scoring": True, "text": text}]
        self.assertEqual(derive_running_score(plays, 2, {2: ["SMU"]})[0][-1], (0, 0))
        self.assertEqual(derive_running_score(plays, 2)[0][-1], (6, 0))       # without names: unchanged
        # An offensive touchdown with the scorer's own dead-ball foul stands
        plays = [{"offense_id": 2, "defense_id": 1, "play_type": "Rushing Touchdown", "scoring": True,
                  "text": "S run for 2 yds for a TD SMU Penalty, UNS: Unsportsmanlike Conduct (S) (K KICK)"}]
        self.assertEqual(derive_running_score(plays, 2, {2: ["SMU"]})[0][-1], (7, 0))

    def test_non_espn_ids(self):
        self.assertTrue(D.is_espn_id("401752692103915401"))
        self.assertFalse(D.is_espn_id(-22444))
        self.assertFalse(D.is_espn_id(None))


class ClassifyFlaggedTests(SimpleTestCase):
    class G:
        home_points, away_points = 14, 0

    KICK = "A run for 2 yds for a TD (K KICK)"

    def plays(self, rows, text=KICK):
        return [{"espn_id": i, "period": per, "clock": clk, "score_points": pts, "score_team_id": team,
                 "_by_fields": bf, "play_text": text} for i, per, clk, pts, team, bf in rows]

    def listed(self, rows):
        out, h = [], 0
        for i, per, clk, pts in rows:
            h += pts
            out.append({"id": i, "team_id": 10, "points": pts, "home": h, "away": 0, "backwards": False,
                        "period": per, "clock": clk})
        return out

    def test_causes(self):
        slist = self.listed([(1, 1, 600, 7), (2, 2, 300, 7)])
        # A listed score missing from both sources, everything else agrees: source-side, CFBD stored
        p = self.plays([(1, 1, 600, 7, 10, False)])
        res = D.classify_flagged(self.G, slist, {"cfbd": p, "espn": p})
        self.assertEqual((res["cause"], res["source_side"], res["store"]), (D.CAUSE_MISSING, True, "cfbd"))
        # CFBD's text gets a listed play wrong (parser); ESPN only lacks a play: ESPN is stored, source-side
        cfbd = self.plays([(1, 1, 600, 6, 10, False)])
        res = D.classify_flagged(self.G, slist, {"cfbd": cfbd, "espn": p})
        self.assertEqual((res["source_side"], res["store"]), (True, "espn"))
        # Only a text-scored mismatch: the parser's
        res = D.classify_flagged(self.G, slist, {"cfbd": self.plays([(1, 1, 600, 6, 10, False),
                                                                      (2, 2, 300, 7, 10, False)])})
        self.assertEqual((res["cause"], res["source_side"]), (D.CAUSE_PARSER, False))
        # ESPN's own fields credit a listed play differently from its list: source-side
        res = D.classify_flagged(self.G, slist, {"espn": self.plays([(1, 1, 600, 7, 10, True),
                                                                      (2, 2, 300, 8, 10, True)])})
        self.assertEqual((res["cause"], res["store"]), (D.CAUSE_CONTRADICTS, "espn"))
        # List ids that are not play ids: matched by period + clock + team
        res = D.classify_flagged(self.G, self.listed([(91, 1, 600, 7), (92, 2, 300, 7)]),
                                 {"cfbd": self.plays([(1, 1, 600, 7, 10, False)])})
        self.assertEqual((res["cause"], res["detail"]["cfbd"]["missing"], res["detail"]["cfbd"]["extra"]),
                         (D.CAUSE_MISSING, [92], []))
        # No plays; a list that does not sum to the final
        self.assertEqual(D.classify_flagged(self.G, slist, {})["cause"], D.CAUSE_NO_PLAYS)
        self.assertEqual(D.classify_flagged(self.G, self.listed([(1, 1, 600, 7)]), {"cfbd": p})["cause"],
                         D.CAUSE_LIST_FINAL)


class PassBarTests(SimpleTestCase):
    """2025 on: 1.5% cap (Dec 11). 2014-2024: no cap, stop above 10% (Dec 12). Every season: zero parser."""

    def flags(self, k, parser=0):
        return [{"source_side": True}] * k + [{"source_side": False}] * parser

    def test_cap_from_2025(self):
        self.assertTrue(D.pass_bar(2025, 934, self.flags(13))["passed"])
        self.assertFalse(D.pass_bar(2026, 901, self.flags(14))["passed"])

    def test_no_cap_before_2025_but_stop_above_ten_percent(self):
        self.assertTrue(D.pass_bar(2024, 919, self.flags(64))["passed"])
        self.assertTrue(D.pass_bar(2014, 900, self.flags(90))["passed"])
        self.assertFalse(D.pass_bar(2014, 900, self.flags(91))["passed"])

    def test_any_parser_failure_fails_every_season(self):
        for season in (2014, 2024, 2025):
            self.assertFalse(D.pass_bar(season, 900, self.flags(0, parser=1))["passed"])


class FlagsByTeamTests(SimpleTestCase):
    def test_each_side_counts_once(self):
        class T:
            def __init__(self, school):
                self.school = school

        class G:
            def __init__(self, h, a):
                self.home_team, self.away_team = T(h), T(a)

        games = {1: G("A", "B"), 2: G("A", "C"), 3: G("C", "A")}
        got = D.flags_by_team([{"espn_id": 1}, {"espn_id": 2}, {"espn_id": 3}], games)
        self.assertEqual(got, {"A": 3, "B": 1, "C": 2})


class DuplicateTouchdownTests(SimpleTestCase):
    """A touchdown repeated as a second row (same period, clock, drive, team) counts once (2022 week 2)."""

    def row(self, text, typ="Passing Touchdown", clock=806, drive=7, off=10, de=20, espn=None):
        r = {"offense_id": off, "defense_id": de, "play_type": typ, "scoring": True, "text": text,
             "period": 3, "clock": clock, "drive": drive}
        if espn is not None:
            r["espn"] = espn
        return r

    def test_gamebook_and_summary_rows_count_once(self):
        rows = [self.row("Noah Kim pass complete to Tre Mosley for 16 yds for a TD (Jack Stone KICK)"),
                self.row("Tre Mosley 16 Yd pass from Noah Kim (Jack Stone Kick)")]
        after, events = derive_running_score(rows, home_id=10)
        self.assertEqual((after, len(events)), ([(7, 0), (7, 0)], 1))
        td = {"scoring_type": "TD", "pat_id": 61, "pat_value": 1, "end_team_id": 10}
        after, _ = derive_running_score([dict(r, espn=td) for r in rows], home_id=10)
        self.assertEqual(after[-1], (7, 0))

    def test_duplicate_adds_only_the_try_the_first_lacked(self):
        rows = [self.row("Eli Sawyer pass complete to Ivan Drobocky for 13 yds for a TD"),
                self.row("Ivan Drobocky 13 Yd pass from Eli Sawyer (Mateo Rengifo Kick)")]
        self.assertEqual(derive_running_score(rows, home_id=10)[0][-1], (7, 0))

    def test_overtime_touchdowns_on_one_drive_both_score(self):
        # Stanford @ UCLA 2020: both sources put every overtime score on one drive at clock 0 in period 5
        rows = [self.row("Greg Dulcich 21 Yd pass from Chase Griffin (Nicholas Barr-Mira Kick)", clock=0, drive=23),
                self.row("C. Griffin pass,to K. Philips for 21 yds for a TD, (Two-point Conversion failed)",
                         clock=0, drive=23),
                self.row("Simi Fehoko 14 Yd pass from Davis Mills (Jet Toner Kick)", clock=0, drive=23, off=20, de=10),
                self.row("Davis Mills pass complete to Simi Fehoko for 14 yds for a TD ( KICK)", clock=0, drive=23,
                         off=20, de=10)]
        rows = [dict(r, period=5) for r in rows]
        self.assertEqual(derive_running_score(rows, home_id=10)[0][-1], (13, 7))
        # In regulation the same key alone marks a repeat, even when the rows disagree on yardage
        # (Oklahoma @ Texas Tech 2020: "Mikey Henderson run for 4 yds" and "... run for 3 yds")
        reg = [self.row("Mikey Henderson run for 4 yds for a TD (Gabe Brkic KICK)", "Rushing Touchdown"),
               self.row("Mikey Henderson run for 3 yds for a TD", "Rushing Touchdown")]
        self.assertEqual(derive_running_score(reg, home_id=10)[0][-1], (7, 0))

    def test_same_td_text(self):
        from cfb.pbp_score import same_td_text
        self.assertTrue(same_td_text("Tre Mosley 16 Yd pass from Noah Kim (Jack Stone Kick)",
                                     "N. Kim pass,to T. Mosley for 16 yds for a TD, (J. Stone KICK)"))
        self.assertFalse(same_td_text("Greg Dulcich 21 Yd pass from Chase Griffin (Nicholas Barr-Mira Kick)",
                                      "Chase Griffin pass complete to Kyle Philips for 21 yds for a TD"))
        self.assertTrue(same_td_text("Lideatrick Griffin 100 Yd Kickoff Return (Brandon Ruiz Kick)",
                                     "Trenton Gill kickoff 65 yards, Lideatrick Griffin returns 100 yards to NCS00, "
                                     "TOUCHDOWN (Brandon Ruiz Kick)"))
        self.assertFalse(same_td_text("Isaiah Sanders 3 Yd Run (Jet Toner Kick)",
                                      "Simi Fehoko 14 Yd pass from Davis Mills (Jet Toner Kick)"))

    def test_different_clock_drive_or_team_still_scores(self):
        a = self.row("A 5 Yd Run (K Kick)", typ="Rushing Touchdown")
        for b in (dict(a, clock=700), dict(a, drive=8), self.row("B 5 Yd Run (K Kick)", "Rushing Touchdown",
                                                                 off=20, de=10)):
            self.assertEqual(sum(derive_running_score([a, b], home_id=10)[0][-1]), 14)
        # No drive or clock: never treated as a duplicate
        self.assertEqual(derive_running_score([dict(a, drive=None), dict(a, drive=None)], home_id=10)[0][-1], (14, 0))


class SkipNoPlaysTests(SimpleTestCase):
    """Pre-ruling after 2022: over the 10% stop only by no-plays games where CFBD has only its other feed ->
    skip the season (write nothing, go on); anything else stops."""

    def flags(self, missing, no_plays, parser=0, odd=0):
        out = [{"espn_id": i, "cause": D.CAUSE_MISSING, "source_side": True} for i in range(missing)]
        out += [{"espn_id": 1000 + i, "cause": D.CAUSE_NO_PLAYS, "source_side": True} for i in range(no_plays)]
        out += [{"espn_id": 2000 + i, "cause": D.CAUSE_PARSER, "source_side": False} for i in range(parser)]
        out += [{"espn_id": 3000 + i, "cause": "source: something new", "source_side": True} for i in range(odd)]
        return out

    def run_rule(self, season, flags, neg_games):
        bar = D.pass_bar(season, 900, flags)
        return bar, D.skip_no_plays(season, bar, flags, {g: 50 for g in neg_games})

    def test_excess_all_other_feed_no_plays_skips(self):
        flags = self.flags(80, 20)
        bar, skip = self.run_rule(2021, flags, range(1000, 1020))
        self.assertFalse(bar["passed"])
        self.assertTrue(skip["skip"])
        self.assertEqual((skip["no_plays"], skip["flagged_without_them"]), (20, 80))

    def test_excess_not_covered_stops(self):
        # 95 other flags alone are over the limit (90)
        self.assertFalse(self.run_rule(2021, self.flags(95, 20), range(1000, 1020))[1]["skip"])
        # no-plays games where CFBD has nothing at all do not count toward the excess
        self.assertFalse(self.run_rule(2021, self.flags(80, 20), [])[1]["skip"])

    def test_parser_or_new_cause_stops(self):
        self.assertFalse(self.run_rule(2021, self.flags(80, 20, parser=1), range(1000, 1020))[1]["skip"])
        self.assertFalse(self.run_rule(2021, self.flags(80, 20, odd=1), range(1000, 1020))[1]["skip"])

    def test_never_from_2025_and_never_when_passed(self):
        self.assertFalse(self.run_rule(2025, self.flags(10, 20), range(1000, 1020))[1]["skip"])
        self.assertFalse(self.run_rule(2021, self.flags(10, 5), range(1000, 1005))[1]["skip"])


class ClassifyDec13Tests(SimpleTestCase):
    """Dec 13 ruling: ids carrying different plays (>= 3), touchdown try missing from the source's text,
    +0 listed entries skipped, listed side judged by score movement."""

    class G:
        home_points, away_points = 21, 0

    def summary(self, rows):
        # rows: (id, period, clock, listed espn team, home, away)
        return {"scoringPlays": [{"id": str(i), "period": {"number": per}, "clock": {"displayValue": clk},
                                  "team": {"id": str(t)}, "homeScore": h, "awayScore": a}
                                 for i, per, clk, t, h, a in rows]}

    def play(self, i, per, pts, team, text="A run for 2 yds for a TD (K KICK)"):
        return {"espn_id": i, "period": per, "clock": 600, "score_points": pts, "score_team_id": team,
                "_by_fields": False, "play_text": text}

    def test_side_from_score_movement_and_zero_entries(self):
        sl = D.espn_scoring_list(self.summary([(1, 1, "10:00", 200, 7, 0), (2, 2, "0:03", 200, 7, 3),
                                               (3, 2, "0:00", 200, 7, 3)]), {100: 10, 200: 20}, 10, 20)
        self.assertEqual([(e["team_id"], e["listed_team_id"], e["zero"]) for e in sl],
                         [(10, 20, False), (20, 20, False), (20, 20, True)])

    def test_zero_entry_not_missing(self):
        sl = D.espn_scoring_list(self.summary([(1, 1, "10:00", 100, 7, 0), (2, 1, "10:00", 100, 7, 0)]),
                                 {100: 10, 200: 20}, 10, 20)
        items = D._source_items(sl, [self.play(1, 1, 7, 10)])
        self.assertEqual((items["missing"], items["wrong"], items["extra"]), ([], [], []))

    def test_try_missing_from_text(self):
        sl = D.espn_scoring_list(self.summary([(1, 1, "10:00", 100, 7, 0), (2, 2, "10:00", 100, 14, 0),
                                               (3, 3, "10:00", 100, 21, 0)]), {100: 10, 200: 20}, 10, 20)
        plays = [self.play(1, 1, 7, 10), self.play(2, 2, 6, 10, "A pass complete to B for 31 yds for a TD"),
                 self.play(3, 3, 7, 10)]
        res = D.classify_flagged(self.G, sl, {"cfbd": plays})
        self.assertEqual((res["cause"], res["source_side"], len(res["detail"]["cfbd"]["try_missing"])),
                         (D.CAUSE_TRY_MISSING, True, 1))
        # The same 6 with a try written in the text is the parser's
        plays[1] = self.play(2, 2, 6, 10, "A pass complete to B for 31 yds for a TD (K KICK)")
        self.assertEqual(D.classify_flagged(self.G, sl, {"cfbd": plays})["cause"], D.CAUSE_PARSER)

    def test_ids_carry_different_plays(self):
        sl = D.espn_scoring_list(self.summary([(1, 1, "10:00", 100, 7, 0), (2, 1, "5:00", 100, 14, 0),
                                               (3, 1, "1:00", 100, 21, 0)]), {100: 10, 200: 20}, 10, 20)
        three = [self.play(1, 2, 7, 20), self.play(2, 3, 7, 10), self.play(3, 4, 7, 10)]
        res = D.classify_flagged(self.G, sl, {"cfbd": three})
        self.assertEqual((res["cause"], res["source_side"], len(res["detail"]["cfbd"]["id_mismatch"])),
                         (D.CAUSE_ID_MISMATCH, True, 3))
        # Two are not enough: the unexplained wrong side stays the parser's
        two = [self.play(1, 2, 7, 20), self.play(2, 3, 7, 10), self.play(3, 1, 7, 10)]
        self.assertEqual(D.classify_flagged(self.G, sl, {"cfbd": two})["cause"], D.CAUSE_PARSER)


class RosterRuleTests(SimpleTestCase):
    """Dec 13 ruling: an athlete id CFBD lists for both teams of a game keeps the side whose season roster
    lists it; both rows drop when neither or both rosters list it."""

    def test_rule(self):
        parsed = [(1, 10, 7, {}), (1, 20, 7, {}),      # roster: 7 at 10 only -> keep 10
                  (2, 10, 8, {}), (2, 20, 8, {}),      # roster: 8 at both -> drop both
                  (3, 10, 9, {}), (3, 20, 9, {}),      # not on either roster -> drop both
                  (3, 10, 5, {})]                      # one side only: untouched
        kept, cases = D.resolve_both_teams(parsed, {7: {10}, 8: {10, 20}})
        self.assertEqual(sorted((g, t, pid) for g, t, pid, _ in kept), [(1, 10, 7), (3, 10, 5)])
        self.assertEqual([(c["athlete"], c["kept"], c["dropped"]) for c in cases], [(7, 10, 1), (8, None, 2), (9, None, 2)])
        self.assertEqual(sum(c["rows"] for c in cases), 6)

    def test_roster_team_ids(self):
        rows = [{"id": 7, "team": "Houston"}, {"id": 7, "team": "Tulsa"}, {"id": -1, "team": "Tulsa"},
                {"id": 8, "team": "Nowhere"}]
        self.assertEqual(D.roster_team_ids(rows, {"Houston": 1, "Tulsa": 2}), {7: {1, 2}})


class ListBackwardsTests(SimpleTestCase):
    """Dec 13 ruling: ESPN's list going backwards is filed under CAUSE_CONTRADICTS (evidence: list_backwards)."""

    def test_backwards_filed_as_contradicts(self):
        class G:
            home_points, away_points = 7, 0
        slist = [{"id": 1, "team_id": 10, "listed_team_id": 10, "points": 7, "zero": False, "home": 7, "away": 0,
                  "backwards": False, "period": 1, "clock": 600},
                 {"id": 2, "team_id": 10, "listed_team_id": 10, "points": 7, "zero": False, "home": 14, "away": 0,
                  "backwards": False, "period": 1, "clock": 300},
                 {"id": 3, "team_id": 10, "listed_team_id": 10, "points": None, "zero": False, "home": 7, "away": 0,
                  "backwards": True, "period": 1, "clock": 300}]
        plays = [{"espn_id": i, "period": 1, "clock": c, "score_points": 7, "score_team_id": 10, "_by_fields": True,
                  "play_text": ""} for i, c in ((1, 600), (2, 300), (3, 300))]
        res = D.classify_flagged(G, slist, {"espn": plays})
        self.assertEqual((res["cause"], res["source_side"], res["detail"]["espn"]["list_backwards"]),
                         (D.CAUSE_CONTRADICTS, True, True))


class SplitEntryTests(SimpleTestCase):
    """Dec 13 ruling: a list entry where both sides gain is split per side; an unmatched gain is a listed scoring
    play missing (NMSU @ New Mexico 2017: a defensive two-point return folded into the next touchdown's entry)."""

    def test_split_and_missing(self):
        class G:
            home_points, away_points = 2, 13
        summary = {"scoringPlays": [
            {"id": "1", "period": {"number": 1}, "clock": {"displayValue": "12:56"}, "team": {"id": "200"},
             "homeScore": 0, "awayScore": 6},
            {"id": "2", "period": {"number": 1}, "clock": {"displayValue": "4:25"}, "team": {"id": "200"},
             "homeScore": 2, "awayScore": 13}]}
        sl = D.espn_scoring_list(summary, {100: 10, 200: 20}, 10, 20)
        self.assertEqual([(e["id"], e["team_id"], e["points"], e.get("split", False)) for e in sl],
                         [(1, 20, 6, False), (2, 10, 2, True), (2, 20, 7, True)])
        plays = [{"espn_id": 1, "period": 1, "clock": 776, "score_points": 6, "score_team_id": 20, "_by_fields": False,
                  "play_text": "A pass complete to B for 30 yds for a TD (C fumbled)"},
                 {"espn_id": 2, "period": 1, "clock": 265, "score_points": 7, "score_team_id": 20, "_by_fields": False,
                  "play_text": "A pass complete to D for 81 yds for a TD (K KICK)"}]
        # After the list has gone backwards, a both-sides entry re-adds what was reversed: not split
        back = {"scoringPlays": summary["scoringPlays"][:1] + [
            {"id": "5", "period": {"number": 1}, "clock": {"displayValue": "5:00"}, "team": {"id": "200"},
             "homeScore": 0, "awayScore": 0}] + [dict(summary["scoringPlays"][1])]}
        sl_back = D.espn_scoring_list(back, {100: 10, 200: 20}, 10, 20)
        self.assertEqual([(e["id"], e["points"], e.get("split", False)) for e in sl_back],
                         [(1, 6, False), (5, None, False), (2, None, False)])
        res = D.classify_flagged(G, sl, {"cfbd": plays})
        self.assertEqual((res["cause"], res["source_side"], res["detail"]["cfbd"]["missing"],
                          res["detail"]["cfbd"]["wrong"], res["detail"]["cfbd"]["id_mismatch"]),
                         (D.CAUSE_MISSING, True, [2], [], []))
