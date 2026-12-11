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

Drives and plays (CFB-2b ruling, Dec 10): ESPN's /summary is fetched for every game of the season too (one
request per game, >= 1.1 s apart, raw-cached under CFB_CACHE_DIR/espn; --espn none skips it). Both sources'
plays are parsed and each one's running score derived per game; a game is stored whole from the source whose
derived final equals the game's final, CFBD first; when neither closes it is stored from CFBD (ESPN when CFBD
has no plays) and flagged (matches_final False). Sources are never spliced within a game.

Disk: the floor (CFB_DISK_FLOOR_GIB, default 10) is checked before every network request and before each
part's writes (cfb/disk.py); under it the run stops.

Asserts: one row per drive and play id; every game's final unchanged by the run; stored derived-score closure
>= 99% of completed games with plays (plan stop condition). Exit 1 on a failed assertion, HTTP 403/429,
the disk floor, or the run budget (--max-calls). Writes only cfb_* tables, never CFBGame.
"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from cfb import ingest_detail as D
from cfb.disk import GIB, DiskFloorReached, check_floor
from cfb.models import (CFBDrive, CFBGame, CFBGameLine, CFBGamePlayCheck, CFBPlay, CFBPlayer, CFBPlayerGameStats,
                        CFBPollRanking, CFBRecruit, CFBReturningProduction, CFBRosterEntry, CFBTeam,
                        CFBTeamGameStats, CFBTeamRecruiting, CFBTeamTalent, CFBTransfer)
from cfb.models import SOURCE_CFBD, SOURCE_ESPN
from cfb.providers.cache import FetchSkipped
from cfb.providers.cfbd import CallBudgetExceeded, CFBDClient
from cfb.providers.espn import ESPNClient
from cfb.providers.http import FetchFailed, SourceBlocked

PARTS = ["plays", "teamstats", "playerstats", "rankings", "recruiting", "talent", "roster", "portal", "returning",
         "lines"]
