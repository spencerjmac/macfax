"""
Phase 1 ingest (CFB-2b): drives, plays, team / player box scores, AP + committee rankings, recruiting,
talent, rosters, transfers, returning production and lines for a season already in the games layer.

Pure parsers first, then writers. Writers replace a season's rows for the games / teams they cover inside
one transaction, so a rerun is idempotent. Only cfb_* tables are written; CFBGame rows are read, never
changed. Sources name teams in three ways, mapped without guessing:
  - ESPN team ids (rankings, team box scores): direct;
  - the game's home / away side (drives, plays, player box scores): the row's team name is matched to that
    game's two CFBD names only, never across games;
  - CFBD school names (talent, recruiting, roster, portal, returning production): CFBD's own /teams school
    name, stored as the team's cfbd external name. Unmatched names are reported (most are non-FBS schools).
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime

from django.db import transaction

from .models import (SOURCE_CFBD, SOURCE_ESPN, CFBDrive, CFBGame, CFBGameLine, CFBGamePlayCheck, CFBPlay, CFBPlayer,
                     CFBPlayerGameStats, CFBPollRanking, CFBRecruit, CFBReturningProduction, CFBRosterEntry,
                     CFBTeamExternalId, CFBTeamGameStats, CFBTeamRecruiting, CFBTeamTalent, CFBTransfer)
from .pbp_score import derive_running_score, frozen_clock, has_try

BATCH = 2000


# ── Pure helpers ─────────────────────────────────────────────────────────────

def clock_seconds(clock) -> int | None:
    if not isinstance(clock, dict):
        return None
    m, s = clock.get("minutes"), clock.get("seconds")
    if m is None and s is None:
        return None
    return int(m or 0) * 60 + int(s or 0)


def to_int(value) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def to_float(value) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def duplicates(values) -> list:
    return sorted(k for k, n in Counter(values).items() if n > 1)


class GameSides:
    """A game's two teams, for mapping a row's team name or home/away flag to a team id."""

    def __init__(self, game_id: int, home_id: int, away_id: int, home_name: str, away_name: str):
        self.game_id, self.home_id, self.away_id = game_id, home_id, away_id
        self.names = {home_name: home_id, away_name: away_id}

    def by_name(self, name: str) -> int | None:
        return self.names.get(name)

    def other(self, team_id: int) -> int:
        return self.away_id if team_id == self.home_id else self.home_id


def is_espn_id(value) -> bool:
    """CFBD republishes ESPN's ids; a non-positive id is CFBD's own (plays from another feed) and is never
    stored: espn_id must be ESPN's id, and CFBD's own ids repeat across games."""
    v = to_int(value)
    return v is not None and v > 0


def parse_drive(row: dict, sides: GameSides) -> dict | None:
    """CFBD /drives row -> CFBDrive values; None when the offense is neither side of the game."""
    home_off = row.get("isHomeOffense")
    offense = sides.by_name(row.get("offense"))
    if offense is None and home_off is not None:
        offense = sides.home_id if home_off else sides.away_id
    if offense is None:
        return None
    return {
        "espn_id": int(row["id"]),
        "drive_number": to_int(row.get("driveNumber")),
        "offense_id": offense,
        "defense_id": sides.other(offense),
        "is_home_offense": offense == sides.home_id,
        "scoring": bool(row.get("scoring")),
        "result": (row.get("driveResult") or "")[:40],
        "start_period": to_int(row.get("startPeriod")),
        "start_yards_to_goal": to_int(row.get("startYardsToGoal")),
        "start_clock": clock_seconds(row.get("startTime")),
        "end_period": to_int(row.get("endPeriod")),
        "end_yards_to_goal": to_int(row.get("endYardsToGoal")),
        "end_clock": clock_seconds(row.get("endTime")),
        "elapsed": clock_seconds(row.get("elapsed")),
        "plays": to_int(row.get("plays")),
        "yards": to_int(row.get("yards")),
    }


def parse_play(row: dict, sides: GameSides) -> dict | None:
    """CFBD /plays row -> CFBPlay values (without sequence and derived score); None when the offense is
    neither side of the game. The source's offenseScore / defenseScore are dropped (CFB-1 ruling)."""
    offense = sides.by_name(row.get("offense"))
    if offense is None:
        defense = sides.by_name(row.get("defense"))
        if defense is None:
            return None
        offense = sides.other(defense)
    return {
        "espn_id": int(row["id"]),
        "drive_espn_id": to_int(row.get("driveId")),
        "drive_number": to_int(row.get("driveNumber")),
        "play_number": to_int(row.get("playNumber")),
        "offense_id": offense,
        "defense_id": sides.other(offense),
        "period": to_int(row.get("period")) or 0,
        "clock": clock_seconds(row.get("clock")),
        "offense_timeouts": to_int(row.get("offenseTimeouts")),
        "defense_timeouts": to_int(row.get("defenseTimeouts")),
        "down": to_int(row.get("down")),
        "distance": to_int(row.get("distance")),
        "yard_line": to_int(row.get("yardline")),
        "yards_to_goal": to_int(row.get("yardsToGoal")),
        "yards_gained": to_int(row.get("yardsGained")),
        "play_type": (row.get("playType") or "")[:60],
        "play_text": row.get("playText") or "",
        "scoring": bool(row.get("scoring")),
        "wallclock": parse_dt(row.get("wallclock")),
        "cfbd_ppa": to_float(row.get("ppa")),
    }


def display_clock_seconds(value) -> int | None:
    """ESPN clock {"displayValue": "M:SS"} (or the bare string) -> seconds."""
    if isinstance(value, dict):
        value = value.get("displayValue")
    if not value or ":" not in str(value):
        return None
    m, _, s = str(value).partition(":")
    try:
        return int(m) * 60 + int(float(s))
    except ValueError:
        return None


