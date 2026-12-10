"""
sync_ncaa_pbp — fetch ESPN play-by-play for finished NCAA games and reconstruct
per-player lineup stints, stored in PlayerGameStint.

Prerequisites:
  sync_ncaa_player_gamelogs must have already run so that:
    - PlayerGameStats rows exist (provides starter info + DB player IDs)
    - TeamExternalId rows exist (provides ESPN team_id → Team mapping)

Algorithm per game:
  1. Fetch plays from ESPN summary endpoint (type 584 = sub, 412 = end period,
     402 = end game, others carry homeScore/awayScore for score tracking).
  2. Seed each team's on-court set from boxscore starters
     (PlayerGameStats.starter=True).
  3. Process plays in clock order (lineup_play_key: period, clock counting down, sequenceNumber):
     - Substitution "subbing out": close that player's active stint.
     - Substitution "subbing in":  open a new stint for that player.
     - End Period (412):  close all active stints; re-open same players
       for the next period.
     - End Game (402):   close all remaining stints.
  4. For every completed stint, upsert a PlayerGameStint row.
  5. Plays: every play is stored slim in GamePlay (with the starters as rows), in the same order, so
     lineups and possessions can be rebuilt without ESPN (ncaa.lineups.lineup_intervals). Replaced per game
     with the stints.
  6. Scoring events: every scoring play where exactly one side's running score rises becomes a ScoringEvent
     (points = the rise), read in the orientation espn_sides settles, stored with the running score in
     our Game's home/away order. Replaced per game on every write. compute_team_metrics turns them into
     kill shots (10-0 runs).

Stint scoring:
  homeScore / awayScore on every ESPN play reflects the cumulative score at
  that moment.  pts_scored = team_score_at_end - team_score_at_start; similarly
  for pts_allowed.  Because substitutions are dead-ball events the score does
  not change on the sub event itself.

Stint timing:
  clock.displayValue = "MM:SS" remaining in the period.
  secs_on = clock_start_secs - clock_end_secs.
  Stints are reset at every period boundary (half or OT) so no stint ever spans
  a period break.  Period-start clock: 1200 s for halves, 300 s for OT.

Usage:
    python manage.py sync_ncaa_pbp --season 2026
    python manage.py sync_ncaa_pbp --season 2026 --workers 4
    python manage.py sync_ncaa_pbp --season 2026 --limit 50 --dry-run
    python manage.py sync_ncaa_pbp --season 2026 --force
    python manage.py sync_ncaa_pbp --season 2026 --scoring-events-only   # backfill events, stints untouched
"""

import logging
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from django.core.management.base import BaseCommand
from django.db import transaction

from ncaa.models import (
    Game,
    GamePlay,
    Player,
    PlayerGameStats,
    PlayerGameStint,
    ScoringEvent,
    Team,
    TeamExternalId,
)
from ncaa.espn_event_matching import report_unresolved, resolve_games, scoreboard_day_entries
from ncaa.utils.ncaa_api import ESPNAPIClient
from ncaa.utils.player_ids import espn_player_map
from ncaa.seasons import resolve_season_year

logger = logging.getLogger(__name__)

# ESPN play type IDs
TYPE_SUBSTITUTION = "584"
TYPE_END_PERIOD   = "412"
TYPE_END_GAME     = "402"

# Period durations in seconds
HALF_SECS = 1200   # 20-minute halves
OT_SECS   = 300    # 5-minute OT periods

# Box event keys tracked per team per stint
_BOX_KEYS = ("fgm", "fga", "fg3m", "fta", "tov", "oreb", "dreb")

# ESPN type IDs for field goal attempts (all shot types). TipShot (437) was missing until 2026-12: Utah St.
# 2025-26 stints counted 2,015 team field-goal attempts against 2,101 in the box score.
_FGA_TYPE_IDS = {"558", "572", "574", "545", "549", "547", "546", "437"}


def _shot_type(type_id: str) -> tuple[str, bool] | None:
    """(base shot type id, is a three by its id) for an ESPN field-goal play type, else None.

    Through 2019-20 ESPN prefixed shot types with the shot's point value: 20558 = two-point JumpShot,
    30558 = Three Point Jump Shot, 20572 = LayUpShot, 20574 = DunkShot. Since then they are the bare
    ids (558, 572, 574). Matching only the bare ids left 2014-15 to 2018-19 stints with no field goals
    and 2019-20 (the season ESPN switched) with 27%.
    """
    if type_id in _FGA_TYPE_IDS:
        return type_id, False
    if len(type_id) == 5 and type_id[0] in "23" and type_id[1] == "0" and type_id[2:] in _FGA_TYPE_IDS:
        return type_id[2:], type_id[0] == "3"
    return None
# ESPN type ID for free throw attempts (type.text = "MadeFreeThrow" covers both made and missed)
_FTA_TYPE_ID = "540"


def _empty_box() -> dict:
    return {k: 0 for k in _BOX_KEYS}


