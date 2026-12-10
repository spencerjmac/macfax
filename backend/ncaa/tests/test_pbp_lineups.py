"""
Lineups in clock order, TipShot field goals, the slim plays (GamePlay rows) and lineup intervals with counted
possessions (ncaa/lineups.py).

- ESPN appends late-entered substitutions with a high sequenceNumber but their real clock: lineups are rebuilt
  in clock order (period, clock counting down, end markers last, then sequenceNumber), so a basket after a
  late-entered sub belongs to the player who came in.
- TipShot (437, and 20437 through 2019-20) is a field-goal attempt.
- The plays' rows rebuild the same on-court seconds as the stints, and each possession and point falls in one
  interval: on court plus off court equals the team's total for every player.
"""
from collections import Counter

from django.test import SimpleTestCase

from ncaa.lineups import lineup_intervals, on_off
from ncaa.management.commands.sync_ncaa_pbp import (
    _classify_play, game_play_rows, lineup_play_key, play_event, reconstruct_stints,
)
from ncaa.models import GamePlay

E = GamePlay.Event
STARTERS = {f"h{i}": "1" for i in range(5)} | {f"a{i}": "2" for i in range(5)}
IDS = {k: k for k in list(STARTERS) + ["h5", "h6", "a5"]}


def play(seq, period, clock, type_id, text="", team=None, made=False, value=0, hs=0, as_=0, who=()):
    p = {"sequenceNumber": str(seq), "period": {"number": period}, "clock": {"displayValue": clock},
         "type": {"id": type_id, "text": text}, "text": text, "scoringPlay": made, "homeScore": hs, "awayScore": as_,
         "participants": [{"athlete": {"id": w}} for w in who]}
    if team:
        p["team"] = {"id": team}
    if made:
        p["scoreValue"] = value
    return p


def shot(seq, period, clock, team, who, made, hs, as_, type_id="558", text="Jumper"):
    return play(seq, period, clock, type_id, f"{who} {'made' if made else 'missed'} {text}.", team, made,
                2 if made else 0, hs, as_, (who,))


def sub(seq, period, clock, team, who, into, hs, as_):
    return play(seq, period, clock, "584", f"{who} subbing {'in' if into else 'out'} for X", team, hs=hs, as_=as_,
                who=(who,))


def end(seq, period, hs, as_, game_end=False):
    return play(seq, period, "0:00", "402" if game_end else "412", "End", hs=hs, as_=as_)


# A game whose substitutions h0 -> h5 at 15:00 were entered late (after the 10:00 basket in the feed)
GAME = [
    shot(1, 1, "19:00", "1", "h1", True, 2, 0),
    shot(2, 1, "18:30", "2", "a1", False, 2, 0),
    play(3, 1, "18:28", "587", "h2 Defensive Rebound.", "1", who=("h2",), hs=2),
    play(4, 1, "17:00", "437", "h3 made Tip Shot.", "1", True, 2, 4, 0, ("h3",)),
    shot(5, 1, "10:00", "1", "h5", True, 6, 0),
    sub(6, 1, "15:00", "1", "h0", False, 4, 0),
    sub(7, 1, "15:00", "1", "h5", True, 4, 0),
    play(8, 1, "9:40", "598", "a2 Lost Ball Turnover.", "2", who=("a2",), hs=6),
    end(9, 1, 6, 0),
    shot(10, 2, "19:30", "2", "a3", True, 6, 2),
    sub(11, 2, "12:00", "1", "h1", False, 6, 2),
    sub(12, 2, "12:00", "1", "h6", True, 6, 2),
    play(13, 2, "11:50", "540", "h6 made Free Throw.", "1", True, 1, 7, 2, ("h6",)),
    play(14, 2, "11:50", "540", "h6 missed Free Throw.", "1", False, 0, 7, 2, ("h6",)),
    play(15, 2, "11:48", "586", "h6 Offensive Rebound.", "1", who=("h6",), hs=7, as_=2),
    shot(16, 2, "11:40", "1", "h6", False, 7, 2),
    play(17, 2, "11:38", "587", "a4 Defensive Rebound.", "2", who=("a4",), hs=7, as_=2),
    shot(18, 2, "11:20", "2", "a4", True, 7, 4),
    end(20, 2, 7, 4),
    play(19, 2, "0:00", "558", "a0 made Jumper.", "2", True, 2, 7, 6, ("a0",)),   # entered after the end marker
    end(21, 2, 7, 6, game_end=True),
]