def parse_espn_summary(data: dict, team_pk_by_espn: dict[int, int]) -> tuple[list[dict], list[dict], Counter]:
    """ESPN /summary drives -> (drives, plays, skipped), in the same values as parse_drive / parse_play.

    ESPN's drive and play ids are the ids CFBD republishes, and its play types are the same names. Field
    mapping (checked against CFBD on shared plays): offense = the play's start.team (kicking team on kicks, as
    CFBD); yard_line / yards_to_goal / down / distance from start; yards_gained = statYardage. Drive numbers
    are ESPN's drive order; a drive's yards to goal come from its yardLine (distance from the home goal line)
    and which side has the ball. Per-play timeouts and PPA are not in the summary (null). team_pk_by_espn
    holds this game's two teams only; a row naming any other team is skipped and counted."""
    drives, plays, skipped = [], [], Counter()
    home_espn = next((int(c["team"]["id"]) for c in
                      ((data.get("header") or {}).get("competitions") or [{}])[0].get("competitors", [])
                      if c.get("homeAway") == "home"), None)
    home_pk = team_pk_by_espn.get(home_espn)

    def other(pk):
        return next((v for v in team_pk_by_espn.values() if v != pk), None)

    def ytg(yard_line, offense_pk):
        if yard_line is None or home_pk is None:
            return None
        return 100 - yard_line if offense_pk == home_pk else yard_line

    for n, dr in enumerate((data.get("drives") or {}).get("previous") or [], start=1):
        drive_team = team_pk_by_espn.get(to_int((dr.get("team") or {}).get("id")))
        drive_id = to_int(dr.get("id"))
        start, end = dr.get("start") or {}, dr.get("end") or {}
        if drive_team is None or drive_id is None:
            skipped["drive_team_unmatched"] += 1
        else:
            drives.append({
                "espn_id": drive_id,
                "drive_number": n,
                "offense_id": drive_team,
                "defense_id": other(drive_team),
                "is_home_offense": drive_team == home_pk,
                "scoring": bool(dr.get("isScore")),
                "result": (dr.get("result") or dr.get("displayResult") or "")[:40],
                "start_period": to_int((start.get("period") or {}).get("number")),
                "start_yards_to_goal": ytg(to_int(start.get("yardLine")), drive_team),
                "start_clock": display_clock_seconds(start.get("clock")),
                "end_period": to_int((end.get("period") or {}).get("number")),
                "end_yards_to_goal": ytg(to_int(end.get("yardLine")), drive_team),
                "end_clock": display_clock_seconds(end.get("clock")),
                "elapsed": display_clock_seconds(dr.get("timeElapsed")),
                "plays": to_int(dr.get("offensivePlays")),
                "yards": to_int(dr.get("yards")),
            })
        for k, p in enumerate(dr.get("plays") or [], start=1):
            pstart = p.get("start") or {}
            participants = {t.get("type"): to_int(t.get("id")) for t in p.get("teamParticipants") or []}
            offense = (team_pk_by_espn.get(to_int((pstart.get("team") or {}).get("id")))
                       or team_pk_by_espn.get(participants.get("offense")) or drive_team)
            if offense is None or to_int(p.get("id")) is None:
                skipped["play_team_unmatched"] += 1
                continue
            plays.append({
                "espn_id": int(p["id"]),
                "drive_espn_id": drive_id,
                "drive_number": n,
                "play_number": k,
                "offense_id": offense,
                "defense_id": other(offense),
                "period": to_int((p.get("period") or {}).get("number")) or 0,
                "clock": display_clock_seconds(p.get("clock")),
                "offense_timeouts": None,
                "defense_timeouts": None,
                "down": to_int(pstart.get("down")),
                "distance": to_int(pstart.get("distance")),
                "yard_line": to_int(pstart.get("yardLine")),
                "yards_to_goal": to_int(pstart.get("yardsToEndzone")),
                "yards_gained": to_int(p.get("statYardage")),
                "play_type": ((p.get("type") or {}).get("text") or "")[:60],
                "play_text": p.get("text") or "",
                "scoring": bool(p.get("scoringPlay")),
                "wallclock": parse_dt(p.get("wallclock")),
                "cfbd_ppa": None,
                # ESPN's own scoring fields: used to score this play (pbp_score.espn_score_event), not stored
                "_espn": {
                    "scoring_type": (p.get("scoringType") or {}).get("abbreviation"),
                    "pat_id": to_int((p.get("pointAfterAttempt") or {}).get("id")),
                    "pat_value": to_int((p.get("pointAfterAttempt") or {}).get("value")),
                    "end_team_id": team_pk_by_espn.get(to_int(((p.get("end") or {}).get("team") or {}).get("id"))),
                },
            })
    return drives, plays, skipped


def espn_field_coverage(plays_by_game: dict[int, list[dict]]) -> dict:
    """How much of ESPN's flagged scoring plays carry the fields ESPN plays are scored from (before scoring):
    scoringType; on touchdowns a pointAfterAttempt that is not "Not Available"; an end.team of the game."""
    c = Counter()
    for rows in plays_by_game.values():
        for p in rows:
            if not p["scoring"]:
                continue
            e = p.get("_espn") or {}
            c["scoring_plays"] += 1
            c["with_scoring_type"] += bool(e.get("scoring_type"))
            c["with_end_team"] += e.get("end_team_id") is not None
            if e.get("scoring_type") == "TD":
                c["touchdowns"] += 1
                c["td_with_try_field"] += e.get("pat_id") not in (None, 0)
    n, t = c["scoring_plays"] or 1, c["touchdowns"] or 1
    return {**c, "pct_scoring_type": c["with_scoring_type"] / n, "pct_end_team": c["with_end_team"] / n,
            "pct_td_try_field": c["td_with_try_field"] / t}


def dedupe_by_id(rows: list[dict]) -> tuple[list[dict], int, list]:
    """One row per espn_id: identical duplicates dropped (count returned); ids whose rows differ returned."""
    by_id: dict = {}
    dropped, differing = 0, []
    for r in rows:
        prev = by_id.get(r["espn_id"])
        if prev is None:
            by_id[r["espn_id"]] = r
        elif prev == r:
            dropped += 1
        else:
            differing.append(r["espn_id"])
    return list(by_id.values()), dropped, differing