def _classify_play(play: dict) -> tuple[str, str] | None:
    """
    Classify a single play event for box-score accumulation.
    Returns (event_key, espn_team_id) or None if not a box event.

    event_key is one of: fgm2 | fgm3 | fga_miss | ftm | fta_miss | tov | oreb | dreb

    ESPN uses numeric type.id for shot types (e.g. 558=JumpShot, 572=LayUpShot,
    574=DunkShot, 540=MadeFreeThrow) and scoringPlay=True/False for made/missed.
    Turnovers and rebounds are matched via type.text substring.
    """
    team_id = str((play.get("team") or {}).get("id", ""))
    if not team_id:
        return None

    type_id   = str((play.get("type") or {}).get("id", ""))
    type_text = (play.get("type") or {}).get("text", "").lower()
    text      = play.get("text", "").lower()
    is_made   = bool(play.get("scoringPlay", False))

    # ── Field goal attempts ───────────────────────────────────────────────────
    shot = _shot_type(type_id)
    if shot is not None:
        if is_made:
            is_three = shot[1] or "three point" in text or "three pointer" in text or "three point" in type_text
            return ("fgm3" if is_three else "fgm2", team_id)
        return ("fga_miss", team_id)

    # ── Free throw attempts ───────────────────────────────────────────────────
    # type 540 is labelled "MadeFreeThrow" but covers both made and missed
    if type_id == _FTA_TYPE_ID:
        return ("ftm" if is_made else "fta_miss", team_id)

    # ── Turnovers ─────────────────────────────────────────────────────────────
    if "turnover" in type_text:
        return ("tov", team_id)

    # ── Rebounds ──────────────────────────────────────────────────────────────
    if "rebound" in type_text:
        if "offensive" in type_text or "offensive rebound" in text:
            return ("oreb", team_id)
        if "defensive" in type_text or "defensive rebound" in text:
            return ("dreb", team_id)

    return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def play_seq_key(p):
    """Play order. sequenceNumber arrives as a string; lexicographic sort misorders plays
    ("1000" < "999") -> clock jumps -> overlapping stints (audit bug 1.3). Sort numerically,
    tolerating non-numeric values."""
    raw = p.get("sequenceNumber", "0")
    try:
        return (0, float(raw))
    except (TypeError, ValueError):
        return (1, 0.0)


def _clock_remaining(clock_str) -> float:
    """Seconds left in the period from "16:43", "0:45", "45.3" or "0:45.3"; -1 when unreadable (sorts last)."""
    try:
        parts = str(clock_str).split(":")
        return float(parts[0]) * 60 + float(parts[1]) if len(parts) == 2 else float(parts[0])
    except (TypeError, ValueError, IndexError):
        return -1.0


def lineup_play_key(p):
    """Lineup order: period, then the clock counting down, then the period's end markers, then sequenceNumber.

    ESPN appends late-entered plays (substitutions most of all) with a high sequenceNumber but their real clock;
    walking the feed in sequenceNumber order put those subs at the wrong moment and left 4 or 6 players on court
    (Task 3.1, 20 sampled 2025-26 games: 1.44% of lineup-seconds wrong, exactly five on court 98.88% -> 100% in
    clock order). End-of-period and end-of-game markers sort after every other play at 0:00 of their period, so a
    late-entered play at 0:00 still lands inside the period."""
    period = int((p.get("period") or {}).get("number") or 0)
    type_id = str((p.get("type") or {}).get("id", ""))
    end_marker = type_id in (TYPE_END_PERIOD, TYPE_END_GAME)
    return (period, -_clock_remaining((p.get("clock") or {}).get("displayValue")), end_marker, play_seq_key(p))


def scoring_play_key(p):
    """Scoring-play order: period, then game clock (counting down), then sequenceNumber. ESPN's
    sequenceNumber alone misplaces late-entered plays; the clock puts them back."""
    period = int((p.get("period") or {}).get("number") or 0)
    return (period, -_clock_remaining((p.get("clock") or {}).get("displayValue")), play_seq_key(p))


def scoring_events_from_plays(plays: list, home_espn: str, away_espn: str) -> tuple[list[dict], dict]:
    """(events, anomalies) from ESPN plays, homeScore/awayScore read as home_espn's / away_espn's score
    (pass the ids espn_sides returns).

    Only scoring plays (scoringPlay true) count, in game-clock order (scoring_play_key). ESPN appends
    late-entered plays with a high sequenceNumber but the score at their real, earlier moment: reading
    every play's score in sequence order turned each into a fake drop and a fake basket (2025-26: 13,224
    drops), and sequence order alone still misplaced late-entered scoring plays (20 short games: 70 points
    missing in sequence order, 15 in clock order). One event per scoring play: side = the running score
    that rose, points = the rise. A scoring play where both scores move or one falls (a correction) makes
    no event and resets the running score. Anomalies count those, rises above 3, rises that differ from
    the play's scoreValue, and plays whose team id is the other side.
    Each event: seq (1..n), period, clock, espn_team_id, points, home_score, away_score (plays' orientation).
    """
    events: list[dict] = []
    anomalies = {"both_changed": 0, "score_fell": 0, "rise_over_3": 0, "value_mismatch": 0, "team_mismatch": 0}
    prev_h = prev_a = 0
    for play in sorted((p for p in plays if p.get("scoringPlay")), key=scoring_play_key):
        try:
            h, a = int(play.get("homeScore")), int(play.get("awayScore"))
        except (TypeError, ValueError):
            continue
        dh, da = h - prev_h, a - prev_a
        prev_h, prev_a = h, a
        if dh == 0 and da == 0:
            continue
        if dh < 0 or da < 0:
            anomalies["score_fell"] += 1
            continue
        if dh > 0 and da > 0:
            anomalies["both_changed"] += 1
            continue
        side, pts = (home_espn, dh) if dh > 0 else (away_espn, da)
        if pts > 3:
            anomalies["rise_over_3"] += 1
        value = play.get("scoreValue")
        if isinstance(value, int) and value != pts:
            anomalies["value_mismatch"] += 1
        team = str((play.get("team") or {}).get("id", ""))
        if team in (home_espn, away_espn) and team != side:
            anomalies["team_mismatch"] += 1
        events.append({
            "seq": len(events) + 1,
            "period": int((play.get("period") or {}).get("number") or 1),
            "clock": str((play.get("clock") or {}).get("displayValue") or "")[:10],
            "espn_team_id": side,
            "points": pts,
            "home_score": h,
            "away_score": a,
        })
    return events, anomalies


_E = GamePlay.Event
_BOX_EVENT = {"fgm2": _E.MADE_2, "fgm3": _E.MADE_3, "ftm": _E.MADE_FT, "fta_miss": _E.MISSED_FT,
              "tov": _E.TURNOVER, "oreb": _E.OFF_REBOUND, "dreb": _E.DEF_REBOUND}