CLOSURE_FLOOR = 0.99
FETCH_BYTES = 1 * 1024 ** 2          # one raw response, generously
WRITE_BYTES = {"plays": 200 * 1024 ** 2, "playerstats": 60 * 1024 ** 2}   # table + index + WAL, per season
WRITE_BYTES_OTHER = 10 * 1024 ** 2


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
        parser.add_argument("--espn", choices=["all", "none"], default="all",
                            help="Fetch ESPN /summary plays for every game (all) or not (none)")

    def handle(self, *args, **o):
        parts = PARTS if o["parts"] == "all" else [p.strip() for p in o["parts"].split(",") if p.strip()]
        unknown = set(parts) - set(PARTS)
        if unknown:
            raise CommandError(f"unknown parts {sorted(unknown)}")
        guard = lambda: check_floor(FETCH_BYTES, "fetch")  # noqa: E731
        cfbd = CFBDClient(max_calls=o["max_calls"], disk_guard=guard)
        self.espn = ESPNClient(disk_guard=guard)
        ok = False
        try:
            ok = self._run(cfbd, o["season"], parts, o)
        except (SourceBlocked, CallBudgetExceeded, DiskFloorReached) as exc:
            self.stderr.write(self.style.ERROR(f"STOP: {exc}"))
        except AssertionError as exc:
            self.stderr.write(self.style.ERROR(f"ASSERTION FAILED: {exc}"))
        finally:
            self.stdout.write(f"\nCFBD requests this run: {cfbd.requests_made} (cache hits {cfbd.cache_hits}); "
                              f"calls counted this month: {cfbd.counter.this_month()}")
            self.stdout.write(f"ESPN requests this run: {self.espn.requests_made} (cache hits {self.espn.cache_hits})")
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
        raw = self._fetch(cfbd, season, parts, weeks, refresh, games, o["espn"])
        if o["fetch_only"]:
            self.stdout.write(self.style.SUCCESS("Fetch only: nothing written."))
            return True

        before = finals_digest(season)
        by_school = D.team_by_cfbd_school()
        team_pk_by_espn = dict(CFBTeam.objects.values_list("espn_id", "id"))

        # 2. Writes, each after a disk check
        free = check_floor(sum(WRITE_BYTES.get(p, WRITE_BYTES_OTHER) for p in parts), "writes")
        self.stdout.write(f"Disk before writes: {free / GIB:.2f} GiB free")
        if "plays" in parts:
            check_floor(WRITE_BYTES["plays"], "plays write")
            if not self._plays(season, games, sides, raw, o):
                return False
        if "teamstats" in parts:
            check_floor(WRITE_BYTES_OTHER, "teamstats write")
            res = D.write_team_game_stats(games, [r for rows in raw["teamstats"] for r in rows])
            self.stdout.write(f"Team box scores: {res}")
        if "playerstats" in parts:
            check_floor(WRITE_BYTES["playerstats"], "playerstats write")
            res = D.write_player_game_stats(games, [r for rows in raw["playerstats"] for r in rows])
            self.stdout.write(f"Player box scores: {res}")
        if set(parts) - {"plays", "teamstats", "playerstats"}:
            check_floor(WRITE_BYTES_OTHER, "season tables write")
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
    def _fetch(self, cfbd, season, parts, weeks, refresh, games, espn_mode) -> dict:
        raw: dict = {}
        if "plays" in parts:
            raw["drives"] = []
            for st in sorted({st for st, _ in weeks}):
                raw["drives"] += cfbd.drives(season, st, refresh=refresh)
            raw["plays"] = [cfbd.plays(season, w, st, refresh=refresh) for st, w in weeks]
            raw["espn"], raw["espn_failed"] = {}, {}
            if espn_mode == "all":
                for i, gid in enumerate(sorted(games), start=1):
                    try:
                        raw["espn"][gid] = self.espn.summary(gid, refresh=refresh)
                    except (FetchFailed, FetchSkipped) as exc:
                        raw["espn_failed"][gid] = str(exc)
                    if i % 100 == 0:
                        self.stdout.write(f"  ESPN summaries {i}/{len(games)} (requests {self.espn.requests_made}, "
                                          f"failed {len(raw['espn_failed'])})")
                self.stdout.write(f"ESPN summaries: {len(raw['espn'])} of {len(games)} games; failed "
                                  f"{len(raw['espn_failed'])} {sorted(raw['espn_failed'])[:10]}")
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
        sizes = {k: (sum(len(x) for x in v) if isinstance(v, list) and v and isinstance(v[0], list) else len(v))
                 for k, v in raw.items()}
        self.stdout.write(f"Fetched (rows, all divisions): {sizes}")
        return raw

    def _plays(self, season, games, sides, raw, o) -> bool:
        cfbd_drives, cfbd_plays = self._parse_cfbd(games, sides, raw)
        espn_drives, espn_plays = self._parse_espn(games, raw)

        # Derive each source's running score per game, then store each game whole from one source
        derived = {SOURCE_CFBD: {}, SOURCE_ESPN: {}}
        for src, plays in ((SOURCE_CFBD, cfbd_plays), (SOURCE_ESPN, espn_plays)):
            for gid, rows in plays.items():
                if rows:
                    derived[src][gid] = D.derive_game(rows, games[gid].home_team_id)
        drives, plays, sources, per_source = {}, {}, {}, {}
        for gid, game in games.items():
            c, e = derived[SOURCE_CFBD].get(gid), derived[SOURCE_ESPN].get(gid)
            src = D.choose_source(c, e, game)
            per_source[gid] = {SOURCE_CFBD: c, "cfbd_plays": len(cfbd_plays.get(gid, [])) if c else None,
                               SOURCE_ESPN: e, "espn_plays": len(espn_plays.get(gid, [])) if e else None}
            if src is None:
                continue
            sources[gid] = src
            plays[gid] = (cfbd_plays if src == SOURCE_CFBD else espn_plays)[gid]
            drives[gid] = (cfbd_drives if src == SOURCE_CFBD else espn_drives).get(gid, [])
        self.stdout.write(f"Stored source per game: {dict(Counter(sources.values()))}")

        res = D.write_drives_and_plays(games, drives, plays, sources, per_source)
        self.stdout.write(f"Written: {res['drives']} drives, {res['plays']} plays, {len(res['checks'])} game checks, "
                          f"{res['frozen_drives']} frozen-clock drives")

        # One row per id: DB count equals parsed count, and no duplicate ids anywhere
        assert CFBDrive.objects.filter(game__season=season).count() == res["drives"], "drive rows != parsed drives"
        assert CFBPlay.objects.filter(game__season=season).count() == res["plays"], "play rows != parsed plays"
        for model in (CFBDrive, CFBPlay):
            dup = model.objects.values("espn_id").annotate(n=Count("id")).filter(n__gt=1)
            assert not dup.exists(), f"{model.__name__}: duplicate espn ids {list(dup[:5])}"

        # Closure on completed games: each source alone, and as stored
        completed = {gid for gid, g in games.items() if g.completed and g.home_points is not None}
        n = len(completed)

        def alone(src):
            have = [gid for gid in completed if gid in derived[src]]
            ok = sum(1 for gid in have if D.closes(derived[src][gid], games[gid]))
            return ok, len(have)

        for src, label in ((SOURCE_CFBD, "CFBD alone"), (SOURCE_ESPN, "ESPN alone")):
            ok, have = alone(src)
            self.stdout.write(f"Closure {label}: {ok}/{have} completed games with its plays = "
                              f"{ok / have if have else 0:.2%}; {ok}/{n} of all completed = {ok / n if n else 0:.2%}")
        checks = [c for c in res["checks"] if _gid(c, games) in completed]
        s = D.summarize_checks(checks)
        no_plays = sorted(completed - set(plays))
        rate = s["matches"] / s["games"] if s["games"] else 0.0
        by_src = Counter((c.source, c.matches_final) for c in checks)
        self.stdout.write(f"Closure stored: {s['matches']}/{s['games']} completed games with plays = {rate:.2%} "
                          f"(floor {CLOSURE_FLOOR:.0%}); by source {dict(sorted(by_src.items()))}; "
                          f"{len(no_plays)} completed games with no plays from either source {no_plays[:10]}")
        self.stdout.write(f"Plays per game: min {s['plays_min']}, median {s['plays_median']}, max {s['plays_max']};"
                          f" plays without a drive {s['plays_without_drive']}")
        n_drives = res["drives"] or 1
        self.stdout.write(f"Frozen-clock drives: {res['frozen_drives']} of {res['drives']} "
                          f"({res['frozen_drives'] / n_drives:.1%})")
        mismatches = []
        for c in checks:
            if c.matches_final:
                continue
            gid = _gid(c, games)
            g = games[gid]
            mismatches.append({"espn_id": gid, "game": str(g), "final": [g.home_points, g.away_points],
                               "stored_source": c.source, "plays": c.plays,
                               "cfbd": [c.cfbd_derived_home, c.cfbd_derived_away], "cfbd_plays": c.cfbd_plays,
                               "espn": [c.espn_derived_home, c.espn_derived_away], "espn_plays": c.espn_plays,
                               "espn_fetch_failed": raw.get("espn_failed", {}).get(gid)})
        if o["mismatch_out"]:
            Path(o["mismatch_out"]).write_text(json.dumps(mismatches, indent=1))
            self.stdout.write(f"Flagged games (neither source closes) written to {o['mismatch_out']}")
        for m in mismatches[:20]:
            self.stdout.write(f"  flagged {m['espn_id']} {m['game']}: final {m['final']} CFBD {m['cfbd']} "
                              f"ESPN {m['espn']} (stored {m['stored_source']}, {m['plays']} plays)")
        if rate < CLOSURE_FLOOR:
            self.stderr.write(self.style.ERROR(f"STOP: closure {rate:.2%} under {CLOSURE_FLOOR:.0%}"))
            return False
        return True

    def _parse_cfbd(self, games, sides, raw):
        drives, skipped = defaultdict(list), Counter()
        drive_rows = [r for r in raw["drives"] if int(r["gameId"]) in games]
        skipped["drives_other_games"] = len(raw["drives"]) - len(drive_rows)
        drive_rows = dedupe(drive_rows, "CFBD drive", self)
        for r in drive_rows:
            gid = int(r["gameId"])
            d = D.parse_drive(r, sides[gid])
            if d is None:
                skipped["drive_team_unmatched"] += 1
                continue
            drives[gid].append(d)
        play_rows = [r for week in raw["plays"] for r in week if int(r["gameId"]) in games]
        skipped["plays_other_games"] = sum(len(w) for w in raw["plays"]) - len(play_rows)
        play_rows = dedupe(play_rows, "CFBD play", self)
        plays = defaultdict(list)
        for r in play_rows:
            gid = int(r["gameId"])
            p = D.parse_play(r, sides[gid])
            if p is None:
                skipped["play_team_unmatched"] += 1
                continue
            plays[gid].append(p)
        self.stdout.write(f"CFBD parsed: {sum(map(len, drives.values()))} drives, {sum(map(len, plays.values()))} "
                          f"plays in {len(plays)} games; skipped {dict(skipped)}")
        return drives, plays

    def _parse_espn(self, games, raw):
        drives, plays, skipped = {}, {}, Counter()
        dropped = Counter()
        for gid, data in raw.get("espn", {}).items():
            g = games[gid]
            team_pk = {g.home_team.espn_id: g.home_team_id, g.away_team.espn_id: g.away_team_id}
            d, p, sk = D.parse_espn_summary(data, team_pk)
            skipped.update(sk)
            d, nd, diff_d = D.dedupe_by_id(d)
            p, np_, diff_p = D.dedupe_by_id(p)
            assert not diff_d and not diff_p, \
                f"ESPN {gid}: ids with differing duplicate rows: drives {diff_d[:5]} plays {diff_p[:5]}"
            dropped["drives"] += nd
            dropped["plays"] += np_
            if p:
                drives[gid], plays[gid] = d, p
        self.stdout.write(f"ESPN parsed: {sum(map(len, drives.values()))} drives, {sum(map(len, plays.values()))} "
                          f"plays in {len(plays)} games; skipped {dict(skipped)}; identical duplicates dropped "
                          f"{dict(dropped)}")
        return drives, plays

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
