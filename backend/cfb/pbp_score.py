"""
Running score derived from scoring plays (CFB-1 ruling, Dec 8): the source's per-play offense/defense score
fields are unreliable on single rows, so they are never used. Points come from each play's type and text:

- Touchdowns: 6 to the scoring side, plus the try parsed from the same play's text ("(X KICK)" = 1,
  "... for Two-Point Conversion" = 2, a failed / missed / blocked try = 0). Offensive touchdowns go to the
  offense; return touchdowns (interception, fumble, punt, kickoff, blocked kick, missed field goal) to the
  defense. In CFBD's convention the kicking team is the offense on kickoffs and punts.
- Field goals: 3 to the offense. Safeties: 2 to the defense.
- Stand-alone tries (types "Extra Point Good", "Two Point Pass/Rush", "Defensive 2pt Conversion") where a
  source lists them as separate plays.

Only plays the source flags as scoring, or whose type is itself a score, can score. derive_running_score()
walks one game's plays in order and returns the score after each play; the game's final is compared with
the derived total (closure).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

OFFENSE, DEFENSE = "offense", "defense"

# Types that are a score by themselves, and who gets it
OFFENSIVE_TD_TYPES = {"Rushing Touchdown", "Passing Touchdown"}
DEFENSIVE_TD_TYPES = {
    "Interception Return Touchdown", "Fumble Return Touchdown", "Punt Return Touchdown",
    "Kickoff Return Touchdown", "Blocked Punt Touchdown", "Blocked Field Goal Touchdown",
    "Missed Field Goal Return Touchdown",
}
# Types that are not scores by type but score when the source flags them (a touchdown on the play)
OFFENSE_SIDE_TYPES = {"Rush", "Pass Reception", "Pass Completion", "Pass", "Fumble Recovery (Own)", "Sack",
                      "Pass Incompletion", "Penalty", "Kickoff Return (Offense)", "Uncategorized", "Fumble"}
DEFENSE_SIDE_TYPES = {"Pass Interception Return", "Interception", "Fumble Recovery (Opponent)", "Punt",
                      "Kickoff", "Blocked Punt", "Blocked Field Goal", "Missed Field Goal Return", "Punt Return",
                      "Field Goal Missed"}

_TD = re.compile(r"\b(TD|touchdown)\b", re.I)
_SAFETY = re.compile(r"\bsafety\b", re.I)
_FG_GOOD = re.compile(r"\bfield goal\b.*\b(good|is good)\b|\bFG\b.*\bgood\b", re.I)
_TWO_PT = re.compile(r"two[- ]point|2[- ]?pt|2 point", re.I)
_TRY_FAILED = re.compile(r"fail|no good|missed|miss\b|blocked|incomplete|\bunsuccessful", re.I)
_ATTEMPT = re.compile(r"\b(kick|pass|rush|)\s*attempt\s+(good|successful|failed|no good|blocked)", re.I)
_PAREN = re.compile(r"\(([^()]*)\)")
# The end zone a touchdown reached: "to the CIN00 TOUCHDOWN" (gamebook), "to the ORST 0, for a TD" (older)
_ENDZONE = re.compile(r"\bto the ([A-Za-z&.' ]{2,14}?) ?0?0\b,?\s*(?:QB hurried by [^T]*?)?(?:TOUCHDOWN|for a TD)", re.I)
_KICK_WORD = re.compile(r"\b(kick|pat|extra point)\b", re.I)


@dataclass(frozen=True)
class ScoreEvent:
    side: str          # OFFENSE or DEFENSE
    points: int
    kind: str          # td, fg, safety, try, def_try


def try_points(text: str) -> int:
    """Points of the try written into a touchdown play's text (0 when none or failed). The try is the last
    parenthetical that names a kick / PAT or a two-point attempt; without one, a bare two-point mention."""
    text = text or ""
    # Gamebook format (late 2025 on): "#31 C.Talty kick attempt good", "#2 M.Williams pass attempt Successful";
    # a try retaken after a penalty is written again, so the last attempt counts.
    attempts = _ATTEMPT.findall(text)
    if attempts:
        kind, result = attempts[-1]
        if result.lower() not in ("good", "successful"):
            return 0
        return 1 if kind.lower() in ("kick", "") else 2
    groups = [g for g in _PAREN.findall(text) if _TWO_PT.search(g) or _KICK_WORD.search(g)]
    if groups:
        g = groups[-1]
        if _TWO_PT.search(g):
            return 0 if _TRY_FAILED.search(g) else 2
        return 0 if _TRY_FAILED.search(g) else 1
    m = _TWO_PT.search(text)
    if m:
        return 0 if _TRY_FAILED.search(text[m.start():]) else 2
    return 0


def score_event(play_type: str, scoring: bool, text: str) -> ScoreEvent | None:
    """The score a play produces, or None."""
    play_type = play_type or ""
    text = text or ""
    if play_type == "Field Goal Good":
        return ScoreEvent(OFFENSE, 3, "fg")
    if play_type == "Safety":
        return ScoreEvent(DEFENSE, 2, "safety")
    if play_type in ("Extra Point Good",):
        return ScoreEvent(OFFENSE, 1, "try")
    if play_type in ("Two Point Pass", "Two Point Rush", "Two Point Conversion", "2pt Conversion"):
        return None if _TRY_FAILED.search(text) else ScoreEvent(OFFENSE, 2, "try")
    if play_type == "Defensive 2pt Conversion":
        return ScoreEvent(DEFENSE, 2, "def_try")
    if play_type in OFFENSIVE_TD_TYPES:
        return ScoreEvent(OFFENSE, 6 + try_points(text), "td")
    if play_type in DEFENSIVE_TD_TYPES:
        return ScoreEvent(DEFENSE, 6 + try_points(text), "td")
    if not scoring:
        # Unflagged plays never score, even when their text says "for a TD": the source repeats some touchdowns
        # as an unflagged row in an older text format next to the flagged row (2025: Wisconsin-MTSU).
        return None
    # A flagged play whose type is not itself a score: read the text
    if _SAFETY.search(text) and not _TD.search(text):
        return ScoreEvent(DEFENSE, 2, "safety")
    if _TD.search(text) or re.search(r"\d+ Yd .*(Return|Run|pass)", text, re.I):
        side = DEFENSE if play_type in DEFENSE_SIDE_TYPES else OFFENSE
        return ScoreEvent(side, 6 + try_points(text), "td")
    if _FG_GOOD.search(text):
        return ScoreEvent(OFFENSE, 3, "fg")
    return None


def endzone_abbr(text: str) -> str | None:
    """The abbreviation of the end zone a touchdown play reached, as written in its text, or None."""
    m = _ENDZONE.search(text or "")
    return m.group(1).strip().upper() if m else None


def learn_endzones(plays: list[dict]) -> dict[str, int]:
    """abbreviation -> team id for one game, from touchdowns whose side is certain (rushing / passing
    touchdown types score for the offense, so the end zone named belongs to the defense). An abbreviation
    seen for both teams is dropped."""
    seen: dict[str, set] = {}
    for p in plays:
        if p["play_type"] in OFFENSIVE_TD_TYPES:
            abbr = endzone_abbr(p["text"])
            if abbr:
                seen.setdefault(abbr, set()).add(p["defense_id"])
    return {abbr: next(iter(teams)) for abbr, teams in seen.items() if len(teams) == 1}


def derive_running_score(plays: list[dict], home_id: int) -> tuple[list[tuple[int, int]], list[dict]]:
    """plays: one game's plays in order, each {offense_id, defense_id, play_type, scoring, text}.
    Returns (score after each play as (home, away), score events [{index, team_id, points, kind}]).

    The side of a touchdown whose type is not an offensive touchdown (returns, and turnovers the source types
    as e.g. "Fumble Recovery (Own)") is read from the end zone its text names, when this game's text
    identifies that abbreviation: the team defending that end zone did not score. Otherwise the type decides."""
    zones = learn_endzones(plays)
    home = away = 0
    after, events = [], []
    for i, p in enumerate(plays):
        ev = score_event(p["play_type"], p["scoring"], p["text"])
        if ev is not None:
            team = p["offense_id"] if ev.side == OFFENSE else p["defense_id"]
            if ev.kind == "td" and p["play_type"] not in OFFENSIVE_TD_TYPES:
                abbr = endzone_abbr(p["text"])
                defender = zones.get(abbr) if abbr else None
                if defender is None and abbr and len(zones) == 1:
                    # One abbreviation known: a different one is the other team's end zone
                    known_abbr, known_team = next(iter(zones.items()))
                    if abbr != known_abbr:
                        defender = p["offense_id"] if known_team == p["defense_id"] else p["defense_id"]
                if defender in (p["offense_id"], p["defense_id"]):
                    team = p["defense_id"] if defender == p["offense_id"] else p["offense_id"]
            if team == home_id:
                home += ev.points
            else:
                away += ev.points
            events.append({"index": i, "team_id": team, "points": ev.points, "kind": ev.kind})
        after.append((home, away))
    return after, events


def frozen_clock(clocks: list[int | None], min_plays: int = 4) -> bool:
    """A drive of min_plays+ plays where every play shows the same clock (CFB-1's definition)."""
    values = [c for c in clocks if c is not None]
    return len(clocks) >= min_plays and len(values) == len(clocks) and len(set(values)) == 1