def play_event(play: dict) -> int:
    """GamePlay.Event for one ESPN play: the box events _classify_play counts (a miss is a two or a three by its
    type id or text), substitutions in and out, the period and game end markers; OTHER for the rest."""
    type_id = str((play.get("type") or {}).get("id", ""))
    if type_id == TYPE_SUBSTITUTION:
        text = (play.get("text") or "").lower()
        if "subbing in" in text:
            return _E.SUB_IN
        if "subbing out" in text:
            return _E.SUB_OUT
        return _E.OTHER
    if type_id == TYPE_END_PERIOD:
        return _E.END_PERIOD
    if type_id == TYPE_END_GAME:
        return _E.END_GAME
    box = _classify_play(play)
    if box is None:
        return _E.OTHER
    if box[0] == "fga_miss":
        shot = _shot_type(type_id)
        text = (play.get("text") or "").lower()
        three = (shot is not None and shot[1]) or "three point" in text or "three pointer" in text
        return _E.MISSED_3 if three else _E.MISSED_2
    return _BOX_EVENT[box[0]]


def _espn_type_int(play: dict) -> int:
    try:
        return int(str((play.get("type") or {}).get("id", "")))
    except ValueError:
        return 0


def game_play_rows(plays: list, starters: dict, home_espn: str, away_espn: str,
                   player_map: dict, team_map: dict, same_orientation: bool) -> list[dict]:
    """Slim GamePlay rows for one game: the starters first, then every play in lineup_play_key order.

    home_espn/away_espn: the plays' orientation (espn_sides); same_orientation: whether home_espn is the
    Game's home team (scores are stored in the Game's home/away order). player_map / team_map: ESPN ids to
    Player / Team (unknown ids give None)."""
    rows: list[dict] = []
    side_order = {home_espn: 0, away_espn: 1}
    for ath, tid in sorted(starters.items(), key=lambda x: (side_order.get(x[1], 2), x[0])):
        rows.append(dict(period=1, clock_secs=HALF_SECS, team=team_map.get(tid), espn_type=0,
                         event=_E.STARTER, points=0, home_score=0, away_score=0,
                         player=player_map.get(ath), player2=None))
    h = a = 0
    for play in sorted(plays, key=lineup_play_key):
        try:
            h = int(play.get("homeScore", h))
            a = int(play.get("awayScore", a))
        except (TypeError, ValueError):
            pass
        names = [str((x.get("athlete") or {}).get("id", "")) for x in (play.get("participants") or [])]
        try:
            points = int(play.get("scoreValue") or 0) if play.get("scoringPlay") else 0
        except (TypeError, ValueError):
            points = 0
        rows.append(dict(
            period=int((play.get("period") or {}).get("number") or 1),
            clock_secs=max(0, int(round(_clock_remaining((play.get("clock") or {}).get("displayValue"))))),
            team=team_map.get(str((play.get("team") or {}).get("id", ""))),
            espn_type=_espn_type_int(play),
            event=play_event(play),
            points=points,
            home_score=h if same_orientation else a,
            away_score=a if same_orientation else h,
            player=player_map.get(names[0]) if names else None,
            player2=player_map.get(names[1]) if len(names) > 1 else None,
        ))
    for i, r in enumerate(rows, 1):
        r["seq"] = i
    return rows


def _clock_to_secs(clock_str: str) -> int:
    """'16:43' → 1003 (seconds remaining in period)."""
    try:
        parts = clock_str.split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError, AttributeError):
        return 0


def _period_start_secs(period: int) -> int:
    """Seconds on clock at the START of a period (before any action)."""
    return HALF_SECS if period <= 2 else OT_SECS


def _fetch_plays(espn_game_id: str, sleep: float) -> tuple:
    """(plays, ESPN home team id, summary starters) for one ESPN game (run in thread pool)."""
    client = ESPNAPIClient(rate_limit_delay=sleep)
    return client.get_pbp_summary(espn_game_id)


def renumber_stint_indexes(stints: list) -> list:
    """
    stint_index 0.. per resolved player, in game order (period, then clock counting down).

    reconstruct_stints numbers stints per ESPN athlete id; two ids that resolve to one Player (PlayerEspnAlias)
    would both start at 0 and collide on (player, game, stint_index).
    """
    def pk(st):
        return st["player"].pk if st.get("player") is not None else None

    order = sorted(range(len(stints)), key=lambda i: (pk(stints[i]) or 0, stints[i]["period"], -stints[i]["clock_start_secs"]))
    nxt: dict = defaultdict(int)
    out = [dict(st) for st in stints]
    for i in order:
        p = pk(out[i])
        out[i]["stint_index"] = nxt[p]
        nxt[p] += 1
    return out


def choose_starters(summary_starters: dict, box_starters: dict, home_espn: str, away_espn: str) -> tuple:
    """
    (starters {ESPN athlete id: ESPN team id}, "summary" | "box").

    Starters and substitutions must be in one athlete-id space: the plays name ESPN's current ids, and our box
    rows can carry an older id ESPN has since replaced (2025-26 High Point's Terry Anderson: box rows under
    5241590, plays under 5108084), so a starter from the box rows never subbed out and a sixth player came on.
    The summary that holds the plays also lists the starters: use them when they give five per side, else the
    box rows' starters (older summaries without starters).
    """
    per_team: dict[str, int] = defaultdict(int)
    for tid in summary_starters.values():
        per_team[tid] += 1
    if per_team.get(home_espn) == 5 and per_team.get(away_espn) == 5:
        return {a: t for a, t in summary_starters.items() if t in (home_espn, away_espn)}, "summary"
    return box_starters, "box"


