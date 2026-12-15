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

Text rules added after the 2025 closure audit (CFB-2b, Dec 11), for every source:
- A field goal wiped out by a penalty ("NO PLAY", or the kick "GOOD for a 1ST down" after an accepted
  penalty) does not score.
- A flagged return with a written try and no "TD" word ("recovered by TENN X, return for 22 yds (Y KICK)")
  is a touchdown, to the side its type gives (the end-zone rule may move it). The text alone does not say
  which team recovered a fumble ("recovered by J. Dwyer" can be either), so a fumble is never given to the
  defense on its wording.
- A safety goes to the team that does not kick off next (the conceding team free-kicks), when a kickoff
  follows; otherwise to the defense.
- A return touchdown wiped by the returning team's own accepted live-ball foul ("returns for 76 yds for a TD
  SMU Penalty, Offensive Holding"; not declined, not a dead-ball foul such as unsportsmanlike conduct, which
  is enforced on the kickoff) does not score. Needs the game's team names (derive_running_score team_names).
- A scoring-summary field goal ("Connor Hawkins 27 Yd Field Goal") on a flagged play is 3 to the offense.

ESPN plays carry their own scoring fields (scoringType, pointAfterAttempt, end.team); an ESPN play is scored
from those (espn_score_event), with the text rules as the fallback when a field is missing or "Not
Available". CFBD plays have no such fields and are scored from type + text only; ESPN fields are never
applied to CFBD plays.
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
_FG_WIPED = re.compile(r"\bNO PLAY\b|\bgood\b.{0,40}\bfor a 1ST down\b", re.I)
_RETURN = re.compile(r"\breturn", re.I)
_FG_SUMMARY = re.compile(r"\b\d+\s*(?:Yd|yards?)\s+Field Goal\b(?!.*\b(?:missed|no good|blocked)\b)", re.I)
_DEAD_BALL_FOUL = re.compile(r"unsportsmanlike|\bUNS\b|unnecessary roughness|\bUNR\b|personal ?foul|taunting"
                             r"|roughing|face ?mask|sideline", re.I)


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


def has_try(text: str) -> bool:
    """Whether the text writes a try: a "(... KICK)" / two-point parenthetical or a gamebook attempt."""
    text = text or ""
    return bool(_ATTEMPT.search(text)) or any(_TWO_PT.search(g) or _KICK_WORD.search(g) for g in _PAREN.findall(text))


def score_event(play_type: str, scoring: bool, text: str) -> ScoreEvent | None:
    """The score a play produces, or None."""
    play_type = play_type or ""
    text = text or ""
    if play_type == "Field Goal Good":
        if _FG_WIPED.search(text):
            return None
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
    if (_TD.search(text) or re.search(r"\d+ Yd .*(Return|Run|pass)", text, re.I)
            or (has_try(text) and _RETURN.search(text))):
        side = DEFENSE if play_type in DEFENSE_SIDE_TYPES else OFFENSE
        return ScoreEvent(side, 6 + try_points(text), "td")
    if _FG_GOOD.search(text) or _FG_SUMMARY.search(text):
        return None if _FG_WIPED.search(text) else ScoreEvent(OFFENSE, 3, "fg")
    return None


def wiped_by_own_foul(text: str, names) -> bool:
    """Whether a return touchdown's text shows an accepted live-ball foul by the returning team (names: that
    team's names as the text writes them): "<name> Penalty, <foul>" after the score, not declined, not a
    dead-ball foul."""
    text = text or ""
    for name in names or ():
        for m in re.finditer(rf"\b{re.escape(name)} Penalty\b", text):
            clause = text[m.end():].split("Penalty")[0][:100]
            if "declined" in clause.lower() or "offsetting" in clause.lower() or _DEAD_BALL_FOUL.search(clause):
                continue
            return True
    return False


# ESPN scoringType abbreviations -> (kind, base points)
ESPN_SCORING = {"TD": ("td", 6), "FG": ("fg", 3), "SF": ("safety", 2), "D2P": ("def_try", 2)}
ESPN_PAT_NOT_AVAILABLE = 0