def closes(derived: dict | None, game: CFBGame) -> bool | None:
    """Whether a source's derived final equals the game's final; None when the source had no plays."""
    if derived is None:
        return None
    return (derived["home"], derived["away"]) == (game.home_points, game.away_points)


def choose_source(cfbd: dict | None, espn: dict | None, game: CFBGame) -> str | None:
    """The source a game's drives and plays are stored from, whole: CFBD when its plays close, else ESPN when
    its plays close, else CFBD when it has plays, else ESPN when it has plays, else None. cfbd / espn: the
    derived final {home, away} or None when that source had no plays."""
    if closes(cfbd, game):
        return SOURCE_CFBD
    if closes(espn, game):
        return SOURCE_ESPN
    if cfbd is not None:
        return SOURCE_CFBD
    if espn is not None:
        return SOURCE_ESPN
    return None


CAUSE_NO_PLAYS = "source: no plays from either source"
CAUSE_LIST_FINAL = "source: ESPN's scoring list does not sum to the final"
CAUSE_MISSING = "source: listed scoring play missing from the stored source's plays"
CAUSE_CONTRADICTS = "source: ESPN's play fields contradict its own scoring list"
CAUSE_ID_MISMATCH = "source: the source's play ids carry different plays than ESPN's list"
CAUSE_TRY_MISSING = "source: touchdown try missing from the source's text"
CAUSE_PARSER = "parser or unproven"
SOURCE_SIDE_CAUSES = {CAUSE_NO_PLAYS, CAUSE_LIST_FINAL, CAUSE_MISSING, CAUSE_CONTRADICTS,
                      CAUSE_ID_MISMATCH, CAUSE_TRY_MISSING}
ID_MISMATCH_MIN = 3   # Dec 13 ruling: at least 3 id-matched plays with a different period or team


def espn_scoring_list(summary: dict | None, team_pk_by_espn: dict[int, int], home_id: int | None = None,
                      away_id: int | None = None) -> list[dict] | None:
    """ESPN's scoringPlays as [{id, team_id, listed_team_id, points or None, zero, home, away, period, clock}], in
    ESPN's order; None without a summary. points is the change in ESPN's running score, None when that change
    is not one side's gain (the list then went backwards). zero: the entry changes neither score (a re-listing).
    team_id is the side the score moved for when home_id / away_id are given (Dec 13 ruling: the list's own
    team field sometimes names the other team), else the listed team; listed_team_id is the team field.

    An entry where both sides gain (ESPN folding an unlisted score, e.g. a defensive two-point return, into the
    next one) is split into one entry per side's gain, both with split True and the entry's id and totals
    (Dec 13 ruling), unless the list has already gone backwards: such an entry re-adds what a reversal took away
    (Kansas @ Oklahoma 2022: -7/-7, then +7/+14) and stays one entry with points None."""
    if summary is None:
        return None
    out, prev, went_back = [], (0, 0), False
    for sp in summary.get("scoringPlays") or []:
        h, a = to_int(sp.get("homeScore")) or 0, to_int(sp.get("awayScore")) or 0
        dh, da = h - prev[0], a - prev[1]
        prev = (h, a)
        points = dh if dh > 0 and da == 0 else da if da > 0 and dh == 0 else None
        listed = team_pk_by_espn.get(to_int((sp.get("team") or {}).get("id")))
        period, clock = to_int((sp.get("period") or {}).get("number")), display_clock_seconds(sp.get("clock"))
        if dh > 0 and da > 0 and home_id is not None and not went_back:
            for team, gain in ((home_id, dh), (away_id, da)):
                out.append({"id": to_int(sp.get("id")), "team_id": team, "listed_team_id": listed, "points": gain,
                            "zero": False, "home": h, "away": a, "backwards": False, "split": True,
                            "period": period, "clock": clock})
            continue
        went_back = went_back or dh < 0 or da < 0
        mover = (home_id if dh > 0 else away_id) if points is not None and home_id is not None else None
        out.append({"id": to_int(sp.get("id")), "team_id": mover or listed, "listed_team_id": listed,
                    "points": points, "zero": dh == 0 and da == 0, "home": h, "away": a,
                    "backwards": dh < 0 or da < 0,
                    "period": to_int((sp.get("period") or {}).get("number")),
                    "clock": display_clock_seconds(sp.get("clock"))})
    return out


def _source_items(scoring_list: list[dict], plays: list[dict]) -> dict:
    """One source's differences from ESPN's scoring list: listed scores it lacks (matched by play id, then by
    period + clock + team for lists whose ids are not play ids), listed scores it credits differently, and
    scores it credits that the list does not have. Each wrong / extra item notes whether the source scored it
    from ESPN's own play fields (by_fields).

    Dec 13 ruling: listed entries that change no score (+0 re-listings) are not scores and are skipped. Also
    returned: id_mismatch, the listed scores whose play id the source uses for a play in a different period or
    scored for a different team; try_missing, listed 7- or 8-point touchdowns the source credits to the same
    team for 6 because its text has no try."""
    by_id = {p["espn_id"]: p for p in plays}
    scored = {p["espn_id"]: p for p in plays if p["score_points"]}
    matched, missing, wrong, id_mismatch, try_missing = set(), [], [], [], []
    for e in scoring_list:
        if e.get("zero"):
            continue
        p = by_id.get(e["id"])
        if p is not None and e.get("split") and p["score_team_id"] != e["team_id"]:
            p = None   # the other side's half of a split entry: matched by period + clock + team, or missing
        if p is not None and (p["period"] != e["period"] or (p["score_points"] and p["score_team_id"] != e["team_id"])):
            id_mismatch.append({"id": e["id"], "list": [e["period"], e["team_id"]],
                                "source": [p["period"], p["score_team_id"]]})
        if p is None:
            p = next((q for q in scored.values() if q["espn_id"] not in matched and q["period"] == e["period"]
                      and q["clock"] == e["clock"] and q["score_team_id"] == e["team_id"]), None)
        if p is None:
            missing.append(e["id"])
            continue
        matched.add(p["espn_id"])
        if p["score_team_id"] != e["team_id"] or (e["points"] is not None and p["score_points"] != e["points"]):
            item = {"id": p["espn_id"], "list": [e["team_id"], e["points"]],
                    "derived": [p["score_team_id"], p["score_points"]], "by_fields": p.get("_by_fields", False)}
            if (not item["by_fields"] and p["score_team_id"] == e["team_id"] and p["score_points"] == 6
                    and e["points"] in (7, 8) and not has_try(p.get("play_text") or "")):
                try_missing.append(item)
            else:
                wrong.append(item)
    extra = [{"id": i, "points": p["score_points"], "by_fields": p.get("_by_fields", False)}
             for i, p in scored.items() if i not in matched]
    return {"missing": missing, "wrong": wrong, "extra": extra, "id_mismatch": id_mismatch,
            "try_missing": try_missing}