def drop_athlete_team_conflicts(game, stints: list) -> tuple[list, list[dict]]:
    """
    Stints whose player has no box row for the stint's team in this game (a team-less row of the unmapped
    side agrees) but has box rows this season for a different team are dropped and reported.

    Lineups come from box rows (starters) and from the plays' athlete ids (substitutions), so a bad ESPN
    athlete id in the plays could open a stint on the wrong team even when the box sync skipped that line
    (sync_ncaa_player_gamelogs.athlete_team_conflicts): 2025-26, Xavier's Pape N'Diaye got 4 Calumet stints
    in Valparaiso v Calumet St. Joseph. A mid-season transfer keeps stints wherever his box row agrees.
    Returns (kept stints, [{game_id, player_id, name, team_id, season_team_ids, n_stints}]).
    """
    from collections import Counter

    def pid(st):
        return st["player"].pk if st.get("player") is not None else None

    def tid(st):
        return st["team"].pk if st.get("team") is not None else None

    pids = {pid(st) for st in stints} - {None}
    if not pids:
        return stints, []
    in_game = set(PlayerGameStats.objects.filter(game=game, player_id__in=pids).values_list("player_id", "team_id"))
    season_teams: dict[int, set] = defaultdict(set)
    for p, t in PlayerGameStats.objects.filter(game__season_year=game.season_year, player_id__in=pids).values_list("player_id", "team_id"):
        season_teams[p].add(t)
    bad = Counter()
    names = {}
    for st in stints:
        p, t = pid(st), tid(st)
        # a box row in this game agrees when it has the stint's team, or no team (the unmapped side of a
        # one-team match: its stints belong to the game's own team row)
        if p is None or (p, t) in in_game or (p, None) in in_game:
            continue
        if season_teams.get(p, set()) - {t}:
            bad[(p, t)] += 1
            names[p] = getattr(st["player"], "display_name", "")
    if not bad:
        return stints, []
    kept = [st for st in stints if (pid(st), tid(st)) not in bad]
    report = [{"game_id": game.pk, "player_id": p, "name": names[p], "team_id": t,
               "season_team_ids": season_teams[p] - {t}, "n_stints": n} for (p, t), n in bad.items()]
    for r in report:
        logger.warning("Skipped %s stints: game %s player %s (%s) team %s; box rows this season for %s",
                       r["n_stints"], r["game_id"], r["player_id"], r["name"], r["team_id"], sorted(r["season_team_ids"], key=str))
    return kept, report


def plays_orientation(plays: list, home_espn: str, away_espn: str) -> Optional[bool]:
    """Which way the plays' homeScore/awayScore run, read from the plays themselves.

    True: homeScore is home_espn's score. False: homeScore is away_espn's. None: no evidence (no
    scoring play with a team id). Each scoring play whose team is one of the two ids votes by which
    running score went up."""
    same = flipped = 0
    prev_h = prev_a = 0
    for play in plays:
        try:
            h, a = int(play.get("homeScore")), int(play.get("awayScore"))
        except (TypeError, ValueError):
            continue
        dh, da = h - prev_h, a - prev_a
        prev_h, prev_a = h, a
        team = str((play.get("team") or {}).get("id", ""))
        if (dh > 0) == (da > 0) or team not in (home_espn, away_espn):
            continue          # no change, both changed (a correction), or no team
        if (dh > 0) == (team == home_espn):
            same += 1
        else:
            flipped += 1
    if same == flipped:
        return None
    return same > flipped


def espn_sides(home_espn: str, away_espn: str, espn_home: Optional[str], plays: Optional[list] = None) -> tuple:
    """(home, away) ESPN team ids in the orientation the plays' homeScore/awayScore follow.

    home_espn/away_espn come from our Game. An NCAA-sourced game's home can be ESPN's away (neutral
    sites); reading homeScore as our home team's score then swapped every stint's pts_scored and
    pts_allowed (2026: 86 games). The plays decide first (plays_orientation): ESPN's summary header
    can name the other team home than its own plays' homeScore (2026 North Dakota-Coastal Carolina,
    2027 UAB-McNeese). Without evidence from the plays, ESPN's header home decides; when that is not
    one of the two ids either (an alias ESPN id, or no header), our orientation is kept."""
    same = plays_orientation(plays or [], home_espn, away_espn)
    if same is not None:
        return (home_espn, away_espn) if same else (away_espn, home_espn)
    if espn_home and espn_home == away_espn:
        return away_espn, home_espn
    return home_espn, away_espn


# ── Core reconstruction ───────────────────────────────────────────────────────

