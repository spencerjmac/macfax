"""
cfb_ingest_games: the CFB games layer from CFBD (teams, venues, season membership, games, CFBD Elo).

    python manage.py cfb_ingest_games --from 2014 --to 2026
    python manage.py cfb_ingest_games --from 2026 --to 2026 --refresh      # refetch the season in play
    python manage.py cfb_ingest_games --from 2014 --to 2026 --skip-elo-weekly

Per season: one CFBD /games call (regular + postseason, every game with an FBS team), one /teams/fbs call
(membership check), and with weekly Elo one /ratings/elo call per week (preseason, regular weeks, postseason).
Raw responses are cached gzipped under CFB_CACHE_DIR, so a rerun spends no calls unless --refresh.

Conference title games: CFBD's notes name them from 2025 on. For every season the command also reads ESPN's
scoreboard notes on the dates from Nov 29 on of same-conference regular-season games (single-date scoreboards,
FBS group); a game is a title game when either source's notes name a championship (cfb/ingest.py).

Stops (exit 1) on: duplicate game ids in a CFBD response, a game whose teams are the same, HTTP 403/429,
the CFBD run budget (--max-calls). Writes only the cfb_* tables.
"""

import sys
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db.models import Count

from cfb.ingest import (EXPECTED_TITLE_GAMES, duplicate_ids, level_of, parse_game, title_from_notes,
                        upsert_teams, upsert_venues, write_elo_weekly, write_season)
from cfb.models import CFBGame, CFBTeam, CFBTeamSeason
from cfb.providers.cfbd import CFBDClient
from cfb.providers.espn import ESPNClient, scoreboard_events
from cfb.providers.http import SourceBlocked

ET = ZoneInfo("America/New_York")
# Earliest Eastern date a conference title game has been played since 2014 is Nov 30 (2018 Pac-12, MAC)
TITLE_WINDOW_START = "11-29"