def stint_secs(stints):
    out = Counter()
    for s in stints:
        out[s["player"]] += s["secs_on"]
    return out


class ClockOrderTests(SimpleTestCase):
    def test_tip_shots_are_field_goal_attempts(self):
        self.assertEqual(_classify_play(play(1, 1, "1:00", "437", "X made Tip Shot.", "1", True, 2)), ("fgm2", "1"))
        self.assertEqual(_classify_play(play(1, 1, "1:00", "437", "X missed Tip Shot.", "1")), ("fga_miss", "1"))
        self.assertEqual(_classify_play(play(1, 1, "1:00", "20437", "X made Tip Shot.", "1", True, 2)), ("fgm2", "1"))

    def test_key_puts_late_entries_at_their_clock_and_end_markers_last(self):
        order = [p["sequenceNumber"] for p in sorted(GAME, key=lineup_play_key)]
        self.assertLess(order.index("6"), order.index("5"))      # the 15:00 sub before the 10:00 basket
        self.assertEqual(order[-3:], ["19", "20", "21"])         # the late 0:00 basket inside period 2

    def test_late_sub_credits_the_player_who_came_in(self):
        stints = reconstruct_stints(GAME, STARTERS, "1", "2", IDS, {"1": "1", "2": "2"})
        h0 = [s for s in stints if s["player"] == "h0"]
        h5 = [s for s in stints if s["player"] == "h5" and s["period"] == 1]
        self.assertEqual([(s["clock_start_secs"], s["clock_end_secs"]) for s in h0], [(1200, 900)])
        self.assertEqual((h0[0]["team_fgm"], h0[0]["team_fga"], h0[0]["pts_scored"]), (2, 2, 4))   # incl. the tip
        self.assertEqual((h5[0]["team_fgm"], h5[0]["pts_scored"]), (1, 2))                        # the 10:00 basket
        # every second of both periods has exactly five per side
        secs = stint_secs(stints)
        self.assertEqual(sum(v for k, v in secs.items() if k.startswith("h")), 5 * 2400)
        self.assertEqual(sum(v for k, v in secs.items() if k.startswith("a")), 5 * 2400)
        # the period's first play (a basket) and the basket entered after the end marker count for the floor
        a0 = [s for s in stints if s["player"] == "a0" and s["period"] == 2]
        self.assertEqual(a0[0]["pts_scored"], 6)


