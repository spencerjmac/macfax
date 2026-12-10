"""
cfb_ingest_detail: Phase 1 detail for one season already in the games layer (CFB-2b).

    python manage.py cfb_ingest_detail --season 2025 --fetch-only      # spend calls, write nothing
    python manage.py cfb_ingest_detail --season 2025                   # fetch (cache) + write + assert
    python manage.py cfb_ingest_detail --season 2025 --parts plays,lines

Parts: drives+plays ("plays"), team box scores ("teamstats"), player box scores ("playerstats"), AP +
committee rankings ("rankings"), recruits and team classes ("recruiting"), talent, roster, transfers
("portal"), returning production ("returning"), lines (benchmark only).

CFBD calls for a season: /drives x2 (regular, postseason), /plays, /games/teams and /games/players once per
week, plus one each for rankings, recruiting players, recruiting teams, talent, roster, portal, returning,
lines. Raw responses are cached gzipped under CFB_CACHE_DIR; a rerun spends no calls unless --refresh.

Asserts: one row per drive and play id; every game's final unchanged by the run; derived-score closure
>= 99% of completed games with plays (plan stop condition). Exit 1 on a failed assertion, HTTP 403/429,
or the run budget (--max-calls). Writes only cfb_* tables, never CFBGame.
"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from cfb import ingest_detail as D
from cfb.models import (CFBDrive, CFBGame, CFBGameLine, CFBGamePlayCheck, CFBPlay, CFBPlayer, CFBPlayerGameStats,
                        CFBPollRanking, CFBRecruit, CFBReturningProduction, CFBRosterEntry, CFBTeam,
                        CFBTeamGameStats, CFBTeamRecruiting, CFBTeamTalent, CFBTransfer)
from cfb.providers.cfbd import CallBudgetExceeded, CFBDClient
from cfb.providers.http import SourceBlocked

PARTS = ["plays", "teamstats", "playerstats", "rankings", "recruiting", "talent", "roster", "portal", "returning",
         "lines"]
CLOSURE_FLOOR = 0.99


class Command(BaseCommand):
    help = "Ingest drives, plays, box scores, rankings, recruiting, talent, rosters, transfers, returning " \
           "production and lines for one CFB season (CFBD)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True, help="Start year")
        parser.add_argument("--parts", default="all", help=f"Comma list of {PARTS} or 'all'")
        parser.add_argument("--fetch-only", action="store_true", help="Fetch into the raw cache; no DB writes")
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--max-calls", type=int, default=120, help="CFBD calls this run may spend")
        parser.add_argument("--mismatch-out", default="", help="Write closure mismatches (JSON) to this path")

    def handle(self, *args, **o):
        parts = PARTS if o["parts"] == "all" else [p.strip() for p in o["parts"].split(",") if p.strip()]
        unknown = set(parts) - set(PARTS)
        if unknown:
            raise CommandError(f"unknown parts {sorted(unknown)}")
        cfbd = CFBDClient(max_calls=o["max_calls"])
        ok = False
        try:
            ok = self._run(cfbd, o["season"], parts, o)
        except (SourceBlocked, CallBudgetExceeded) as exc:
            self.stderr.write(self.style.ERROR(f"STOP: {exc}"))
        except AssertionError as exc:
            self.stderr.write(self.style.ERROR(f"ASSERTION FAILED: {exc}"))
        finally:
            self.stdout.write(f"\nCFBD requests this run: {cfbd.requests_made} (cache hits {cfbd.cache_hits}); "
                              f"calls counted this month: {cfbd.counter.this_month()}")
        if not ok:
            sys.exit(1)

    # ─────────────────────────────────────────────────────────────────────────
    def _run(self, cfbd, season, parts, o) -> bool:
        refresh = o["refresh"]
        info = cfbd.info()
        self.stdout.write(f"CFBD {info['tierName']}: {info['remainingCalls']}/{info['monthlyLimit']} calls left")

        games = {g.espn_id: g for g in CFBGame.objects.filter(season=season).select_related("home_team", "away_team")}
        if not games:
            raise CommandError(f"no {season} games in the games layer: run cfb_ingest_games first")
        source_games = {int(r["id"]): r for r in cfbd.games(season)}   # cached by the games ingest
        sides = {gid: D.GameSides(gid, g.home_team_id, g.away_team_id,
                                  source_games.get(gid, {}).get("homeTeam") or g.home_team.school,
                                  source_games.get(gid, {}).get("awayTeam") or g.away_team.school)
                 for gid, g in games.items()}
        weeks = sorted({(g.season_type, g.week) for g in games.values()})
        self.stdout.write(f"{season}: {len(games)} games; weeks {Counter(st for st, _ in weeks)}")

        # 1. Fetch everything first
        raw = self._fetch(cfbd, season, parts, weeks, refresh)
        if o["fetch_only"]:
            self.stdout.write(self.style.SUCCESS("Fetch only: nothing written."))
            return True

        before = finals_digest(season)
        by_school = D.team_by_cfbd_school()
        team_pk_by_espn = dict(CFBTeam.objects.values_list("espn_id", "id"))

        # 2. Writes
        if "plays" in parts:
            if not self._plays(season, games, sides, raw, o):
                return False
        if "teamstats" in parts:
            res = D.write_team_game_stats(games, [r for rows in raw["teamstats"] for r in rows])
            self.stdout.write(f"Team box scores: {res}")
        if "playerstats" in parts:
            res = D.write_player_game_stats(games, [r for rows in raw["playerstats"] for r in rows])
            self.stdout.write(f"Player box scores: {res}")
        if "rankings" in parts:
            self.stdout.write(f"Rankings: {D.write_rankings(season, raw['rankings'], team_pk_by_espn)}")
        if "recruiting" in parts:
            self.stdout.write(f"Recruits: {D.write_recruits(season, raw['recruiting_players'], by_school)}")
        if {"recruiting", "talent", "returning"} & set(parts):
            res = D.write_team_season_values(season, raw.get("recruiting_teams", []), raw.get("talent", []),
                                             raw.get("returning", []), by_school)
            for k, v in res.items():
                if k == "team_recruiting" and "recruiting" not in parts or k in ("talent", "returning") \
                        and k not in parts:
                    continue
                self.stdout.write(f"{k}: {v['rows']} rows; unmatched {len(v['unmatched'])} {v['unmatched'][:6]}")
        if "roster" in parts:
            self.stdout.write(f"Roster: {D.write_roster(season, raw['roster'], by_school)}")
        if "portal" in parts:
            self.stdout.write(f"Transfers: {D.write_transfers(season, raw['portal'], by_school)}")
        if "lines" in parts:
            self.stdout.write(f"Lines (benchmark only): {D.write_lines(games, raw['lines'])}")

        # 3. Assertions and row counts
        after = finals_digest(season)
        assert before == after, f"{season}: game finals changed during the run ({before} -> {after})"
        self.stdout.write(f"Finals unchanged: digest {after[:12]}")
        self._row_counts(season)
        return True

    # ─────────────────────────────────────────────────────────────────────────
    def _fetch(self, cfbd, season, parts, weeks, refresh) -> dict:
        raw: dict = {}
        if "plays" in parts:
            raw["drives"] = []
            for st in sorted({st for st, _ in weeks}):
                raw["drives"] += cfbd.drives(season, st, refresh=refresh)
            raw["plays"] = [cfbd.plays(season, w, st, refresh=refresh) for st, w in weeks]
        if "teamstats" in parts:
            raw["teamstats"] = [cfbd.game_team_stats(season, w, st, refresh=refresh) for st, w in weeks]
        if "playerstats" in parts:
            raw["playerstats"] = [cfbd.game_player_stats(season, w, st, refresh=refresh) for st, w in weeks]
        if "rankings" in parts:
            raw["rankings"] = cfbd.rankings(season, refresh=refresh)
        if "recruiting" in parts:
            raw["recruiting_players"] = cfbd.recruiting_players(season, refresh=refresh)
            raw["recruiting_teams"] = cfbd.recruiting_teams(season, refresh=refresh)
        if "talent" in parts:
            raw["talent"] = cfbd.talent(season, refresh=refresh)
        if "roster" in parts:
            raw["roster"] = cfbd.roster(season, refresh=refresh)
        if "portal" in parts:
            raw["portal"] = cfbd.portal(season, refresh=refresh)
        if "returning" in parts:
            raw["returning"] = cfbd.returning(season, refresh=refresh)
        if "lines" in parts:
            raw["lines"] = cfbd.lines(season, refresh=refresh)
        sizes = {k: (sum(len(x) for x in v) if v and isinstance(v[0], list) else len(v)) for k, v in raw.items()}
        self.stdout.write(f"Fetched (rows, all divisions): {sizes}")
        return raw

    def _plays(self, season, games, sides, raw, o) -> bool:
        # Drives: keep our games; one row per id
        drives, skipped = defaultdict(list), Counter()
        drive_rows = [r for r in raw["drives"] if int(r["gameId"]) in games]
        skipped["drives_other_games"] = len(raw["drives"]) - len(drive_rows)
        drive_rows = dedupe(drive_rows, "drive", self)
        for r in drive_rows:
            gid = int(r["gameId"])
            d = D.parse_drive(r, sides[gid])
            if d is None:
                skipped["drive_team_unmatched"] += 1
                continue
            drives[gid].append(d)
        # Plays
        play_rows = [r for week in raw["plays"] for r in week if int(r["gameId"]) in games]
        skipped["plays_other_games"] = sum(len(w) for w in raw["plays"]) - len(play_rows)
        play_rows = dedupe(play_rows, "play", self)
        plays = defaultdict(list)
        for r in play_rows:
            gid = int(r["gameId"])
            p = D.parse_play(r, sides[gid])
            if p is None:
                skipped["play_team_unmatched"] += 1
                continue
            plays[gid].append(p)
        for gid, rows in plays.items():
            D.derive_game(rows, games[gid].home_team_id)
        self.stdout.write(f"Drives/plays parsed: {sum(map(len, drives.values()))} drives, "
                          f"{sum(map(len, plays.values()))} plays; skipped {dict(skipped)}")

        res = D.write_drives_and_plays(games, drives, plays)
        self.stdout.write(f"Written: {res['drives']} drives, {res['plays']} plays, {len(res['checks'])} game checks, "
                          f"{res['frozen_drives']} frozen-clock drives")

        # One row per id: DB count equals parsed count, and no duplicate ids anywhere
        assert CFBDrive.objects.filter(game__season=season).count() == res["drives"], "drive rows != parsed drives"
        assert CFBPlay.objects.filter(game__season=season).count() == res["plays"], "play rows != parsed plays"
        for model in (CFBDrive, CFBPlay):
            dup = model.objects.values("espn_id").annotate(n=Count("id")).filter(n__gt=1)
            assert not dup.exists(), f"{model.__name__}: duplicate espn ids {list(dup[:5])}"

        # Closure on completed games with plays
        completed = {gid for gid, g in games.items() if g.completed and g.home_points is not None}
        checks = [c for c in res["checks"] if _gid(c, games) in completed]
        s = D.summarize_checks(checks)
        no_plays = sorted(completed - set(plays))
        rate = s["matches"] / s["games"] if s["games"] else 0.0
        self.stdout.write(f"Closure: {s['matches']}/{s['games']} completed games with plays = {rate:.2%} "
                          f"(floor {CLOSURE_FLOOR:.0%}); {len(no_plays)} completed games without plays "
                          f"{no_plays[:10]}")
        self.stdout.write(f"Plays per game: min {s['plays_min']}, median {s['plays_median']}, max {s['plays_max']};"
                          f" plays without a drive {s['plays_without_drive']}")
        n_drives = res["drives"] or 1
        self.stdout.write(f"Frozen-clock drives: {res['frozen_drives']} of {res['drives']} "
                          f"({res['frozen_drives'] / n_drives:.1%})")
        mismatches = [{"espn_id": _gid(c, games), "game": str(games[_gid(c, games)]),
                       "final": [games[_gid(c, games)].home_points, games[_gid(c, games)].away_points],
                       "derived": [c.derived_home, c.derived_away], "plays": c.plays}
                      for c in checks if not c.matches_final]
        if o["mismatch_out"]:
            Path(o["mismatch_out"]).write_text(json.dumps(mismatches, indent=1))
            self.stdout.write(f"Mismatches written to {o['mismatch_out']}")
        for m in mismatches[:15]:
            self.stdout.write(f"  mismatch {m['espn_id']} {m['game']}: final {m['final']} derived {m['derived']} "
                              f"({m['plays']} plays)")
        if rate < CLOSURE_FLOOR:
            self.stderr.write(self.style.ERROR(f"STOP: closure {rate:.2%} under {CLOSURE_FLOOR:.0%}"))
            return False
        return True

    def _row_counts(self, season):
        counts = {
            "cfb_drive": CFBDrive.objects.filter(game__season=season).count(),
            "cfb_play": CFBPlay.objects.filter(game__season=season).count(),
            "cfb_gameplaycheck": CFBGamePlayCheck.objects.filter(game__season=season).count(),
            "cfb_teamgamestats": CFBTeamGameStats.objects.filter(game__season=season).count(),
            "cfb_playergamestats": CFBPlayerGameStats.objects.filter(game__season=season).count(),
            "cfb_pollranking": CFBPollRanking.objects.filter(season=season).count(),
            "cfb_recruit": CFBRecruit.objects.filter(year=season).count(),
            "cfb_teamrecruiting": CFBTeamRecruiting.objects.filter(season=season).count(),
            "cfb_teamtalent": CFBTeamTalent.objects.filter(season=season).count(),
            "cfb_rosterentry": CFBRosterEntry.objects.filter(season=season).count(),
            "cfb_transfer": CFBTransfer.objects.filter(season=season).count(),
            "cfb_returningproduction": CFBReturningProduction.objects.filter(season=season).count(),
            "cfb_gameline": CFBGameLine.objects.filter(game__season=season).count(),
            "cfb_player (all seasons)": CFBPlayer.objects.count(),
        }
        self.stdout.write(f"\nRows for {season}:")
        for k, v in counts.items():
            self.stdout.write(f"  {k:28s} {v:>9,}")


def _gid(check, games) -> int:
    pk_to_gid = getattr(_gid, "_map", None)
    if pk_to_gid is None or pk_to_gid[0] is not games:
        _gid._map = (games, {g.pk: gid for gid, g in games.items()})
    return _gid._map[1][check.game_id]


def dedupe(rows: list[dict], what: str, cmd) -> list[dict]:
    """One row per id: identical duplicates are dropped and reported; differing duplicates stop the run."""
    by_id = defaultdict(list)
    for r in rows:
        by_id[str(r["id"])].append(r)
    dups = {k: v for k, v in by_id.items() if len(v) > 1}
    differing = [k for k, v in dups.items() if any(x != v[0] for x in v[1:])]
    assert not differing, f"{what} ids with differing duplicate rows in the source: {differing[:5]}"
    if dups:
        cmd.stdout.write(cmd.style.WARNING(f"{len(dups)} {what} ids listed twice (identical rows); one kept"))
    return [v[0] for v in by_id.values()]


def finals_digest(season: int) -> str:
    rows = CFBGame.objects.filter(season=season).order_by("espn_id").values_list(
        "espn_id", "completed", "home_points", "away_points", "home_team__espn_id", "away_team__espn_id")
    return hashlib.sha256(json.dumps(list(rows)).encode()).hexdigest()
