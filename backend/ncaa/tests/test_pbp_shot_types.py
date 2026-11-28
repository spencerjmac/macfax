"""
sync_ncaa_pbp counts field goals for both ESPN shot-type formats.

Through 2019-20 ESPN prefixed shot types with the point value (20558 two-point JumpShot, 30558 Three
Point Jump Shot, 20572 LayUpShot, 20574 DunkShot); since then they are the bare ids (558, 572, 574).
Only the bare ids were matched, so 2014-15 to 2018-19 stints had no field goals (2019-20: 27%) and
possessions (FGA + 0.44 FTA + TOV - ORB) were far too low.
"""
from django.test import SimpleTestCase

from ncaa.management.commands.sync_ncaa_pbp import _classify_play, reconstruct_stints


def play(type_id, text, made, team="1", type_text="JumpShot", **kw):
    return {"type": {"id": type_id, "text": type_text}, "text": text, "scoringPlay": made, "team": {"id": team}, **kw}


class ShotTypeTests(SimpleTestCase):
    def test_bare_ids(self):
        self.assertEqual(_classify_play(play("558", "X made Jumper.", True)), ("fgm2", "1"))
        self.assertEqual(_classify_play(play("558", "X made Three Point Jumper.", True)), ("fgm3", "1"))
        self.assertEqual(_classify_play(play("572", "X missed Layup.", False, type_text="LayUpShot")), ("fga_miss", "1"))

    def test_prefixed_ids(self):
        self.assertEqual(_classify_play(play("20558", "Deng Adel missed Jumper.", False)), ("fga_miss", "1"))
        self.assertEqual(_classify_play(play("20572", "Donovan Mitchell made Layup.", True, type_text="LayUpShot")), ("fgm2", "1"))
        self.assertEqual(_classify_play(play("20574", "X made Dunk.", True, type_text="DunkShot")), ("fgm2", "1"))
        # the 3 prefix marks a three even when the text doesn't say so
        self.assertEqual(_classify_play(play("30558", "X made Jumper.", True, type_text="Three Point Jump Shot")), ("fgm3", "1"))
        self.assertEqual(_classify_play(play("30558", "X missed Three Point Jumper.", False, type_text="Three Point Jump Shot")), ("fga_miss", "1"))

    def test_other_ids_are_not_shots(self):
        self.assertIsNone(_classify_play(play("20519", "foul", False, type_text="PersonalFoul")))
        self.assertIsNone(_classify_play(play("40558", "?", True)))
        self.assertEqual(_classify_play(play("540", "X made Free Throw.", True, type_text="MadeFreeThrow")), ("ftm", "1"))

    def test_stints_count_prefixed_field_goals(self):
        starters = {f"h{i}": "1" for i in range(5)} | {f"a{i}": "2" for i in range(5)}
        ids = {k: k for k in starters}
        plays = [
            play("20558", "h0 made Jumper.", True, team="1", homeScore=2, awayScore=0, period={"number": 1},
                 clock={"displayValue": "19:30"}),
            play("30558", "a0 missed Three Point Jumper.", False, team="2", type_text="Three Point Jump Shot",
                 homeScore=2, awayScore=0, period={"number": 1}, clock={"displayValue": "19:00"}),
            {"type": {"id": "412", "text": "End Period"}, "text": "End of 1st half", "period": {"number": 1},
             "clock": {"displayValue": "0:00"}, "homeScore": 2, "awayScore": 0},
        ]
        stints = reconstruct_stints(plays, starters, "1", "2", ids, {"1": "1", "2": "2"})
        home = [s for s in stints if s["team"] == "1"]
        self.assertTrue(home)
        self.assertEqual({(s["team_fgm"], s["team_fga"], s["opp_fga"]) for s in home}, {(1, 1, 1)})
