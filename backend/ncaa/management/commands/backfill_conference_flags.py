"""
Management command: backfill_conference_flags

Fills Game.is_conference for past seasons from ESPN event data (rule: ncaa/analytics/conference_flags.py).
Seasons 2005-2025 use the ESPN events stored in Game.raw_json["_raw"] and make no ESPN call. A season without
stored ESPN events (2026: its games came from the NCAA feed) needs one ESPN scoreboard call per game date; the
command refuses unless --fetch is passed, and says how many calls it would make.

Writes only Game.is_conference, and only rows whose value changes (bulk_update with that one field). Never
writes neutral_site. A game without an ESPN event, or whose event lists other teams, keeps its value.

The report per season: True / False / null counts after the run, changes, and disagreement with the fallback
conference_records() uses for unflagged games (same conference in the membership file and not neutral), D1 vs
D1 finals only, with examples.

Usage:
  python manage.py backfill_conference_flags --season 2013 --dry-run
  python manage.py backfill_conference_flags --start 2005 --end 2025 --dry-run
  python manage.py backfill_conference_flags --season 2026 --fetch --dry-run
"""

from __future__ import annotations

from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ncaa.analytics.conference_flags import season_flags
from ncaa.analytics.conference_record import conference_membership

EXAMPLES = 5


