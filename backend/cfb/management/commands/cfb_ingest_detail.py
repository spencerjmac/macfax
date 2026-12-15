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
lines. Raw responses are cached gzipped under CFB_CACHE_DIR; a rerun spends no calls unless --refresh, or unless a
game has finished since its response was cached (below).

Stale responses (V0-8a): a cached per-game response (drives, plays, team and player box scores, ESPN summary) is
refetched when a completed game it covers was not yet final when it was cached: cached less than FINAL_AFTER
after that game's kickoff, or an ESPN summary that says the game wasn't completed. Only the season types, weeks
and games concerned are refetched; the season-level parts (rankings, recruiting, talent, roster, portal,
returning, lines) still need --refresh. --cache-only refetches nothing and says what it used.

Drives and plays (CFB-2b ruling, Dec 10): ESPN's /summary is fetched for every game of the season too (one
request per game, >= 1.1 s apart, raw-cached under CFB_CACHE_DIR/espn; --espn none skips it). Both sources'
plays are parsed and each one's running score derived per game; a game is stored whole from the source whose
derived final equals the game's final, CFBD first; when neither closes it is stored from CFBD (ESPN when CFBD
has no plays) and flagged (matches_final False). Sources are never spliced within a game.

Disk: the floor (CFB_DISK_FLOOR_GIB, default 10) is checked before every network request and before each
part's writes (cfb/disk.py); under it the run stops.