class PlayRowsTests(SimpleTestCase):
    def rows(self, same=True):
        return game_play_rows(GAME, STARTERS, "1", "2", IDS, {"1": "T1", "2": "T2"}, same)

    def test_starters_first_then_plays_in_lineup_order(self):
        rows = self.rows()
        self.assertEqual([r["seq"] for r in rows], list(range(1, len(GAME) + 11)))
        self.assertEqual([r["player"] for r in rows[:10]], [f"h{i}" for i in range(5)] + [f"a{i}" for i in range(5)])
        self.assertEqual({r["event"] for r in rows[:10]}, {E.STARTER})
        self.assertEqual([r["event"] for r in rows[10:16]],
                         [E.MADE_2, E.MISSED_2, E.DEF_REBOUND, E.MADE_2, E.SUB_OUT, E.SUB_IN])
        self.assertEqual(rows[13]["points"], 2)
        self.assertEqual((rows[-1]["event"], rows[-2]["event"]), (E.END_GAME, E.END_PERIOD))

    def test_scores_follow_the_games_orientation(self):
        last = self.rows(same=True)[-1]
        self.assertEqual((last["home_score"], last["away_score"]), (7, 6))
        last = self.rows(same=False)[-1]
        self.assertEqual((last["home_score"], last["away_score"]), (6, 7))

    def test_events(self):
        self.assertEqual(play_event(play(1, 1, "1:00", "558", "X missed Three Point Jumper.", "1")), E.MISSED_3)
        self.assertEqual(play_event(play(1, 1, "1:00", "30558", "X missed Jumper.", "1")), E.MISSED_3)
        self.assertEqual(play_event(play(1, 1, "1:00", "558", "X made Three Point Jumper.", "1", True, 3)), E.MADE_3)
        self.assertEqual(play_event(play(1, 1, "1:00", "519", "Foul on X.", "1")), E.OTHER)
        self.assertEqual(play_event(play(1, 1, "1:00", "598", "X Lost Ball Turnover.", "1")), E.TURNOVER)


class IntervalTests(SimpleTestCase):
    def setUp(self):
        rows = game_play_rows(GAME, STARTERS, "1", "2", IDS, {"1": 1, "2": 2}, True)
        self.rows = [dict(r, team_id=r["team"], player_id=r["player"]) for r in rows]
        self.ivs = lineup_intervals(self.rows, 1, 2)

    def test_intervals_cover_the_game_with_five_a_side(self):
        self.assertEqual(sum(iv["secs"] for iv in self.ivs), 2400)
        self.assertTrue(all(len(iv["lineup"][t]) == 5 for iv in self.ivs for t in (1, 2)))
        self.assertEqual([(iv["period"], iv["clock_start"], iv["clock_end"]) for iv in self.ivs],
                         [(1, 1200, 900), (1, 900, 0), (2, 1200, 720), (2, 720, 0)])

    def test_seconds_match_the_stints(self):
        stints = reconstruct_stints(GAME, STARTERS, "1", "2", IDS, {"1": 1, "2": 2})
        from_ivs = Counter()
        for iv in self.ivs:
            for t in (1, 2):
                for p in iv["lineup"][t]:
                    from_ivs[p] += iv["secs"]
        self.assertEqual(from_ivs, stint_secs(stints))

    def test_possessions_are_counted(self):
        # home: 19:00 make; 18:28 rebound; 10:00 (after a 17:00 tip); p2 11:50 FTs; away: 18:30, 9:40, p2 19:30, 11:38
        poss = Counter()
        for iv in self.ivs:
            poss.update(iv["poss"])
        self.assertEqual(poss, Counter({1: 3, 2: 4}))
        self.assertEqual([iv["poss"] for iv in self.ivs],
                         [{1: 2, 2: 1}, {1: 0, 2: 1}, {1: 0, 2: 1}, {1: 1, 2: 1}])
        pts = Counter()
        for iv in self.ivs:
            pts.update(iv["pts"])
        self.assertEqual(pts, Counter({1: 7, 2: 6}))
        box = Counter()
        for iv in self.ivs:
            box.update(iv["box"][1])
        self.assertEqual((box["fga"], box["fgm"], box["fta"], box["ftm"], box["oreb"], box["dreb"]), (4, 3, 2, 1, 1, 1))

    def test_on_plus_off_equals_the_team(self):
        for player in ("h0", "h1", "h5", "h6", "a0"):
            team = 1 if player.startswith("h") else 2
            split = on_off(self.ivs, team, player)
            for k in ("secs", "poss", "opp_poss", "pts", "opp_pts"):
                self.assertEqual(split["on"][k] + split["off"][k], split["team"][k], (player, k))
        h0 = on_off(self.ivs, 1, "h0")
        self.assertEqual((h0["on"]["secs"], h0["on"]["pts"], h0["on"]["poss"]), (300, 4, 2))