class Command(BaseCommand):
    help = "Fill Game.is_conference for past seasons from ESPN event data (stored; --fetch when missing)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, help="One season (ending year)")
        parser.add_argument("--start", type=int, help="First season of a range")
        parser.add_argument("--end", type=int, help="Last season of a range")
        parser.add_argument("--dry-run", action="store_true", default=False)
        parser.add_argument("--fetch", action="store_true", default=False,
                            help="Fetch ESPN scoreboards for a season without stored ESPN events")

    def handle(self, *args, **opts):
        if opts["season"]:
            seasons = [opts["season"]]
        elif opts["start"] and opts["end"]:
            seasons = list(range(opts["start"], opts["end"] + 1))
        else:
            raise CommandError("--season, or --start and --end")
        self.results = {}
        for year in seasons:
            self.results[year] = self._season(year, opts["dry_run"], opts["fetch"])

    def _season(self, year: int, dry: bool, fetch: bool) -> dict:
        from ncaa.models import Game
        from ncaa.utils.d1 import d1_team_ids

        games = list(Game.objects.filter(season_year=year).select_related("home_team", "away_team")
                     .only("id", "game_date", "status", "home_score", "away_score", "neutral_site", "is_conference",
                           "raw_json", "home_team__slug", "away_team__slug", "home_team_id", "away_team_id"))
        events, source, n_wrong_teams = self._stored_events(games)
        if not events:
            dates = sorted({g.game_date for g in games})
            if not fetch:
                self.stdout.write(self.style.WARNING(
                    f"{year}: no stored ESPN events; filling it needs {len(dates)} ESPN scoreboard calls "
                    f"(one per game date). Pass --fetch."))
                return {"skipped": len(dates)}
            events, n_wrong_teams = self._fetched_events(games, dates)
            source = f"ESPN scoreboards, {len(dates)} calls"

        rows = [{"id": g.id, "date": g.game_date, "home": g.home_team.slug, "away": g.away_team.slug,
                 "home_score": g.home_score, "away_score": g.away_score, "status": g.status} for g in games]
        membership = conference_membership(year)
        flags = season_flags(year, events, membership, rows)
        changed = []
        n_change = Counter()
        for g in games:
            if g.id not in flags or flags[g.id] == g.is_conference:
                continue
            n_change[f"{g.is_conference}->{flags[g.id]}"] += 1
            g.is_conference = flags[g.id]
            changed.append(g)
        self.flags = flags

        # After the run: counts, and disagreement with the fallback on D1 vs D1 finals (0-0 canceled left out)
        d1 = d1_team_ids(year)
        after = Counter()
        fb_says_conf, fb_says_non = [], []
        for g in games:
            value = g.is_conference
            after[value] += 1
            if (g.status != "final" or g.home_team_id not in d1 or g.away_team_id not in d1
                    or (g.home_score == 0 and g.away_score == 0) or value is None):
                continue
            home, away = g.home_team.slug, g.away_team.slug
            fallback = (membership.get(home) is not None and membership.get(home) == membership.get(away)
                        and not g.neutral_site)
            if fallback and not value:
                fb_says_conf.append(g)
            elif value and not fallback:
                fb_says_non.append(g)
        finals = [g for g in games if g.status == "final" and g.home_team_id in d1 and g.away_team_id in d1
                  and not (g.home_score == 0 and g.away_score == 0)]
        coverage = sum(1 for g in finals if g.is_conference is not None) / len(finals) if finals else 0
        self.stdout.write(
            f"{year}: {source} | games {len(games)} | True {after[True]} False {after[False]} null {after[None]} | "
            f"changes {dict(n_change) or 0} | events with other teams skipped {n_wrong_teams} | "
            f"D1-v-D1 finals flagged {coverage:.1%} | fallback disagrees: conference by fallback but flag False "
            f"{len(fb_says_conf)}, flag True but not by fallback {len(fb_says_non)}")
        for label, lst in (("fallback conference, flag False", fb_says_conf),
                           ("flag True, fallback not", fb_says_non)):
            for g in lst[:EXAMPLES]:
                self.stdout.write(f"    {label}: {g.game_date} {g.away_team.slug} at {g.home_team.slug}"
                                  f"{' (neutral)' if g.neutral_site else ''} id {g.id}")
        if dry:
            self.stdout.write(f"    [dry-run] {len(changed)} rows would change; nothing written")
        else:
            with transaction.atomic():
                Game.objects.bulk_update(changed, ["is_conference"], batch_size=500)
            self.stdout.write(self.style.SUCCESS(f"    wrote is_conference on {len(changed)} games"))
        return {"true": after[True], "false": after[False], "null": after[None], "changed": len(changed),
                "coverage": coverage, "fallback_conf_flag_false": len(fb_says_conf),
                "flag_true_fallback_not": len(fb_says_non)}

    @staticmethod
    def _espn_ids() -> dict:
        from ncaa.models import TeamExternalId
        ids: dict = {}
        for team_id, ext in TeamExternalId.objects.filter(source="espn").values_list("team_id", "external_id"):
            ids.setdefault(team_id, set()).add(str(ext))
        return ids

    def _stored_events(self, games) -> tuple[dict, str, int]:
        """{game id: ESPN _raw} from Game.raw_json for events with a conferenceCompetition flag. An event whose
        competitors are not the game's two teams (both teams have ESPN ids) is skipped and counted."""
        ids = self._espn_ids()
        events, wrong = {}, 0
        for g in games:
            raw = (g.raw_json or {}).get("_raw") if isinstance(g.raw_json, dict) else None
            comp = ((raw or {}).get("competitions") or [{}])[0] or {}
            if "conferenceCompetition" not in comp:
                continue
            listed = {str((c.get("team") or {}).get("id")) for c in comp.get("competitors") or []}
            home_ids, away_ids = ids.get(g.home_team_id), ids.get(g.away_team_id)
            if home_ids and away_ids and not (home_ids & listed and away_ids & listed):
                wrong += 1
                continue
            events[g.id] = raw
        return events, "stored ESPN events", wrong

    def _fetched_events(self, games, dates) -> tuple[dict, int]:
        """{game id: ESPN _raw} from one ESPN scoreboard call per date, matched by date and team pair (either
        order), as backfill_neutral_flags matches."""
        from ncaa.utils.ncaa_api import ESPNAPIClient

        espn_to_pk = {ext: tid for tid, exts in self._espn_ids().items() for ext in exts}
        by_key = {(g.game_date, frozenset((g.home_team_id, g.away_team_id))): g for g in games}
        client = ESPNAPIClient()
        events, empty = {}, 0
        for n, d in enumerate(dates, start=1):
            rows = client.get_scoreboard(d)
            empty += not rows
            for ev in rows:
                home = espn_to_pk.get(str((ev.get("home") or {}).get("id")))
                away = espn_to_pk.get(str((ev.get("away") or {}).get("id")))
                g = by_key.get((d, frozenset((home, away)))) if home and away else None
                if g is not None and ev.get("_raw"):
                    events[g.id] = ev["_raw"]
            if n % 25 == 0:
                self.stdout.write(f"    ...{n}/{len(dates)} dates, {len(events)} games matched")
        if empty:
            self.stdout.write(self.style.WARNING(f"    {empty} dates returned no ESPN games (errors or empty days)"))
        return events, 0