Scoring (Dec 11 ruling): each source by its own fields. ESPN plays from scoringType + pointAfterAttempt +
end.team (the text's try where ESPN says "Not Available"); CFBD plays from type + text only.

Pass bar, checked before anything is written (ingest_detail.pass_bar): zero parser-caused failures; every game
neither source closes is source-side (proven with ESPN's scoring list, or no plays: ingest_detail.classify_flagged)
and flagged (matches_final False, flag_cause). 2025 on (Dec 11): at most 1.5% of the season's completed games
flagged. 2014-2024 (Dec 12): no cap, but more than 10% flagged stops the season. Flagged games stay out of all
play-based work (EP training, L2, drive metrics: models.play_based_games) and stay in score-based work, except the
try-only cause, which is out of WP training only (models.wp_training_games, Dec 14).
Flagged games per team are reported; teams with more than 2 are listed. A failing run, or --dry-run, writes
nothing.

Writes run in one transaction; inside it: stored plays and drives equal the chosen ones (no leftovers from an
earlier run), one row per drive and play id, every game's final unchanged. Exit 1 on a failed pass bar or
assertion, HTTP 403/429, the disk floor, or the run budget (--max-calls). Writes only cfb_* tables, never
CFBGame.
"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count

from cfb import ingest_detail as D
from cfb.disk import GIB, DiskFloorReached, check_floor
from cfb.models import (CFBDrive, CFBGame, CFBGameLine, CFBGamePlayCheck, CFBPlay, CFBPlayer, CFBPlayerGameStats,
                        CFBPollRanking, CFBRecruit, CFBReturningProduction, CFBRosterEntry, CFBTeam,
                        CFBTeamGameStats, CFBTeamRecruiting, CFBTeamTalent, CFBTransfer)
from cfb.models import SOURCE_CFBD, SOURCE_ESPN
from cfb.providers.cache import FetchSkipped
from cfb.providers.cfbd import CallBudgetExceeded, CFBDClient
from cfb.providers.espn import ESPNClient, summary_not_final
from cfb.providers.http import FetchFailed, SourceBlocked

PARTS = ["plays", "teamstats", "playerstats", "rankings", "recruiting", "talent", "roster", "portal", "returning",
         "lines"]
FETCH_BYTES = 1 * 1024 ** 2          # one raw response, generously
WRITE_BYTES = {"plays": 200 * 1024 ** 2, "playerstats": 60 * 1024 ** 2}   # table + index + WAL, per season
WRITE_BYTES_OTHER = 10 * 1024 ** 2
SKIP_EXIT = 3   # season skipped under the Dec 12 no-plays pre-ruling: nothing written, the driver goes on
SEASON_RAW_BYTES = 80 * 1024 ** 2   # CFBD + ESPN raw responses for a season (2025: 68 MB)
FINAL_AFTER = timedelta(hours=12)    # from kickoff: a response cached earlier may predate the final


def predates_final(fetched_at, games) -> bool:
    """True when a response cached at fetched_at may lack the finished version of a completed game in games."""
    return fetched_at is not None and any(g.completed and fetched_at < g.start_date + FINAL_AFTER for g in games)


class Command(BaseCommand):
    help = "Ingest drives, plays, box scores, rankings, recruiting, talent, rosters, transfers, returning " \
           "production and lines for one CFB season (CFBD)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True, help="Start year")
        parser.add_argument("--cache-only", action="store_true",
                            help="No CFBD requests at all (not even /info): rerun from the raw cache")
        parser.add_argument("--parts", default="all", help=f"Comma list of {PARTS} or 'all'")
        parser.add_argument("--fetch-only", action="store_true", help="Fetch into the raw cache; no DB writes")
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--max-calls", type=int, default=120, help="CFBD calls this run may spend")
        parser.add_argument("--mismatch-out", default="", help="Write closure mismatches (JSON) to this path")
        parser.add_argument("--dry-run", action="store_true",
                            help="Parse, derive, classify and apply the pass bar from the cache; write nothing")
        parser.add_argument("--espn", choices=["all", "none"], default="all",
                            help="Fetch ESPN /summary plays for every game (all) or not (none)")

    def handle(self, *args, **o):
        parts = PARTS if o["parts"] == "all" else [p.strip() for p in o["parts"].split(",") if p.strip()]
        unknown = set(parts) - set(PARTS)
        if unknown:
            raise CommandError(f"unknown parts {sorted(unknown)}")
        guard = lambda: check_floor(FETCH_BYTES, "fetch")  # noqa: E731
        cfbd = CFBDClient(max_calls=0 if o["cache_only"] else o["max_calls"], disk_guard=guard)
        self.espn = ESPNClient(disk_guard=guard)
        ok = False
        self.skipped_season = False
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
        if self.skipped_season:
            sys.exit(SKIP_EXIT)
        if not ok:
            sys.exit(1)

    # ─────────────────────────────────────────────────────────────────────────
    def _run(self, cfbd, season, parts, o) -> bool:
        refresh = o["refresh"]
        # The season's projected end state (raw responses + every part's writes) must stay above the floor
        need = SEASON_RAW_BYTES + sum(WRITE_BYTES.get(p, WRITE_BYTES_OTHER) for p in parts)
        free = check_floor(need, f"{season} projected end state")
        self.stdout.write(f"Disk: {free / GIB:.2f} GiB free; projected end of {season} {(free - need) / GIB:.2f} GiB")
        if not o["cache_only"]:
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
        raw = self._fetch(cfbd, season, parts, weeks, refresh, games, o["espn"], o["cache_only"])
        if o["fetch_only"]:
            self.stdout.write(self.style.SUCCESS("Fetch only: nothing written."))
            return True

        # 2. Plan the plays and gate on the pass bar before anything is written
        plan = None
        if "plays" in parts:
            plan = self._plan_plays(games, sides, raw, o)
            if not plan["passed"] and plan["skip"]["skip"]:
                self.skipped_season = True
                self.stderr.write(self.style.WARNING(
                    f"SKIP {season}: over the 10% stop only by no-plays games where CFBD has only its other feed "
                    f"({json.dumps(plan['skip'])}); nothing written, exit {SKIP_EXIT}"))
                return False
            if not plan["passed"]:
                self.stderr.write(self.style.ERROR("STOP: pass bar not met; nothing written"))
                return False
        if o["dry_run"]:
            self.stdout.write(self.style.SUCCESS("Dry run: pass bar met; nothing written."))
            return True

        before = finals_digest(season)
        by_school = D.team_by_cfbd_school()
        team_pk_by_espn = dict(CFBTeam.objects.values_list("espn_id", "id"))

        # 3. Writes, all in one transaction (an assertion failure rolls every part back), each after a disk check
        free = check_floor(sum(WRITE_BYTES.get(p, WRITE_BYTES_OTHER) for p in parts), "writes")
        self.stdout.write(f"Disk before writes: {free / GIB:.2f} GiB free")
        with transaction.atomic():
            if plan is not None:
                check_floor(WRITE_BYTES["plays"], "plays write")
                self._write_plays(season, games, plan)
            if "teamstats" in parts:
                check_floor(WRITE_BYTES_OTHER, "teamstats write")
                res = D.write_team_game_stats(games, [r for rows in raw["teamstats"] for r in rows])
                self.stdout.write(f"Team box scores: {res}")
            if "playerstats" in parts:
                check_floor(WRITE_BYTES["playerstats"], "playerstats write")
                res = D.write_player_game_stats(games, [r for rows in raw["playerstats"] for r in rows],
                                                D.roster_team_ids(raw.get("roster", []), by_school))
                cases = res.pop("roster_rule_cases")
                self.stdout.write(f"Player box scores: {res}")
                for c in cases:
                    self.stdout.write(f"  roster rule: {json.dumps(c)}")
            if "rankings" in parts:
                check_floor(WRITE_BYTES_OTHER, "rankings write")
                self.stdout.write(f"Rankings: {D.write_rankings(season, raw['rankings'], team_pk_by_espn)}")
            if "recruiting" in parts:
                check_floor(WRITE_BYTES_OTHER, "recruits write")
                self.stdout.write(f"Recruits: {D.write_recruits(season, raw['recruiting_players'], by_school)}")
            if {"recruiting", "talent", "returning"} & set(parts):
                check_floor(WRITE_BYTES_OTHER, "team season values write")
                res = D.write_team_season_values(season, raw.get("recruiting_teams", []), raw.get("talent", []),
                                                 raw.get("returning", []), by_school)
                for k, v in res.items():
                    if k == "team_recruiting" and "recruiting" not in parts or k in ("talent", "returning") \
                            and k not in parts:
                        continue
                    self.stdout.write(f"{k}: {v['rows']} rows; unmatched {len(v['unmatched'])} "
                                      f"{v['unmatched'][:6]}")
            if "roster" in parts:
                check_floor(WRITE_BYTES_OTHER, "roster write")
                self.stdout.write(f"Roster: {D.write_roster(season, raw['roster'], by_school)}")
            if "portal" in parts:
                check_floor(WRITE_BYTES_OTHER, "transfers write")
                self.stdout.write(f"Transfers: {D.write_transfers(season, raw['portal'], by_school)}")
            if "lines" in parts:
                check_floor(WRITE_BYTES_OTHER, "lines write")
                self.stdout.write(f"Lines (benchmark only): {D.write_lines(games, raw['lines'])}")

            # 4. Assertions (inside the transaction) and row counts
            after = finals_digest(season)
            assert before == after, f"{season}: game finals changed during the run ({before} -> {after})"
        self.stdout.write(f"Finals unchanged: digest {after[:12]}")
        self._row_counts(season)
        return True


    def _fetch(self, cfbd, season, parts, weeks, refresh, games, espn_mode, cache_only) -> dict:
        raw: dict = {}
        by_week, by_type = defaultdict(list), defaultdict(list)
        for g in games.values():
            by_week[(g.season_type, g.week)].append(g)
            by_type[g.season_type].append(g)
        stale: list[str] = []

        def redo(label, fetched_at, covered) -> bool:
            """--refresh, or (unless --cache-only) a cached response that predates a covered game's final."""
            if not refresh and predates_final(fetched_at, covered):
                stale.append(label)
                return not cache_only
            return refresh

        def weekly(method, path, st, w):
            return method(season, w, st, refresh=redo(f"{path} {st} week {w}",
                                                      cfbd.week_fetched_at(path, season, w, st), by_week[(st, w)]))

        if "plays" in parts:
            raw["drives"] = []
            for st in sorted(by_type):
                raw["drives"] += cfbd.drives(season, st, refresh=redo(
                    f"/drives {st}", cfbd.drives_fetched_at(season, st), by_type[st]))
            raw["plays"] = [weekly(cfbd.plays, "/plays", st, w) for st, w in weeks]
            raw["espn"], raw["espn_failed"] = {}, {}
            if espn_mode == "all":
                for i, gid in enumerate(sorted(games), start=1):
                    try:
                        raw["espn"][gid] = self._summary(games[gid], redo, refresh, cache_only, stale)
                    except (FetchFailed, FetchSkipped) as exc:
                        raw["espn_failed"][gid] = str(exc)
                    if i % 100 == 0:
                        self.stdout.write(f"  ESPN summaries {i}/{len(games)} (requests {self.espn.requests_made}, "
                                          f"failed {len(raw['espn_failed'])})")
                self.stdout.write(f"ESPN summaries: {len(raw['espn'])} of {len(games)} games; failed "
                                  f"{len(raw['espn_failed'])} {sorted(raw['espn_failed'])[:10]}")
        if "teamstats" in parts:
            raw["teamstats"] = [weekly(cfbd.game_team_stats, "/games/teams", st, w) for st, w in weeks]
        if "playerstats" in parts:
            raw["playerstats"] = [weekly(cfbd.game_player_stats, "/games/players", st, w) for st, w in weeks]
        if stale:
            verb = "used as they are (--cache-only)" if cache_only else "refetched"
            self.stdout.write(f"Cached before a game was final, {verb}: {len(stale)} responses {stale[:12]}")
        if "rankings" in parts:
            raw["rankings"] = cfbd.rankings(season, refresh=refresh)
        if "recruiting" in parts:
            raw["recruiting_players"] = cfbd.recruiting_players(season, refresh=refresh)
            raw["recruiting_teams"] = cfbd.recruiting_teams(season, refresh=refresh)
        if "talent" in parts:
            raw["talent"] = cfbd.talent(season, refresh=refresh)
        if {"roster", "playerstats"} & set(parts):   # the player box roster rule reads the season roster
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

    def _summary(self, game, redo, refresh, cache_only, stale) -> dict:
        """One game's ESPN summary, refetched when the cached one predates the final (by time or by its own
        completed flag)."""
        label = f"/summary {game.espn_id}"
        again = redo(label, self.espn.summary_fetched_at(game.espn_id), [game])
        data = self.espn.summary(game.espn_id, refresh=again)
        if not again and not refresh and label not in stale and game.completed and summary_not_final(data):
            stale.append(label)
            if not cache_only:
                data = self.espn.summary(game.espn_id, refresh=True)
        return data

    def _plan_plays(self, games, sides, raw, o) -> dict:
        """Parse and derive both sources, choose each game's source, classify every game neither source
        closes, and apply the pass bar. Writes nothing."""
        cfbd_drives, cfbd_plays = self._parse_cfbd(games, sides, raw)
        espn_drives, espn_plays = self._parse_espn(games, raw)

        derived = {SOURCE_CFBD: {}, SOURCE_ESPN: {}}
        for src, plays in ((SOURCE_CFBD, cfbd_plays), (SOURCE_ESPN, espn_plays)):
            for gid, rows in plays.items():
                if rows:
                    names = defaultdict(list)
                    for name, tid in sides[gid].names.items():
                        names[tid].append(name)
                    derived[src][gid] = D.derive_game(rows, games[gid].home_team_id, src, dict(names))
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

        # Closure on completed games: each source alone, and as stored
        completed = sorted(gid for gid, g in games.items() if g.completed and g.home_points is not None)
        n = len(completed)
        for src, label in ((SOURCE_CFBD, "CFBD alone"), (SOURCE_ESPN, "ESPN alone")):
            have = [gid for gid in completed if gid in derived[src]]
            ok = sum(1 for gid in have if D.closes(derived[src][gid], games[gid]))
            self.stdout.write(f"Closure {label}: {ok}/{len(have)} completed games with its plays = "
                              f"{ok / len(have) if have else 0:.2%}; {ok}/{n} of all completed = "
                              f"{ok / n if n else 0:.2%}")
        stored_ok = [gid for gid in completed if gid in sources
                     and D.closes(derived[sources[gid]][gid], games[gid])]
        flagged = [gid for gid in completed if gid not in stored_ok]
        self.stdout.write(f"Closure stored: {len(stored_ok)}/{n} completed games = "
                          f"{len(stored_ok) / n if n else 0:.2%}; by source "
                          f"{dict(Counter(sources[g] for g in stored_ok))}; flagged {len(flagged)}")

        # Every flagged game's cause, proven against ESPN's scoring list where it can be
        flags = []
        for gid in flagged:
            g = games[gid]
            team_pk = {g.home_team.espn_id: g.home_team_id, g.away_team.espn_id: g.away_team_id}
            slist = D.espn_scoring_list(raw.get("espn", {}).get(gid), team_pk, g.home_team_id, g.away_team_id)
            src_plays = {src: (cfbd_plays if src == SOURCE_CFBD else espn_plays)[gid]
                         for src in (SOURCE_CFBD, SOURCE_ESPN) if gid in derived[src]}
            cls = D.classify_flagged(g, slist, src_plays)
            per_source[gid]["flag_cause"] = cls["cause"]
            per_source[gid]["flag_evidence"] = {"stored": cls["store"], **cls["detail"]}
            if cls["store"] and cls["store"] != sources.get(gid):
                # store the source whose failure is proven source-side, whole
                src = cls["store"]
                sources[gid] = src
                plays[gid] = (cfbd_plays if src == SOURCE_CFBD else espn_plays)[gid]
                drives[gid] = (cfbd_drives if src == SOURCE_CFBD else espn_drives).get(gid, [])
            flags.append({"espn_id": gid, "game": str(g), "final": [g.home_points, g.away_points],
                          "stored_source": sources.get(gid), "chosen_first": D.choose_source(
                              derived[SOURCE_CFBD].get(gid), derived[SOURCE_ESPN].get(gid), g),
                          "cfbd": [c["home"], c["away"]] if (c := derived[SOURCE_CFBD].get(gid)) else None,
                          "espn": [e["home"], e["away"]] if (e := derived[SOURCE_ESPN].get(gid)) else None,
                          **cls})
        self.stdout.write(f"Stored source per game, after flagged games' choice: {dict(Counter(sources.values()))}")
        by_cause = Counter(f["cause"] for f in flags)
        bar = D.pass_bar(o["season"], n, flags)
        self.stdout.write(f"\nFlagged games by cause ({len(flags)} of {n} completed = "
                          f"{len(flags) / n if n else 0:.2%}):")
        for cause, k in by_cause.most_common():
            self.stdout.write(f"  {k:3d}  {cause}")
        for f in flags:
            self.stdout.write(f"  {f['espn_id']} {f['game']}: final {f['final']} CFBD {f['cfbd']} ESPN {f['espn']} "
                              f"stored {f['stored_source']} | {f['cause']} {json.dumps(f['detail'])[:300]}")
        per_team = D.flags_by_team(flags, games)
        many = {t: k for t, k in per_team.most_common() if k > 2}
        self.stdout.write(f"Flagged games per team ({len(per_team)} teams): "
                          f"{json.dumps(dict(per_team.most_common()))}")
        self.stdout.write(f"Teams with more than 2 flagged games: {json.dumps(many) if many else 'none'}")
        if o["mismatch_out"]:
            Path(o["mismatch_out"]).write_text(json.dumps(flags, indent=1))
            self.stdout.write(f"Flagged games written to {o['mismatch_out']}")
        passed = bar["passed"]
        skip = D.skip_no_plays(o["season"], bar, flags, getattr(self, "non_espn_by_game", {}))
        self.stdout.write(f"Pass bar ({bar['rule']}): {'MET' if passed else 'NOT MET'} "
                          f"({bar['parser']} parser/unproven, {bar['flagged']} flagged)")
        self.stdout.write(f"No-plays games: {skip['no_plays']} ({skip['no_plays_cfbd_other_feed_only']} where CFBD "
                          f"has only its other feed); flagged without those {skip['flagged_without_them']}")
        return {"passed": passed, "skip": skip, "per_team": dict(per_team), "drives": drives, "plays": plays, "sources": sources, "per_source": per_source,
                "completed": completed, "flags": flags}

    def _write_plays(self, season, games, plan):
        drives, plays, sources = plan["drives"], plan["plays"], plan["sources"]
        res = D.write_drives_and_plays(games, drives, plays, sources, plan["per_source"])
        self.stdout.write(f"Written: {res['drives']} drives, {res['plays']} plays, {len(res['checks'])} game checks, "
                          f"{res['frozen_drives']} frozen-clock drives")
        # Stored rows are exactly the chosen ones: no leftovers from an earlier run, one row per id
        want_plays = sum(len(v) for v in plays.values())
        want_drives = sum(len(v) for v in drives.values())
        got_plays = CFBPlay.objects.filter(game__season=season).count()
        got_drives = CFBDrive.objects.filter(game__season=season).count()
        assert got_plays == want_plays == res["plays"], f"play rows {got_plays} != chosen plays {want_plays}"
        assert got_drives == want_drives == res["drives"], f"drive rows {got_drives} != chosen drives {want_drives}"
        for src in (SOURCE_CFBD, SOURCE_ESPN):
            want = sum(len(plays[g]) for g, s in sources.items() if s == src)
            got = CFBPlay.objects.filter(game__season=season, source=src).count()
            assert got == want, f"{src} play rows {got} != chosen {want}"
        for model in (CFBDrive, CFBPlay):
            dup = model.objects.values("espn_id").annotate(n=Count("id")).filter(n__gt=1)
            assert not dup.exists(), f"{model.__name__}: duplicate espn ids {list(dup[:5])}"
        checks = CFBGamePlayCheck.objects.filter(game__season=season)
        assert checks.count() == len(sources), "game checks != games with plays"
        flagged_ids = {f["espn_id"] for f in plan["flags"]}
        stored_flags = set(checks.filter(matches_final=False).values_list("game__espn_id", flat=True))
        assert stored_flags == flagged_ids & set(sources), "stored flags != planned flags"
        self.stdout.write(f"Rows = chosen: {got_plays} plays ({dict(Counter(sources.values()))} games by source), "
                          f"{got_drives} drives; no leftovers, one row per id")
        s = D.summarize_checks(list(checks))
        self.stdout.write(f"Plays per game: min {s['plays_min']}, median {s['plays_median']}, max {s['plays_max']};"
                          f" plays without a drive {s['plays_without_drive']}")
        n_drives = res["drives"] or 1
        self.stdout.write(f"Frozen-clock drives: {res['frozen_drives']} of {res['drives']} "
                          f"({res['frozen_drives'] / n_drives:.1%})")


    def _parse_cfbd(self, games, sides, raw):
        drives, skipped = defaultdict(list), Counter()
        drive_rows = [r for r in raw["drives"] if int(r["gameId"]) in games]
        skipped["drives_other_games"] = len(raw["drives"]) - len(drive_rows)
        skipped["drive_not_espn_id"] = sum(1 for r in drive_rows if not D.is_espn_id(r["id"]))
        drive_rows = [r for r in drive_rows if D.is_espn_id(r["id"])]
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
        skipped["play_not_espn_id"] = sum(1 for r in play_rows if not D.is_espn_id(r["id"]))
        self.non_espn_by_game = Counter(int(r["gameId"]) for r in play_rows if not D.is_espn_id(r["id"]))
        skipped["games_with_non_espn_ids"] = len(self.non_espn_by_game)
        play_rows = [r for r in play_rows if D.is_espn_id(r["id"])]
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
        cov = D.espn_field_coverage(plays)
        self.stdout.write(f"ESPN field coverage (before scoring): {cov.get('scoring_plays', 0)} flagged scoring plays; "
                          f"scoringType {cov['pct_scoring_type']:.2%}, end.team {cov['pct_end_team']:.2%}; "
                          f"{cov.get('touchdowns', 0)} TDs, try field (not 'Not Available') {cov['pct_td_try_field']:.2%}")
        self.coverage = cov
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