def espn_score_event(espn: dict, scoring: bool, play_type: str, text: str) -> tuple[int, str, int | None] | None:
    """(points, kind, scoring team id or None) for an ESPN play from its own fields, or None for no score.

    espn: {"scoring_type": scoringType abbreviation, "pat_id", "pat_value": pointAfterAttempt id / value,
    "end_team_id": the play's end.team as a team id of this game, or None}. Only flagged plays score. Points:
    TD 6 + pointAfterAttempt.value (the text's try when ESPN marks it "Not Available"), FG 3, safety 2,
    defensive two-point 2. The scoring team is end.team (checked against ESPN's scoring list on all 2025 TDs
    and safeties). Without a scoringType the text rules give the points and kind; for a stand-alone try the
    scoring team is end.team (the third-overtime two-point pass of Akron @ Indiana 2023, which both sources put
    on Akron's drive; ESPN's scoring list credits end.team), for anything else None (the caller assigns the
    side: end.team is the conceding offense on a safety, and on Baylor @ SMU 2025 an overtime field goal typed
    "End of Game" carries the other team's end.team)."""
    if not scoring:
        return None
    kind_base = ESPN_SCORING.get(espn.get("scoring_type"))
    if kind_base is None:
        ev = score_event(play_type, scoring, text)
        if ev is None:
            return None
        return ev.points, ev.kind, espn.get("end_team_id") if ev.kind == "try" else None
    kind, points = kind_base
    if kind == "td":
        pat_id = espn.get("pat_id")
        points += try_points(text) if pat_id in (None, ESPN_PAT_NOT_AVAILABLE) else int(espn.get("pat_value") or 0)
    return points, kind, espn.get("end_team_id")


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


def _next_kicker(plays: list[dict], i: int, window: int = 6) -> int | None:
    """The kicking team (offense, in both sources' convention) of the first kickoff within `window` plays
    after play i, or None."""
    for q in plays[i + 1:i + 1 + window]:
        if q["play_type"] in ("Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown"):
            return q["offense_id"]
    return None


_TRY_PAREN = re.compile(r"\([^)]*\)")
_YARDS = re.compile(r"\b(\d+)\s*(?:Yd|Yds|yd|yds|yards?)\b", re.I)
_NAME = re.compile(r"\b[A-Z][A-Za-z'\-]{2,}\b")
_NOT_NAMES = {"Yd", "Yds", "Run", "Rush", "Pass", "Kick", "KICK", "PAT", "Two", "Point", "Conversion", "Return",
              "Returns", "Interception", "Fumble", "Punt", "Kickoff", "Field", "Goal", "Safety", "Blocked", "Penalty",
              "Recovery", "Failed", "Good", "Run", "Lateral", "Touchdown", "TD", "Missed"}


def same_td_text(a: str, b: str) -> bool:
    """Two touchdown rows describe the same play: identical text, or a yardage in common (a kickoff row writes
    the kick's yards first: "Trenton Gill kickoff 65 yards, Lideatrick Griffin returns 100 yards ... TOUCHDOWN")
    and one row's player surnames all in the other's (a summary row "Tre Mosley 16 Yd pass from Noah Kim" and the gamebook row "N. Kim
    pass,to T. Mosley for 16 yds for a TD"). The try in parentheses is ignored. Overtime plays share one clock
    (0) and, in both sources, sometimes one drive: Stanford @ UCLA 2020 has two UCLA touchdowns of 21 yards
    there, by different receivers."""
    if (a or "").strip() == (b or "").strip():
        return True
    a, b = _TRY_PAREN.sub(" ", a or ""), _TRY_PAREN.sub(" ", b or "")
    if not set(_YARDS.findall(a)) & set(_YARDS.findall(b)):
        return False
    na = {w for w in _NAME.findall(a) if w not in _NOT_NAMES}
    nb = {w for w in _NAME.findall(b) if w not in _NOT_NAMES}
    small, large = sorted((na, nb), key=len)
    return bool(small) and small <= large