FLAG_CAP = 0.015           # 2025+ (Dec 11): flagged games, all source-side, at most 1.5% of completed games
FLAG_STOP = 0.10           # 2014-2024 (Dec 12): no cap, but a season with more than 10% flagged stops
CAP_FROM_SEASON = 2025


def pass_bar(season: int, n_completed: int, flags: list[dict]) -> dict:
    """The pass bar, checked before any write. Every season: zero parser-caused or unproven failures.
    2025 on (Dec 11): flagged games at most 1.5% of completed games. 2014-2024 (Dec 12): every source-side
    failure proven and flagged, no cap; the season stops if more than 10% of its completed games are flagged."""
    parser = [f for f in flags if not f["source_side"]]
    if season >= CAP_FROM_SEASON:
        limit, rule = int(FLAG_CAP * n_completed), f"flagged <= {FLAG_CAP:.1%} of {n_completed}"
    else:
        limit, rule = int(FLAG_STOP * n_completed), f"no cap; stop if flagged > {FLAG_STOP:.0%} of {n_completed}"
    return {"passed": not parser and len(flags) <= limit, "parser": len(parser), "flagged": len(flags),
            "limit": limit, "rule": f"zero parser/unproven failures; {rule} (= {limit})"}


def skip_no_plays(season: int, bar: dict, flags: list[dict], non_espn_by_game: dict) -> dict:
    """Pre-ruling (Dec 12, after 2022): a 2014-2024 season over the 10% stop whose excess is entirely no-plays
    games where CFBD has only its other-feed (non-ESPN-id) plays is skipped (nothing written, the run goes on to
    the next season). Anything else that fails the bar stops the run: a parser / unproven game, a cause outside
    the known source-side ones, or an excess not covered by those no-plays games."""
    no_plays_neg = [f["espn_id"] for f in flags
                    if f["cause"] == CAUSE_NO_PLAYS and non_espn_by_game.get(f["espn_id"], 0) > 0]
    known = all(f["cause"] in SOURCE_SIDE_CAUSES for f in flags)
    skip = (not bar["passed"] and season < CAP_FROM_SEASON and bar["parser"] == 0 and known
            and bar["flagged"] - len(no_plays_neg) <= bar["limit"])
    return {"skip": skip, "no_plays": sum(1 for f in flags if f["cause"] == CAUSE_NO_PLAYS),
            "no_plays_cfbd_other_feed_only": len(no_plays_neg), "known_causes": known,
            "flagged_without_them": bar["flagged"] - len(no_plays_neg)}


def flags_by_team(flags: list[dict], games: dict) -> Counter:
    """Flagged games per team (each team in a flagged game counts it once)."""
    c = Counter()
    for f in flags:
        g = games[f["espn_id"]]
        c[g.home_team.school] += 1
        c[g.away_team.school] += 1
    return c


def classify_flagged(game: CFBGame, scoring_list: list[dict] | None, source_plays: dict[str, list[dict]]) -> dict:
    """Why a game's plays close from neither source, and which source to store. source_plays: source -> that
    source's derived plays (score_points / score_team_id / _by_fields set), only sources with plays.
    Returns {cause, source_side, store, detail}.

    A source's failure is source-side (proven with ESPN's scoring list) when every difference is one of:
    a listed score its plays lack; or, for ESPN plays scored from ESPN's own fields, a score those fields
    credit differently from ESPN's list. With no differences at all but no closure, it is source-side only
    when ESPN's list itself goes backwards and every score came from ESPN's fields; that is filed as
    CAUSE_CONTRADICTS (Dec 13 ruling; the evidence carries list_backwards). Any other difference is
    the parser's (or unproven). The game is source-side when some source's failure is; that source is stored
    (CFBD first). Also source-side: no plays from either source; ESPN's list not summing to the final.

    Dec 13 ruling: a source whose play ids carry different plays than the list (at least ID_MISMATCH_MIN
    id-matched plays in a different period or for a different team) is source-side whatever its other
    differences. A touchdown the source credits 6 where the list has 7 or 8, same team, with no try in its text,
    is source-side: the cause is CAUSE_TRY_MISSING when those are its only differences, else the evidence keeps
    them under try_missing."""
    if not source_plays:
        return {"cause": CAUSE_NO_PLAYS, "source_side": True, "store": None, "detail": {}}
    first = SOURCE_CFBD if SOURCE_CFBD in source_plays else SOURCE_ESPN
    if scoring_list is None:
        return {"cause": CAUSE_PARSER, "source_side": False, "store": first, "detail": {"why": "no ESPN summary"}}
    last = (scoring_list[-1]["home"], scoring_list[-1]["away"]) if scoring_list else (0, 0)
    if last != (game.home_points, game.away_points):
        return {"cause": CAUSE_LIST_FINAL, "source_side": True, "store": first, "detail": {"list_final": list(last)}}
    backwards = any(e["backwards"] for e in scoring_list)
    detail, verdict = {}, {}
    for src in (SOURCE_CFBD, SOURCE_ESPN):
        if src not in source_plays:
            continue
        items = _source_items(scoring_list, source_plays[src])
        detail[src] = items
        unexplained = [w for w in items["wrong"] + items["extra"] if not (src == SOURCE_ESPN and w["by_fields"])]
        if len(items["id_mismatch"]) >= ID_MISMATCH_MIN:
            verdict[src] = CAUSE_ID_MISMATCH
        elif unexplained:
            verdict[src] = None
        elif items["missing"]:
            verdict[src] = CAUSE_MISSING
        elif items["wrong"] or items["extra"]:
            verdict[src] = CAUSE_CONTRADICTS
        elif items["try_missing"]:
            verdict[src] = CAUSE_TRY_MISSING
        elif src == SOURCE_ESPN and backwards and all(p.get("_by_fields") for p in source_plays[src]
                                                      if p["score_points"]):
            verdict[src] = CAUSE_CONTRADICTS
            detail[src]["list_backwards"] = True
        else:
            verdict[src] = None
    for src in (SOURCE_CFBD, SOURCE_ESPN):
        if verdict.get(src):
            return {"cause": verdict[src], "source_side": True, "store": src, "detail": detail}
    return {"cause": CAUSE_PARSER, "source_side": False, "store": first, "detail": detail}