class Command(BaseCommand):
    help = "Ingest CFB teams, venues, membership, games and CFBD Elo from CFBD (2014+)."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="first", type=int, default=2014, help="First season (start year)")
        parser.add_argument("--to", dest="last", type=int, default=2026, help="Last season (start year)")
        parser.add_argument("--refresh", action="store_true", help="Refetch instead of reading the raw cache")
        parser.add_argument("--skip-elo-weekly", action="store_true")
        parser.add_argument("--skip-espn-notes", action="store_true")
        parser.add_argument("--max-calls", type=int, default=300, help="CFBD calls this run may spend")

    def handle(self, *args, **o):
        seasons = list(range(o["first"], o["last"] + 1))
        cfbd = CFBDClient(max_calls=o["max_calls"])
        espn = ESPNClient()
        refresh = o["refresh"]
        try:
            self._run(cfbd, espn, seasons, refresh, o)
        except SourceBlocked as exc:
            self.stderr.write(self.style.ERROR(f"STOP: {exc}"))
            sys.exit(1)
        finally:
            self.stdout.write(f"\nCFBD requests this run: {cfbd.requests_made} (cache hits {cfbd.cache_hits}); "
                              f"ESPN requests: {espn.requests_made} (cache hits {espn.cache_hits}); "
                              f"CFBD calls counted this month: {cfbd.counter.this_month()}")

    def _run(self, cfbd, espn, seasons, refresh, o):
        info = cfbd.info()
        self.stdout.write(f"CFBD {info['tierName']}: {info['remainingCalls']}/{info['monthlyLimit']} calls left")

        # 1. Every season's games first (validated before any write)
        raw, parsed = {}, {}
        for season in seasons:
            rows = cfbd.games(season, refresh=refresh)
            dups = duplicate_ids(rows)
            if dups:
                raise SystemExit(f"STOP: {season}: duplicate game ids in CFBD response: {dups[:10]}")
            bad = [r["id"] for r in rows if r["homeId"] == r["awayId"]]
            if bad:
                raise SystemExit(f"STOP: {season}: games with the same team on both sides: {bad[:10]}")
            wrong_season = [r["id"] for r in rows if int(r["season"]) != season]
            if wrong_season:
                raise SystemExit(f"STOP: {season}: rows labeled with another season: {wrong_season[:10]}")
            no_fbs = [r["id"] for r in rows if "fbs" not in (level_of(r.get("homeClassification")),
                                                             level_of(r.get("awayClassification")))]
            if no_fbs:
                self.stdout.write(self.style.WARNING(f"{season}: {len(no_fbs)} rows without an FBS side skipped"))
            raw[season] = [r for r in rows if r["id"] not in set(no_fbs)]
            parsed[season] = [parse_game(r) for r in raw[season]]
        all_ids = Counter(p["espn_id"] for s in parsed.values() for p in s)
        dup_across = [i for i, n in all_ids.items() if n > 1]
        if dup_across:
            raise SystemExit(f"STOP: game ids in more than one season: {dup_across[:10]}")

        # 2. Venues and teams
        self.stdout.write(f"Venues: {upsert_venues(cfbd.venues(refresh=refresh))}")
        names = {}
        for rows in parsed.values():
            for p in rows:
                names[p["home_id"]] = p["home_name"]
                names[p["away_id"]] = p["away_name"]
        teams_meta = cfbd.teams(refresh=refresh)
        t = upsert_teams(set(names), teams_meta, names)
        self.stdout.write(f"Teams: {t['created']} created, {t['updated']} updated; "
                          f"{len(t['no_cfbd_meta'])} without CFBD /teams metadata {t['no_cfbd_meta'][:8]}")

        # 3. Conference title games, then each season's games + membership
        for season in seasons:
            titles = self._title_games(season, parsed[season], espn, refresh, o["skip_espn_notes"])
            res = write_season(season, parsed[season], titles)
            n_title = len(titles)
            expected = EXPECTED_TITLE_GAMES.get(season)
            flag = "" if expected is None or expected == n_title else f"  <-- expected {expected}"
            self.stdout.write(f"{season}: {res['created']} created, {res['updated']} updated; membership "
                              f"{res['membership']} (removed {res['membership_removed']}); title games {n_title}"
                              f" {dict(Counter(titles.values()))}{flag}")
            self._check_fbs_list(season, cfbd, refresh)

        # 4. CFBD weekly Elo (benchmark)
        if not o["skip_elo_weekly"]:
            self._elo_weekly(cfbd, seasons, parsed, refresh)

        self._assert_and_report(seasons, parsed)

    # ── Title games ──────────────────────────────────────────────────────────
    def _title_games(self, season, rows, espn, refresh, skip_espn) -> dict:
        titles = {}
        for p in rows:
            if title_from_notes(p["notes"], p["season_type"], p["home_conference"], p["away_conference"]):
                titles[p["espn_id"]] = "cfbd_notes"
        if skip_espn:
            return titles
        candidates = [p for p in rows if p["season_type"] == "regular" and p["home_conference"]
                      and p["home_conference"] == p["away_conference"]
                      and p["home_conference"] != "FBS Independents"
                      and p["start_date"].astimezone(ET).strftime("%m-%d") >= TITLE_WINDOW_START]
        by_id = {p["espn_id"]: p for p in candidates}
        espn_titles = set()
        for day in sorted({p["start_date"].astimezone(ET).strftime("%Y%m%d") for p in candidates}):
            data = espn.get("/scoreboard", {"dates": day, "groups": 80, "limit": 500}, refresh=refresh)
            for ev in scoreboard_events(data):
                p = by_id.get(ev["id"])
                if p and any(title_from_notes(n, "regular", p["home_conference"], p["away_conference"])
                             for n in ev["notes"]):
                    espn_titles.add(ev["id"])
        only_cfbd = sorted(set(titles) - espn_titles)
        only_espn = sorted(espn_titles - set(titles))
        cfbd_has_notes = any(v == "cfbd_notes" for v in titles.values())
        if cfbd_has_notes and (only_cfbd or only_espn):
            self.stdout.write(self.style.WARNING(f"{season}: title notes disagree: CFBD only {only_cfbd}, "
                                                 f"ESPN only {only_espn}"))
        for gid in espn_titles:
            titles.setdefault(gid, "espn_notes")
        return titles

    def _check_fbs_list(self, season, cfbd, refresh):
        listed = {int(t["id"]) for t in cfbd.fbs_teams(season, refresh=refresh)}
        ours = set(CFBTeamSeason.objects.filter(season=season, level="fbs").values_list("team__espn_id", flat=True))
        if listed != ours:
            names = dict(CFBTeam.objects.values_list("espn_id", "school"))
            self.stdout.write(self.style.WARNING(
                f"  {season} FBS list vs game rows: listed only {[(i, names.get(i)) for i in sorted(listed - ours)]}; "
                f"games only {[(i, names.get(i)) for i in sorted(ours - listed)]}"))
        else:
            self.stdout.write(f"  {season} FBS teams: {len(ours)} (matches CFBD /teams/fbs)")

    # ── Weekly Elo ───────────────────────────────────────────────────────────
    def _elo_weekly(self, cfbd, seasons, parsed, refresh):
        school_ids = defaultdict(set)
        for tid, school in CFBTeam.objects.values_list("id", "school"):
            school_ids[school].add(tid)
        team_by_school = {s: next(iter(ids)) for s, ids in school_ids.items() if len(ids) == 1}
        ambiguous = sorted(s for s, ids in school_ids.items() if len(ids) > 1)
        if ambiguous:
            self.stdout.write(self.style.WARNING(f"Elo: ambiguous school names skipped: {ambiguous}"))
        for season in seasons:
            weeks = sorted({p["week"] for p in parsed[season] if p["season_type"] == "regular"})
            plan = [("regular", 0, True)] + [("regular", w, False) for w in weeks] + [("postseason", 1, False)]
            unmatched = Counter()
            rows_total = 0
            for season_type, week, pre in plan:
                rows = cfbd.elo(season, preseason=True, refresh=refresh) if pre else \
                    cfbd.elo(season, week=week, season_type=season_type, refresh=refresh)
                res = write_elo_weekly(season, season_type, week, rows, team_by_school)
                rows_total += res["rows"]
                unmatched.update(res["unmatched"])
            self.stdout.write(f"{season} Elo weekly: {len(plan)} weeks, {rows_total} rows"
                              + (f", unmatched names {dict(unmatched)}" if unmatched else ""))

    # ── Final assertions ─────────────────────────────────────────────────────
    def _assert_and_report(self, seasons, parsed):
        dup = (CFBGame.objects.values("espn_id").annotate(n=Count("id")).filter(n__gt=1))
        assert not dup.exists(), f"duplicate espn_id rows: {list(dup[:10])}"
        for season in seasons:
            in_db = CFBGame.objects.filter(season=season).count()
            assert in_db == len(parsed[season]), f"{season}: {in_db} rows vs {len(parsed[season])} in source"
        self.stdout.write(self.style.SUCCESS("\nAsserted: one row per game id; every season's row count equals "
                                             "the source's FBS-involved game count."))