def reconstruct_stints(
    plays: list,
    starters: dict[str, str],  # espn_athlete_id → espn_team_id
    home_espn_team_id: str,
    away_espn_team_id: str,
    player_map: dict[str, Player],        # espn_athlete_id → Player
    team_map: dict[str, Optional[Team]],  # espn_team_id → Team
) -> list[dict]:
    """
    Walk the play sequence and return a list of completed stint dicts:
        player_id, team_id (DB), stint_index, period,
        clock_start_secs, clock_end_secs, secs_on,
        pts_scored, pts_allowed, plus_minus,
        team_fgm, team_fga, team_fg3m, team_fta, team_tov, team_oreb, team_dreb,
        opp_fgm,  opp_fga,  opp_fg3m,  opp_fta,  opp_tov,  opp_oreb,  opp_dreb
    """

    # on_court: espn_team_id → set of espn_athlete_ids currently on court
    on_court: dict[str, set] = {
        home_espn_team_id: set(),
        away_espn_team_id: set(),
    }
    for ath_id, team_id in starters.items():
        on_court.setdefault(team_id, set()).add(ath_id)

    # active_stints[espn_athlete_id] = (stint_index, period, clock_start_secs,
    #                                    home_score_start, away_score_start,
    #                                    espn_team_id,
    #                                    home_box_start, away_box_start)
    active_stints: dict[str, tuple] = {}

    # Running cumulative box event counters per espn_team_id
    box_state: dict[str, dict] = {
        home_espn_team_id: _empty_box(),
        away_espn_team_id: _empty_box(),
    }

    # Per-player stint counter
    player_stint_idx: dict[str, int] = defaultdict(int)

    current_home = 0
    current_away = 0
    current_period = 1

    def _open_stints_for_players(player_ids_by_team, period, clock_start,
                                  home_score, away_score):
        # Snapshot current box state so each stint can diff at close time
        home_snap = dict(box_state[home_espn_team_id])
        away_snap = dict(box_state[away_espn_team_id])
        for team_id, pids in player_ids_by_team.items():
            for pid in pids:
                active_stints[pid] = (
                    player_stint_idx[pid],
                    period,
                    clock_start,
                    home_score,
                    away_score,
                    team_id,
                    home_snap,
                    away_snap,
                )

    def _close_stint(ath_id, clock_end, home_score_end, away_score_end) -> Optional[dict]:
        if ath_id not in active_stints:
            return None
        (idx, period, clock_start, hs_start, as_start, team_id,
         home_box_start, away_box_start) = active_stints.pop(ath_id)

        player = player_map.get(ath_id)
        if player is None:
            return None  # player not in our DB

        team = team_map.get(team_id)
        secs = max(0, clock_start - clock_end)

        if team_id == home_espn_team_id:
            pts_scored  = home_score_end - hs_start
            pts_allowed = away_score_end - as_start
            team_box_start = home_box_start
            opp_box_start  = away_box_start
            team_box_cur   = box_state[home_espn_team_id]
            opp_box_cur    = box_state[away_espn_team_id]
        else:
            pts_scored  = away_score_end - as_start
            pts_allowed = home_score_end - hs_start
            team_box_start = away_box_start
            opp_box_start  = home_box_start
            team_box_cur   = box_state[away_espn_team_id]
            opp_box_cur    = box_state[home_espn_team_id]

        # Guard against negative deltas (data anomaly)
        pts_scored  = max(0, pts_scored)
        pts_allowed = max(0, pts_allowed)

        # Box event deltas for this stint
        team_box = {k: max(0, team_box_cur[k] - team_box_start[k]) for k in _BOX_KEYS}
        opp_box  = {k: max(0, opp_box_cur[k]  - opp_box_start[k])  for k in _BOX_KEYS}

        player_stint_idx[ath_id] += 1

        return {
            "player": player,
            "team": team,
            "stint_index": idx,
            "period": period,
            "clock_start_secs": clock_start,
            "clock_end_secs": clock_end,
            "secs_on": secs,
            "pts_scored":  pts_scored,
            "pts_allowed": pts_allowed,
            "plus_minus":  pts_scored - pts_allowed,
            # Team box events
            "team_fgm":  team_box["fgm"],
            "team_fga":  team_box["fga"],
            "team_fg3m": team_box["fg3m"],
            "team_fta":  team_box["fta"],
            "team_tov":  team_box["tov"],
            "team_oreb": team_box["oreb"],
            "team_dreb": team_box["dreb"],
            # Opp box events
            "opp_fgm":  opp_box["fgm"],
            "opp_fga":  opp_box["fga"],
            "opp_fg3m": opp_box["fg3m"],
            "opp_fta":  opp_box["fta"],
            "opp_tov":  opp_box["tov"],
            "opp_oreb": opp_box["oreb"],
            "opp_dreb": opp_box["dreb"],
        }

    completed: list[dict] = []

    # Open initial stints for starters at game start (period 1, clock 1200, score 0-0)
    _open_stints_for_players(on_court, 1, HALF_SECS, 0, 0)

    _seq_key = lineup_play_key

    # Deferred period reopen: END_PERIOD closes all stints, but the next
    # period's stints must only open if another period actually happens.
    # Reopening unconditionally created a phantom 300s OT block for every
    # player at the end of regulation (audit bug 1.2).
    pending_reopen_period: Optional[int] = None

    for play in sorted(plays, key=_seq_key):
        play_type = play.get("type", {}).get("id", "")
        period = play.get("period", {}).get("number", current_period)
        clock_str = play.get("clock", {}).get("displayValue", "0:00")
        clock_secs = _clock_to_secs(clock_str)

        # Materialize the deferred reopen only when play in a real new period
        # arrives (END_GAME right after END_PERIOD → no reopen, no phantoms).
        # The stints open at the score before this play: a basket that is the
        # period's first play belongs to them.
        if (pending_reopen_period is not None
                and play_type != TYPE_END_GAME
                and period >= pending_reopen_period):
            _open_stints_for_players(
                on_court, period, _period_start_secs(period),
                current_home, current_away,
            )
            pending_reopen_period = None

        # Track current score from every play. It only moves forward: a play
        # entered before a late-entered basket carries the score from before
        # it (an end-of-period marker most often), which in clock order comes
        # after the basket.
        hs = play.get("homeScore")
        as_ = play.get("awayScore")
        if hs is not None:
            current_home = max(current_home, int(hs))
        if as_ is not None:
            current_away = max(current_away, int(as_))
        current_period = period

        # ── Accumulate box events ─────────────────────────────────────────
        box_event = _classify_play(play)
        if box_event is not None:
            evt, evt_team_id = box_event
            if evt_team_id in box_state:
                bs = box_state[evt_team_id]
                if evt == "fgm2":
                    bs["fgm"] += 1
                    bs["fga"] += 1
                elif evt == "fgm3":
                    bs["fgm"] += 1
                    bs["fga"] += 1
                    bs["fg3m"] += 1
                elif evt == "fga_miss":
                    bs["fga"] += 1
                elif evt == "ftm":
                    bs["fta"] += 1
                elif evt == "fta_miss":
                    bs["fta"] += 1
                elif evt == "tov":
                    bs["tov"] += 1
                elif evt == "oreb":
                    bs["oreb"] += 1
                elif evt == "dreb":
                    bs["dreb"] += 1

        if play_type == TYPE_SUBSTITUTION:
            team_id = str(play.get("team", {}).get("id", ""))
            participants = play.get("participants", [])
            if not participants:
                continue
            ath_id = str(participants[0].get("athlete", {}).get("id", ""))
            text = play.get("text", "").lower()

            if "subbing out" in text:
                # Player leaving the court
                stint = _close_stint(ath_id, clock_secs, current_home, current_away)
                if stint:
                    completed.append(stint)
                on_court.get(team_id, set()).discard(ath_id)

            elif "subbing in" in text:
                # Player entering the court. If a stint is somehow still
                # active (missed sub-out event), close it first so stored
                # stints can never overlap for one player.
                if ath_id in active_stints:
                    stint = _close_stint(ath_id, clock_secs,
                                         current_home, current_away)
                    if stint:
                        completed.append(stint)
                on_court.setdefault(team_id, set()).add(ath_id)
                home_snap = dict(box_state[home_espn_team_id])
                away_snap = dict(box_state[away_espn_team_id])
                active_stints[ath_id] = (
                    player_stint_idx[ath_id],
                    period,
                    clock_secs,
                    current_home,
                    current_away,
                    team_id,
                    home_snap,
                    away_snap,
                )

        elif play_type == TYPE_END_PERIOD:
            # Close all active stints at period end (clock=0)
            for ath_id in list(active_stints.keys()):
                stint = _close_stint(ath_id, 0, current_home, current_away)
                if stint:
                    completed.append(stint)

            # Defer the reopen until a play in the next period actually
            # arrives — reopening here fabricated a full OT stint block at
            # the end of regulation for every game (audit bug 1.2).
            pending_reopen_period = period + 1

        elif play_type == TYPE_END_GAME:
            # Close all remaining active stints
            for ath_id in list(active_stints.keys()):
                stint = _close_stint(ath_id, 0, current_home, current_away)
                if stint:
                    completed.append(stint)

    # Safety net: close any stints still open at the very end
    for ath_id in list(active_stints.keys()):
        stint = _close_stint(ath_id, 0, current_home, current_away)
        if stint:
            completed.append(stint)

    return completed