def derive_game(plays: list[dict], home_id: int, source: str = SOURCE_CFBD,
                team_names: dict[int, list[str]] | None = None) -> dict:
    """Order a game's parsed plays by play id, derive the running score and score events in place.
    Returns {home, away} (the derived final). ESPN plays are scored from their own fields (source ESPN);
    CFBD plays from type + text only: ESPN fields are never applied to them."""
    if source == SOURCE_CFBD and any("_espn" in p for p in plays):
        raise ValueError("ESPN scoring fields on plays derived as CFBD")
    plays.sort(key=lambda p: p["espn_id"])
    rows = []
    for p in plays:
        row = {"offense_id": p["offense_id"], "defense_id": p["defense_id"], "play_type": p["play_type"],
               "scoring": p["scoring"], "text": p["play_text"], "period": p.get("period"),
               "clock": p.get("clock"), "drive": p.get("drive_espn_id")}
        if source == SOURCE_ESPN and p.get("_espn") is not None:
            row["espn"] = p["_espn"]
        rows.append(row)
    after, events = derive_running_score(rows, home_id, team_names)
    by_index = {e["index"]: e for e in events}
    for i, p in enumerate(plays):
        p["sequence"] = i + 1
        p["home_score"], p["away_score"] = after[i]
        e = by_index.get(i)
        p["score_points"] = e["points"] if e else 0
        p["score_team_id"] = e["team_id"] if e else None
        p["_by_fields"] = bool(e and e.get("by_fields"))
    home, away = after[-1] if after else (0, 0)
    return {"home": home, "away": away}


def player_stat_rows(row: dict, sides_by_home_away: dict) -> tuple[dict, Counter]:
    """CFBD /games/players row (one game) -> {(team_id, player espn id): {"name", "stats": {cat: {type: v}}}}.
    Athletes without a positive numeric id (team aggregate rows) are skipped and counted."""
    out: dict = {}
    skipped = Counter()
    for team in row.get("teams") or []:
        team_id = sides_by_home_away.get(team.get("homeAway"))
        if team_id is None:
            skipped["team_side"] += 1
            continue
        for cat in team.get("categories") or []:
            for typ in cat.get("types") or []:
                for a in typ.get("athletes") or []:
                    pid = to_int(a.get("id"))
                    if pid is None or pid <= 0:
                        skipped["no_player_id"] += 1
                        continue
                    entry = out.setdefault((team_id, pid), {"name": a.get("name") or "", "stats": {}})
                    entry["stats"].setdefault(cat.get("name") or "", {})[typ.get("name") or ""] = a.get("stat")
    return out, skipped


# ── Name maps ────────────────────────────────────────────────────────────────

def team_by_cfbd_school() -> dict[str, int]:
    """CFBD school name -> team id, from the cfbd external names written by the games ingest."""
    rows = CFBTeamExternalId.objects.filter(source=SOURCE_CFBD).values_list("external_name", "team_id")
    counts = Counter(name for name, _ in rows)
    return {name: tid for name, tid in rows if name and counts[name] == 1}


# ── Writers ──────────────────────────────────────────────────────────────────

def _bulk(model, objs):
    for i in range(0, len(objs), BATCH):
        model.objects.bulk_create(objs[i:i + BATCH])