def derive_running_score(plays: list[dict], home_id: int,
                         team_names: dict[int, list[str]] | None = None) -> tuple[list[tuple[int, int]], list[dict]]:
    """plays: one game's plays in order, each {offense_id, defense_id, play_type, scoring, text} and, for ESPN
    plays only, "espn" (see espn_score_event). team_names: team id -> names the play text uses (for the
    return-touchdown foul rule). Returns (score after each play as (home, away), score events
    [{index, team_id, points, kind, by_fields}]; by_fields: scored from ESPN's own fields).

    The side of a touchdown whose type is not an offensive touchdown (returns, and turnovers the source types
    as e.g. "Fumble Recovery (Own)") is read from the end zone its text names, when this game's text
    identifies that abbreviation: the team defending that end zone did not score. Otherwise the type decides.

    A touchdown repeating one already counted (same period, clock, drive and team; plays may carry "period",
    "clock", "drive") is a duplicate row: it adds only try points the first lacked, never a second 6. Both
    sources repeat touchdowns this way (2022 week 2: a gamebook row "... for a TD" and a summary row
    "16 Yd pass from ..."; ESPN's scoring list re-lists it with an unchanged score)."""
    zones = learn_endzones(plays)
    home = away = 0
    after, events = [], []
    td_seen: dict[tuple, list] = {}   # (period, clock, drive, team) -> [[text, points counted]]

    def td_points(p: dict, team: int, kind: str, points: int) -> int:
        """Points a touchdown adds: all of them, or for a duplicate row only the try points it adds. A duplicate
        has the same key; in overtime (period 5 on: every play at clock 0, and both sources sometimes put all
        overtime scores on one drive) it must also describe the same play (same_td_text)."""
        if kind != "td" or p.get("drive") is None or p.get("clock") is None:
            return points
        rows = td_seen.setdefault((p.get("period"), p["clock"], p["drive"], team), [])
        for prev in rows:
            if (p.get("period") or 0) < 5 or same_td_text(prev[0], p["text"]):
                add = max(0, points - prev[1])
                prev[1] = max(prev[1], points)
                return add
        rows.append([p["text"], points])
        return points

    for i, p in enumerate(plays):
        espn = p.get("espn")
        if espn is not None:
            res = espn_score_event(espn, p["scoring"], p["play_type"], p["text"])
            if res is not None and res[2] in (p["offense_id"], p["defense_id"]):
                points, kind, team = res
                points = td_points(p, team, kind, points)
                if points == 0:
                    after.append((home, away))
                    continue
                if team == home_id:
                    home += points
                else:
                    away += points
                events.append({"index": i, "team_id": team, "points": points, "kind": kind, "by_fields": True})
                after.append((home, away))
                continue
            # ESPN's points without a team of this game: the text rules (or the score's kind) pick the side
            ev = None
            if res is not None:
                text_ev = score_event(p["play_type"], p["scoring"], p["text"])
                side = text_ev.side if text_ev else (DEFENSE if res[1] in ("safety", "def_try") else OFFENSE)
                ev = ScoreEvent(side, res[0], res[1])
        else:
            ev = score_event(p["play_type"], p["scoring"], p["text"])
        if ev is not None:
            team = p["offense_id"] if ev.side == OFFENSE else p["defense_id"]
            if ev.kind == "safety":
                kicker = _next_kicker(plays, i)
                if kicker in (p["offense_id"], p["defense_id"]):
                    team = p["defense_id"] if kicker == p["offense_id"] else p["offense_id"]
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
            if ev.kind == "td" and team == p["defense_id"] and team_names \
                    and wiped_by_own_foul(p["text"], team_names.get(team)):
                after.append((home, away))
                continue
            points = td_points(p, team, ev.kind, ev.points)
            if points:
                if team == home_id:
                    home += points
                else:
                    away += points
                events.append({"index": i, "team_id": team, "points": points, "kind": ev.kind, "by_fields": False})
        after.append((home, away))
    return after, events


def frozen_clock(clocks: list[int | None], min_plays: int = 4) -> bool:
    """A drive of min_plays+ plays where every play shows the same clock (CFB-1's definition)."""
    values = [c for c in clocks if c is not None]
    return len(clocks) >= min_plays and len(values) == len(clocks) and len(set(values)) == 1