# ── Command ───────────────────────────────────────────────────────────────────

class Command(BaseCommand):
    help = "Reconstruct NCAA player lineup stints from ESPN play-by-play."

    def _write(self, text: str, warn: bool):
        self.stdout.write(self.style.WARNING(text) if warn else text)

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help="Ending season year (e.g., 2026) (default: the season in play)",
        )
        parser.add_argument(
            "--workers", type=int, default=1,
            help="Parallel fetch workers (default 1; ESPN max ~4)",
        )
        parser.add_argument(
            "--sleep", type=float, default=0.8,
            help="Seconds to sleep between ESPN requests per worker (default 0.8)",
        )
        parser.add_argument(
            "--limit", type=int, default=0,
            help="Cap number of games (for testing; 0 = all)",
        )
        parser.add_argument(
            "--batch-size", type=int, default=100,
            help="Games to fetch+write per batch (default 100; controls memory use)",
        )
        parser.add_argument(
            "--force", action="store_true",
            help="Delete existing PlayerGameStint rows for each game before reinserting",
        )
        parser.add_argument(
            "--game-ids", nargs="+", type=int, default=None,
            help="Restrict to these Game primary keys (targeted repair re-sync; "
                 "combine with --force)",
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Fetch plays and print stats but do not write to database",
        )
        parser.add_argument(
            "--scoring-events-only", action="store_true",
            help="Write only ScoringEvent rows (backfill): games without events, starters not required, "
                 "stints untouched. With --force, every game's events are rewritten.",
        )

    def handle(self, *args, **options):
        season_year: int = resolve_season_year(options["season"])
        workers: int     = max(1, options["workers"])
        sleep: float     = options["sleep"]
        limit: int       = options["limit"]
        batch_size: int  = max(10, options["batch_size"])
        force: bool      = options["force"]
        dry_run: bool    = options["dry_run"]
        events_only: bool = options["scoring_events_only"]

        self.stdout.write(
            f"[sync_ncaa_pbp] season={season_year}  workers={workers}"
            + (" [DRY RUN]" if dry_run else "")
            + (" [FORCE]" if force else "")
            + (" [SCORING EVENTS ONLY]" if events_only else "")
        )

        # ── Build lookup maps ─────────────────────────────────────────────────
        espn_team_map: dict[str, Team] = {}
        for ext in TeamExternalId.objects.filter(source="espn").select_related("team"):
            espn_team_map[ext.external_id] = ext.team

        team_pk_to_espn: dict[int, str] = {v.pk: k for k, v in espn_team_map.items()}

        # espn_athlete_id (canonical or PlayerEspnAlias) → Player (stints only)
        player_map: dict[str, Player] = {} if events_only else espn_player_map()

        # ── Resolve ESPN event IDs ────────────────────────────────────────────
        games_qs = (
            Game.objects.filter(season_year=season_year, status="final")
            .select_related("home_team", "away_team")
            .order_by("game_date")
        )
        if options.get("game_ids"):
            games_qs = games_qs.filter(pk__in=options["game_ids"])
        all_games = list(games_qs)

        if not force:
            done_model = ScoringEvent if events_only else PlayerGameStint
            done_game_ids = set(
                done_model.objects.filter(
                    game__season_year=season_year
                ).values_list("game_id", flat=True).distinct()
            )
            all_games = [g for g in all_games if g.pk not in done_game_ids]

        if not events_only:
            # Stints need starters: only games that have PlayerGameStats
            has_player_stats = set(
                PlayerGameStats.objects.filter(
                    game__season_year=season_year,
                    starter=True,
                ).values_list("game_id", flat=True).distinct()
            )
            all_games = [g for g in all_games if g.pk in has_player_stats]

        if limit:
            all_games = all_games[:limit]

        # Resolve ESPN event IDs: the shared matcher (ncaa/espn_event_matching.py), as in
        # sync_ncaa_player_gamelogs
        game_espn_map: dict[int, str] = {}
        # game pk -> (ESPN id of the side we have no mapping for, that side's Team) for one-team matches
        unmapped_side: dict[int, tuple[str, Team]] = {}

        espn_direct = [g for g in all_games if g.source == "espn"]
        ncaa_sourced = [g for g in all_games if g.source != "espn"]

        for g in espn_direct:
            game_espn_map[g.pk] = g.source_game_id

        if ncaa_sourced:
            self.stdout.write(
                f"Resolving ESPN event IDs for {len(ncaa_sourced)} NCAA-sourced games..."
            )
            day_entries = scoreboard_day_entries(ESPNAPIClient(rate_limit_delay=sleep), logger)
            matches = resolve_games(ncaa_sourced, team_pk_to_espn, frozenset(espn_team_map), day_entries)
            for g in ncaa_sourced:
                m = matches[g.pk]
                if not m.ok:
                    continue
                game_espn_map[g.pk] = m.event_id
                if m.other_espn_id:
                    side = g.home_team if g.home_team_id not in team_pk_to_espn else g.away_team
                    unmapped_side[g.pk] = (m.other_espn_id, side)
            report_unresolved(self._write, matches, ncaa_sourced)

        game_list = [(g, game_espn_map[g.pk]) for g in all_games if g.pk in game_espn_map]
        total = len(game_list)
        self.stdout.write(
            f"Processing {total} games in batches of {batch_size}..."
        )

        if total == 0:
            self.stdout.write("Nothing to do.")
            return

        # ── Build starter map per game ────────────────────────────────────────
        # game_pk → {espn_athlete_id: espn_team_id}
        starter_rows = (
            PlayerGameStats.objects.filter(
                game_id__in=[g.pk for g, _ in game_list],
                starter=True,
            ).select_related("player", "team")
        )
        starters_by_game: dict[int, dict[str, str]] = defaultdict(dict)
        for row in starter_rows:
            ath_id = row.player.espn_athlete_id
            espn_tid = team_pk_to_espn.get(row.team_id, "") if row.team_id else ""
            if not espn_tid and row.game_id in unmapped_side:
                # the player sync leaves an unmapped team's rows without a team: that side's starters
                espn_tid = unmapped_side[row.game_id][0]
            if ath_id and espn_tid:
                starters_by_game[row.game_id][ath_id] = espn_tid

        stints_created = 0
        plays_created = 0
        events_created = 0
        event_games = 0
        event_final_mismatch: list[int] = []
        event_anomalies: dict[str, int] = defaultdict(int)
        games_processed = 0
        games_skipped = 0
        team_mismatches = 0
        stint_conflicts: list[dict] = []
        starter_sources: dict[str, int] = {"summary": 0, "box": 0}

        def _fetch(game_pk, espn_id):
            return game_pk, _fetch_plays(espn_id, sleep)

        total_batches = (total + batch_size - 1) // batch_size

        for batch_start in range(0, total, batch_size):
            batch = game_list[batch_start: batch_start + batch_size]
            batch_num = batch_start // batch_size + 1
            self.stdout.write(
                f"  Batch {batch_num}/{total_batches}: "
                f"games {batch_start + 1}–{min(batch_start + batch_size, total)}"
            )

            # ── Fetch plays for this batch in parallel ────────────────────────
            fetched: dict[int, list] = {}
            fetched_home: dict[int, Optional[str]] = {}
            fetched_starters: dict[int, dict] = {}
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(_fetch, g.pk, eid): g.pk for g, eid in batch
                }
                for fut in as_completed(futures):
                    gid, (plays, espn_home, summary_starters) = fut.result()
                    fetched[gid] = plays
                    fetched_home[gid] = espn_home
                    fetched_starters[gid] = summary_starters

            # ── Reconstruct + write stints for this batch ─────────────────────
            for game_obj, _ in batch:
                plays = fetched.get(game_obj.pk, [])
                if not plays:
                    games_skipped += 1
                    continue

                home_espn = team_pk_to_espn.get(game_obj.home_team_id, "")
                away_espn = team_pk_to_espn.get(game_obj.away_team_id, "")
                side = unmapped_side.get(game_obj.pk)
                if side:   # one-team match: the event's other team is the side we have no id for
                    if not home_espn:
                        home_espn = side[0]
                    else:
                        away_espn = side[0]
                if not home_espn or not away_espn:
                    games_skipped += 1
                    continue
                play_teams = {str((p.get("team") or {}).get("id", "")) for p in plays} - {""}
                if play_teams and not play_teams <= {home_espn, away_espn}:
                    # the plays name a team that isn't one of this game's two: wrong event, never write
                    team_mismatches += 1
                    self.stdout.write(self.style.WARNING(
                        f"  team mismatch: game {game_obj.pk} expects {home_espn}/{away_espn}, "
                        f"plays have {sorted(play_teams)}; skipped"))
                    games_skipped += 1
                    continue
                home_espn, away_espn = espn_sides(home_espn, away_espn, fetched_home.get(game_obj.pk), plays)

                # ── Scoring events (kill shots) ───────────────────────────
                event_team_map = {
                    home_espn: espn_team_map.get(home_espn),
                    away_espn: espn_team_map.get(away_espn),
                }
                if side:
                    event_team_map[side[0]] = side[1]
                n_events = self._write_scoring_events(
                    game_obj, plays, home_espn, away_espn, event_team_map, dry_run,
                    event_final_mismatch, event_anomalies)
                if n_events:
                    events_created += n_events
                    event_games += 1
                if events_only:
                    if n_events:
                        games_processed += 1
                    else:
                        games_skipped += 1
                    continue

                starters, starter_source = choose_starters(
                    fetched_starters.get(game_obj.pk, {}), starters_by_game.get(game_obj.pk, {}), home_espn, away_espn)
                if len(starters) < 5:
                    games_skipped += 1
                    continue
                starter_sources[starter_source] += 1

                local_team_map: dict[str, Optional[Team]] = {
                    home_espn: espn_team_map.get(home_espn),
                    away_espn: espn_team_map.get(away_espn),
                }
                if side:   # the unmapped side's stints belong to this game's own team row
                    local_team_map[side[0]] = side[1]

                stints = reconstruct_stints(
                    plays=plays,
                    starters=starters,
                    home_espn_team_id=home_espn,
                    away_espn_team_id=away_espn,
                    player_map=player_map,
                    team_map=local_team_map,
                )

                stints, conflicts = drop_athlete_team_conflicts(game_obj, stints)
                stints = renumber_stint_indexes(stints)
                for c in conflicts:
                    stint_conflicts.append(c)
                    self.stdout.write(self.style.WARNING(
                        f"  skipped {c['n_stints']} stints: game {c['game_id']} player {c['player_id']} "
                        f"{c['name']!r} on team {c['team_id']}: no box row for that team in this game, box rows "
                        f"this season for {sorted(c['season_team_ids'], key=str)}"))

                if not stints:
                    games_skipped += 1
                    continue

                if dry_run:
                    pts_total = sum(
                        s["pts_scored"] + s["pts_allowed"] for s in stints
                    )
                    self.stdout.write(
                        f"  [dry-run] {game_obj.source_game_id}: "
                        f"{len(stints)} stints, pts_events={pts_total}"
                    )
                    stints_created += len(stints)
                    games_processed += 1
                    continue

                home_row, away_row = local_team_map.get(home_espn), local_team_map.get(away_espn)
                same_orientation = (home_row.pk == game_obj.home_team_id if home_row is not None
                                    else away_row is None or away_row.pk == game_obj.away_team_id)
                play_rows = game_play_rows(plays, starters, home_espn, away_espn, player_map, local_team_map,
                                           same_orientation)

                with transaction.atomic():
                    if force:
                        PlayerGameStint.objects.filter(game=game_obj).delete()
                    GamePlay.objects.filter(game=game_obj).delete()
                    GamePlay.objects.bulk_create([GamePlay(game=game_obj, **r) for r in play_rows], batch_size=2000)

                    PlayerGameStint.objects.bulk_create(
                        [
                            PlayerGameStint(
                                player=s["player"],
                                game=game_obj,
                                team=s["team"],
                                stint_index=s["stint_index"],
                                period=s["period"],
                                clock_start_secs=s["clock_start_secs"],
                                clock_end_secs=s["clock_end_secs"],
                                secs_on=s["secs_on"],
                                pts_scored=s["pts_scored"],
                                pts_allowed=s["pts_allowed"],
                                plus_minus=s["plus_minus"],
                                # Box events
                                team_fgm=s["team_fgm"],
                                team_fga=s["team_fga"],
                                team_fg3m=s["team_fg3m"],
                                team_fta=s["team_fta"],
                                team_tov=s["team_tov"],
                                team_oreb=s["team_oreb"],
                                team_dreb=s["team_dreb"],
                                opp_fgm=s["opp_fgm"],
                                opp_fga=s["opp_fga"],
                                opp_fg3m=s["opp_fg3m"],
                                opp_fta=s["opp_fta"],
                                opp_tov=s["opp_tov"],
                                opp_oreb=s["opp_oreb"],
                                opp_dreb=s["opp_dreb"],
                            )
                            for s in stints
                        ],
                        update_conflicts=True,
                        unique_fields=["player", "game", "stint_index"],
                        update_fields=[
                            "team", "period", "clock_start_secs", "clock_end_secs",
                            "secs_on", "pts_scored", "pts_allowed", "plus_minus",
                            "team_fgm", "team_fga", "team_fg3m", "team_fta",
                            "team_tov", "team_oreb", "team_dreb",
                            "opp_fgm", "opp_fga", "opp_fg3m", "opp_fta",
                            "opp_tov", "opp_oreb", "opp_dreb",
                        ],
                    )

                stints_created += len(stints)
                plays_created += len(play_rows)
                games_processed += 1

            # Explicitly free batch memory before next iteration
            del fetched

        self.stdout.write(
            self.style.SUCCESS(
                f"Done.  games_processed={games_processed}  "
                f"games_skipped={games_skipped}  team_mismatches={team_mismatches}  "
                f"athlete_team_conflicts={len(stint_conflicts)}  "
                f"starters_summary={starter_sources['summary']}  starters_box={starter_sources['box']}  "
                f"stints={'created' if not dry_run else 'would-create'}={stints_created}  plays={plays_created}  "
                f"scoring_events={events_created} in {event_games} games  "
                f"final_score_mismatches={len(event_final_mismatch)}  "
                f"event_anomalies={dict(event_anomalies)}"
                + (" [DRY RUN]" if dry_run else "")
            )
        )
        if event_final_mismatch:
            self.stdout.write(self.style.WARNING(
                f"  events' last score != Game final in games {event_final_mismatch[:30]}"
                + (" ..." if len(event_final_mismatch) > 30 else "")))

    def _write_scoring_events(self, game_obj, plays, home_espn, away_espn, team_map, dry_run,
                              final_mismatch: list, anomalies: dict) -> int:
        """Replace this game's ScoringEvent rows from its plays; returns the number written (0 = none).

        home_espn/away_espn: the plays' orientation (espn_sides). Teams must be exactly this game's two;
        the running score is stored in the Game's home/away order."""
        events, anom = scoring_events_from_plays(plays, home_espn, away_espn)
        for k, v in anom.items():
            anomalies[k] += v
        home_team, away_team = team_map.get(home_espn), team_map.get(away_espn)
        if not events or home_team is None or away_team is None:
            return 0
        if {home_team.pk, away_team.pk} != {game_obj.home_team_id, game_obj.away_team_id}:
            return 0
        same = home_team.pk == game_obj.home_team_id
        by_espn = {home_espn: home_team, away_espn: away_team}
        rows = [
            ScoringEvent(
                game=game_obj,
                seq=e["seq"],
                period=e["period"],
                clock=e["clock"],
                scoring_team=by_espn[e["espn_team_id"]],
                points=e["points"],
                home_score=e["home_score"] if same else e["away_score"],
                away_score=e["away_score"] if same else e["home_score"],
                raw_json=None,   # most of the table's size; the plays can be re-fetched
            )
            for e in events
        ]
        last = rows[-1]
        if (game_obj.home_score is not None and game_obj.away_score is not None
                and (last.home_score, last.away_score) != (game_obj.home_score, game_obj.away_score)):
            final_mismatch.append(game_obj.pk)
        if not dry_run:
            with transaction.atomic():
                ScoringEvent.objects.filter(game=game_obj).delete()
                ScoringEvent.objects.bulk_create(rows)
        return len(rows)