@transaction.atomic
def write_drives_and_plays(games: dict[int, CFBGame], drives: dict[int, list[dict]],
                           plays: dict[int, list[dict]], sources: dict[int, str] | None = None,
                           per_source: dict[int, dict] | None = None) -> dict:
    """Replace drives, plays and play checks of `games` (espn id -> CFBGame). drives / plays: game espn id ->
    parsed rows (plays already derived), each game's rows from one source: sources[gid] (default CFBD).
    per_source[gid]: {"cfbd": derived final or None, "cfbd_plays", "espn": ..., "espn_plays"} for the check.
    Returns counts and the per-game checks."""
    sources = sources or {}
    per_source = per_source or {}
    game_pks = [g.pk for g in games.values()]
    CFBPlay.objects.filter(game_id__in=game_pks).delete()
    CFBDrive.objects.filter(game_id__in=game_pks).delete()
    CFBGamePlayCheck.objects.filter(game_id__in=game_pks).delete()

    drive_objs = [CFBDrive(game_id=games[gid].pk, source=sources.get(gid, SOURCE_CFBD), **d)
                  for gid, rows in drives.items() for d in rows]
    _bulk(CFBDrive, drive_objs)
    drive_pk = dict(CFBDrive.objects.filter(game_id__in=game_pks).values_list("espn_id", "id"))

    play_objs, checks, frozen_ids = [], [], []
    for gid, rows in plays.items():
        game = games[gid]
        no_drive = 0
        by_drive = defaultdict(list)
        for p in rows:
            values = {k: v for k, v in p.items() if k != "drive_espn_id" and not k.startswith("_")}
            dpk = drive_pk.get(p["drive_espn_id"])
            if dpk is None:
                no_drive += 1
            else:
                by_drive[p["drive_espn_id"]].append(p["clock"])
            play_objs.append(CFBPlay(game_id=game.pk, drive_id=dpk, source=sources.get(gid, SOURCE_CFBD), **values))
        frozen = [d for d, clocks in by_drive.items() if frozen_clock(clocks)]
        frozen_ids += frozen
        last = rows[-1] if rows else {"home_score": 0, "away_score": 0}
        alt = per_source.get(gid, {})
        alt_fields = {}
        for src in (SOURCE_CFBD, SOURCE_ESPN):
            derived = alt.get(src)
            alt_fields.update({
                f"{src}_plays": alt.get(f"{src}_plays"),
                f"{src}_derived_home": derived["home"] if derived else None,
                f"{src}_derived_away": derived["away"] if derived else None,
                f"{src}_closes": closes(derived, game),
            })
        checks.append(CFBGamePlayCheck(
            game_id=game.pk, source=sources.get(gid, SOURCE_CFBD), plays=len(rows), drives=len(drives.get(gid, [])),
            derived_home=last["home_score"], derived_away=last["away_score"],
            matches_final=(last["home_score"], last["away_score"]) == (game.home_points, game.away_points),
            frozen_clock_drives=len(frozen), plays_without_drive=no_drive,
            flag_cause=(alt.get("flag_cause") or "")[:80], flag_evidence=alt.get("flag_evidence") or {},
            **alt_fields))
    _bulk(CFBPlay, play_objs)
    _bulk(CFBGamePlayCheck, checks)
    if frozen_ids:
        for i in range(0, len(frozen_ids), BATCH):
            CFBDrive.objects.filter(espn_id__in=frozen_ids[i:i + BATCH]).update(frozen_clock=True)
    return {"drives": len(drive_objs), "plays": len(play_objs), "checks": checks,
            "frozen_drives": len(frozen_ids)}


def upsert_players(players: dict[int, dict]) -> int:
    """players: espn id -> {name, first_name, last_name, position}. Creates new players; fills names and
    position on existing ones (a roster's values win over a box score's)."""
    existing = {p.espn_id: p for p in CFBPlayer.objects.filter(espn_id__in=list(players))}
    new, changed = [], []
    for pid, v in players.items():
        p = existing.get(pid)
        if p is None:
            new.append(CFBPlayer(espn_id=pid, name=v["name"][:120] or f"Player {pid}",
                                 first_name=(v.get("first_name") or "")[:60],
                                 last_name=(v.get("last_name") or "")[:60],
                                 position=(v.get("position") or "")[:10]))
            continue
        dirty = False
        for field in ("name", "first_name", "last_name", "position"):
            value = (v.get(field) or "")[:120 if field == "name" else 60 if field != "position" else 10]
            if value and getattr(p, field) != value:
                setattr(p, field, value)
                dirty = True
        if dirty:
            changed.append(p)
    _bulk(CFBPlayer, new)
    if changed:
        CFBPlayer.objects.bulk_update(changed, ["name", "first_name", "last_name", "position"], batch_size=BATCH)
    return len(new)


@transaction.atomic
def write_team_game_stats(games: dict[int, CFBGame], rows: list[dict]) -> dict:
    game_pks = [g.pk for g in games.values()]
    CFBTeamGameStats.objects.filter(game_id__in=game_pks).delete()
    objs, skipped = [], Counter()
    for r in rows:
        game = games.get(int(r["id"]))
        if game is None:
            skipped["not_our_game"] += 1
            continue
        for t in r.get("teams") or []:
            tid = to_int(t.get("teamId"))
            team_pk = {game.home_team.espn_id: game.home_team_id, game.away_team.espn_id: game.away_team_id}.get(tid)
            if team_pk is None:
                skipped["team_not_in_game"] += 1
                continue
            objs.append(CFBTeamGameStats(
                game_id=game.pk, team_id=team_pk, is_home=team_pk == game.home_team_id, points=to_int(t.get("points")),
                stats={s.get("category"): s.get("stat") for s in t.get("stats") or []}, source=SOURCE_CFBD))
    _bulk(CFBTeamGameStats, objs)
    return {"rows": len(objs), "skipped": dict(skipped)}


ROSTER_RULE_MAX_ROWS = 20   # Dec 13 ruling: a season with more affected player box rows stops


def roster_team_ids(rows: list[dict], by_school: dict[str, int]) -> dict[int, set[int]]:
    """CFBD season roster rows -> {athlete id: team ids whose roster lists it}."""
    out: dict[int, set[int]] = {}
    for r in rows:
        pid, tid = to_int(r.get("id")), by_school.get(r.get("team"))
        if pid is not None and pid > 0 and tid is not None:
            out.setdefault(pid, set()).add(tid)
    return out


def resolve_both_teams(parsed: list[tuple], roster: dict[int, set[int]]) -> tuple[list[tuple], list[dict]]:
    """Roster rule (Dec 13 ruling) for an athlete id CFBD lists for both teams of a game: keep the side whose
    season roster lists the id and drop the other; drop both when neither or both rosters list it. parsed:
    [(game pk, team pk, athlete id, stats)]. Returns (rows kept, one log entry per case)."""
    sides: dict[tuple, list[int]] = {}
    for g, t, pid, _ in parsed:
        sides.setdefault((g, pid), []).append(t)
    cases, keep = [], {}
    for (g, pid), teams in sides.items():
        if len(teams) < 2:
            continue
        listed = [t for t in teams if t in roster.get(pid, set())]
        kept = listed[0] if len(listed) == 1 else None
        keep[(g, pid)] = kept
        cases.append({"game": g, "athlete": pid, "teams": teams, "roster_lists": listed, "kept": kept,
                      "rows": len(teams), "dropped": len(teams) - (kept is not None)})
    out = [r for r in parsed if (r[0], r[2]) not in keep or keep[(r[0], r[2])] == r[1]]
    return out, cases


@transaction.atomic
def write_player_game_stats(games: dict[int, CFBGame], rows: list[dict],
                            roster: dict[int, set[int]] | None = None) -> dict:
    """roster: {athlete id: team ids} from the season roster (roster_team_ids) for the roster rule; an id
    listed for both teams of a game with no roster is dropped from both."""
    game_pks = [g.pk for g in games.values()]
    CFBPlayerGameStats.objects.filter(game_id__in=game_pks).delete()
    parsed, skipped = [], Counter()
    players = {}
    for r in rows:
        game = games.get(int(r["id"]))
        if game is None:
            skipped["not_our_game"] += 1
            continue
        stats, sk = player_stat_rows(r, {"home": game.home_team_id, "away": game.away_team_id})
        skipped.update(sk)
        for (team_pk, pid), v in stats.items():
            parsed.append((game.pk, team_pk, pid, v["stats"]))
            players.setdefault(pid, {"name": v["name"]})
    parsed, cases = resolve_both_teams(parsed, roster or {})
    affected = sum(c["rows"] for c in cases)
    if affected > ROSTER_RULE_MAX_ROWS:
        raise AssertionError(f"roster rule: {affected} player box rows affected (> {ROSTER_RULE_MAX_ROWS}): "
                             f"{cases[:5]}")
    dup = duplicates((g, pid) for g, _, pid, _ in parsed)
    if dup:
        raise AssertionError(f"player listed for both teams of a game after the roster rule: {dup[:5]}")
    created = upsert_players(players)
    player_pk = dict(CFBPlayer.objects.filter(espn_id__in=list(players)).values_list("espn_id", "id"))
    _bulk(CFBPlayerGameStats, [CFBPlayerGameStats(game_id=g, team_id=t, player_id=player_pk[pid], stats=s,
                                                  source=SOURCE_CFBD) for g, t, pid, s in parsed])
    return {"rows": len(parsed), "players_created": created, "skipped": dict(skipped),
            "roster_rule": {"cases": len(cases), "rows_affected": affected,
                            "rows_dropped": sum(c["dropped"] for c in cases)}, "roster_rule_cases": cases}


@transaction.atomic
def write_rankings(season: int, rows: list[dict], team_pk_by_espn: dict[int, int]) -> dict:
    CFBPollRanking.objects.filter(season=season).delete()
    objs, unmatched, polls = [], Counter(), Counter()
    for week in rows:
        for poll in week.get("polls") or []:
            name = poll.get("poll")
            if name not in CFBPollRanking.POLLS:
                continue
            for r in poll.get("ranks") or []:
                team_pk = team_pk_by_espn.get(to_int(r.get("teamId")))
                if team_pk is None:
                    unmatched[r.get("school")] += 1
                    continue
                polls[(name, week.get("seasonType"), week.get("week"))] += 1
                objs.append(CFBPollRanking(
                    season=season, season_type=week.get("seasonType"), week=int(week["week"]), poll=name,
                    team_id=team_pk, rank=int(r["rank"]), first_place_votes=to_int(r.get("firstPlaceVotes")),
                    points=to_int(r.get("points"))))
    dup = duplicates((o.season_type, o.week, o.poll, o.team_id) for o in objs)
    if dup:
        raise AssertionError(f"team ranked twice in one poll week: {dup[:5]}")
    _bulk(CFBPollRanking, objs)
    weeks = Counter(p for p, _, _ in polls)
    return {"rows": len(objs), "poll_weeks": dict(weeks), "unmatched": dict(unmatched)}


@transaction.atomic
def write_recruits(season: int, rows: list[dict], by_school: dict[str, int]) -> dict:
    CFBRecruit.objects.filter(year=season).delete()
    dup = duplicates(to_int(r.get("id")) for r in rows)
    if dup:
        raise AssertionError(f"duplicate recruit ids: {dup[:5]}")
    objs, unmatched = [], Counter()
    for r in rows:
        committed = r.get("committedTo") or ""
        team = by_school.get(committed)
        if committed and team is None:
            unmatched[committed] += 1
        objs.append(CFBRecruit(
            cfbd_id=int(r["id"]), athlete_id=to_int(r.get("athleteId")), recruit_type=r.get("recruitType") or "",
            year=int(r.get("year") or season), ranking=to_int(r.get("ranking")), name=(r.get("name") or "")[:120],
            school=(r.get("school") or "")[:120], committed_to=committed[:100], team_id=team,
            position=(r.get("position") or "")[:20], height=to_float(r.get("height")), weight=to_int(r.get("weight")),
            stars=to_int(r.get("stars")), rating=to_float(r.get("rating")), city=(r.get("city") or "")[:100],
            state=(r.get("stateProvince") or "")[:60], country=(r.get("country") or "")[:60]))
    _bulk(CFBRecruit, objs)
    return {"rows": len(objs), "committed_unmatched": sum(unmatched.values()),
            "committed_unmatched_schools": len(unmatched)}


@transaction.atomic
def write_team_season_values(season: int, recruiting: list[dict], talent: list[dict],
                             returning: list[dict], by_school: dict[str, int]) -> dict:
    out = {}
    CFBTeamRecruiting.objects.filter(season=season).delete()
    objs, unmatched = [], []
    for r in recruiting:
        tid = by_school.get(r.get("team"))
        if tid is None:
            unmatched.append(r.get("team"))
            continue
        objs.append(CFBTeamRecruiting(season=season, team_id=tid, rank=to_int(r.get("rank")),
                                      points=to_float(r.get("points"))))
    _assert_one_per_team(objs, "team recruiting")
    _bulk(CFBTeamRecruiting, objs)
    out["team_recruiting"] = {"rows": len(objs), "unmatched": unmatched}

    CFBTeamTalent.objects.filter(season=season).delete()
    objs, unmatched = [], []
    for r in talent:
        tid = by_school.get(r.get("team"))
        if tid is None or to_float(r.get("talent")) is None:
            unmatched.append(r.get("team"))
            continue
        objs.append(CFBTeamTalent(season=season, team_id=tid, talent=to_float(r["talent"])))
    _assert_one_per_team(objs, "talent")
    _bulk(CFBTeamTalent, objs)
    out["talent"] = {"rows": len(objs), "unmatched": unmatched}

    CFBReturningProduction.objects.filter(season=season).delete()
    objs, unmatched = [], []
    fields = {"totalPPA": "total_ppa", "totalPassingPPA": "total_passing_ppa",
              "totalReceivingPPA": "total_receiving_ppa", "totalRushingPPA": "total_rushing_ppa",
              "percentPPA": "percent_ppa", "percentPassingPPA": "percent_passing_ppa",
              "percentReceivingPPA": "percent_receiving_ppa", "percentRushingPPA": "percent_rushing_ppa",
              "usage": "usage", "passingUsage": "passing_usage", "receivingUsage": "receiving_usage",
              "rushingUsage": "rushing_usage"}
    for r in returning:
        tid = by_school.get(r.get("team"))
        if tid is None:
            unmatched.append(r.get("team"))
            continue
        objs.append(CFBReturningProduction(season=season, team_id=tid, conference=r.get("conference") or "",
                                           **{f: to_float(r.get(k)) for k, f in fields.items()}))
    _assert_one_per_team(objs, "returning production")
    _bulk(CFBReturningProduction, objs)
    out["returning"] = {"rows": len(objs), "unmatched": unmatched}
    return out


def _assert_one_per_team(objs, what):
    dup = duplicates(o.team_id for o in objs)
    if dup:
        raise AssertionError(f"{what}: more than one row for team ids {dup[:5]}")


@transaction.atomic
def write_roster(season: int, rows: list[dict], by_school: dict[str, int]) -> dict:
    CFBRosterEntry.objects.filter(season=season).delete()
    players, entries, unmatched, skipped = {}, [], Counter(), 0
    for r in rows:
        pid = to_int(r.get("id"))
        tid = by_school.get(r.get("team"))
        if tid is None:
            unmatched[r.get("team")] += 1
            continue
        if pid is None or pid <= 0:
            skipped += 1
            continue
        first, last = r.get("firstName") or "", r.get("lastName") or ""
        players[pid] = {"name": f"{first} {last}".strip(), "first_name": first, "last_name": last,
                        "position": r.get("position") or ""}
        entries.append((tid, pid, r))
    dup = duplicates((tid, pid) for tid, pid, _ in entries)
    created = upsert_players(players)
    player_pk = dict(CFBPlayer.objects.filter(espn_id__in=list(players)).values_list("espn_id", "id"))
    seen, objs = set(), []
    for tid, pid, r in entries:
        if (tid, pid) in seen:
            continue
        seen.add((tid, pid))
        objs.append(CFBRosterEntry(
            season=season, team_id=tid, player_id=player_pk[pid], jersey=to_int(r.get("jersey")),
            class_year=to_int(r.get("year")), position=(r.get("position") or "")[:10], height=to_float(r.get("height")),
            weight=to_int(r.get("weight")), home_city=(r.get("homeCity") or "")[:100],
            home_state=(r.get("homeState") or "")[:60], home_country=(r.get("homeCountry") or "")[:60],
            recruit_ids=r.get("recruitIds") or []))
    _bulk(CFBRosterEntry, objs)
    return {"rows": len(objs), "players_created": created, "duplicate_rows_dropped": len(dup),
            "no_id": skipped, "unmatched_teams": sum(unmatched.values()), "unmatched_team_names": len(unmatched)}


@transaction.atomic
def write_transfers(season: int, rows: list[dict], by_school: dict[str, int]) -> dict:
    CFBTransfer.objects.filter(season=season).delete()
    objs = [CFBTransfer(
        season=season, first_name=(r.get("firstName") or "")[:60], last_name=(r.get("lastName") or "")[:60],
        position=(r.get("position") or "")[:20], origin=(r.get("origin") or "")[:100],
        destination=(r.get("destination") or "")[:100], origin_team_id=by_school.get(r.get("origin")),
        destination_team_id=by_school.get(r.get("destination")), transfer_date=parse_dt(r.get("transferDate")),
        rating=to_float(r.get("rating")), stars=to_int(r.get("stars")),
        eligibility=(r.get("eligibility") or "")[:40]) for r in rows]
    _bulk(CFBTransfer, objs)
    return {"rows": len(objs), "origin_matched": sum(1 for o in objs if o.origin_team_id),
            "destination_matched": sum(1 for o in objs if o.destination_team_id)}


@transaction.atomic
def write_lines(games: dict[int, CFBGame], rows: list[dict]) -> dict:
    game_pks = [g.pk for g in games.values()]
    CFBGameLine.objects.filter(game_id__in=game_pks).delete()
    objs, skipped = [], Counter()
    for r in rows:
        game = games.get(to_int(r.get("id")))
        if game is None:
            skipped["not_our_game"] += 1
            continue
        for line in r.get("lines") or []:
            objs.append(CFBGameLine(
                game_id=game.pk, provider=(line.get("provider") or "")[:40], spread=to_float(line.get("spread")),
                spread_open=to_float(line.get("spreadOpen")), over_under=to_float(line.get("overUnder")),
                over_under_open=to_float(line.get("overUnderOpen")),
                home_moneyline=to_int(line.get("homeMoneyline")), away_moneyline=to_int(line.get("awayMoneyline"))))
    dup = duplicates((o.game_id, o.provider) for o in objs)
    if dup:
        raise AssertionError(f"two lines from one provider for a game: {dup[:5]}")
    _bulk(CFBGameLine, objs)
    return {"rows": len(objs), "games_with_lines": len({o.game_id for o in objs}), "skipped": dict(skipped)}


def summarize_checks(checks: list[CFBGamePlayCheck]) -> dict:
    plays = [c.plays for c in checks]
    return {
        "games": len(checks),
        "matches": sum(1 for c in checks if c.matches_final),
        "plays_min": min(plays) if plays else 0,
        "plays_median": statistics.median(plays) if plays else 0,
        "plays_max": max(plays) if plays else 0,
        "frozen_drives": sum(c.frozen_clock_drives for c in checks),
        "plays_without_drive": sum(c.plays_without_drive for c in checks),
    }
