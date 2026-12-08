"""
cfb_check_espn_finals: every completed game of a season in the cfb tables against ESPN's scoreboard.

    python manage.py cfb_check_espn_finals --season 2026
    python manage.py cfb_check_espn_finals --season 2026 --refresh     # refetch ESPN (in season)

Read-only on the database. ESPN weeks come from the scoreboard's own calendar (they need not match CFBD's
week numbers); each week is read for the FBS group (80), then the FCS group (81) for games still unseen,
then a per-game summary for any left. Compared per game: ESPN has it, season, home and away team ids,
completed, final score, neutral flag. Exit 1 on any mismatch (plan: finals must match 100%).
"""

import sys
from collections import Counter

from django.core.management.base import BaseCommand

from cfb.models import CFBGame
from cfb.providers.espn import ESPNClient, scoreboard_events
from cfb.providers.http import SourceBlocked

ESPN_SEASON_TYPES = {"2": "regular", "3": "postseason"}


class Command(BaseCommand):
    help = "Check a season's completed cfb games against ESPN's scoreboard (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True, help="Start year")
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--max-summaries", type=int, default=40)

    def handle(self, *args, **o):
        season, refresh = o["season"], o["refresh"]
        espn = ESPNClient()
        games = {g.espn_id: g for g in CFBGame.objects.filter(season=season, completed=True)
                 .select_related("home_team", "away_team")}
        try:
            seen = self._scoreboards(espn, season, set(games), refresh)
            missing = sorted(set(games) - set(seen))
            if missing and len(missing) <= o["max_summaries"]:
                for gid in missing:
                    seen[gid] = self._from_summary(espn.summary(gid, refresh=refresh))
        except SourceBlocked as exc:
            self.stderr.write(self.style.ERROR(f"STOP: {exc} (ESPN requests {espn.requests_made})"))
            sys.exit(1)

        problems = Counter()
        examples = []
        for gid, g in sorted(games.items()):
            ev = seen.get(gid)
            if ev is None:
                problems["not on ESPN"] += 1
                examples.append(f"{gid} {g}: not found on ESPN")
                continue
            checks = {
                "season": ev["season"] in (None, season),
                "teams": (ev["home_id"], ev["away_id"]) == (g.home_team.espn_id, g.away_team.espn_id),
                "completed": ev["completed"],
                "final": (ev["home_score"], ev["away_score"]) == (g.home_points, g.away_points),
                "neutral": ev["neutral"] == g.is_neutral,
            }
            for name, ok in checks.items():
                if not ok:
                    problems[name] += 1
                    examples.append(f"{gid} {g}: {name} differs: ours home/away {g.home_team.espn_id}/"
                                    f"{g.away_team.espn_id} {g.home_points}-{g.away_points} neutral={g.is_neutral}"
                                    f" | ESPN {ev['home_id']}/{ev['away_id']} {ev['home_score']}-{ev['away_score']}"
                                    f" neutral={ev['neutral']} completed={ev['completed']} season={ev['season']}")
        n = len(games)
        ok = n - len({e.split(" ", 1)[0] for e in examples})
        self.stdout.write(f"\n{season}: {n} completed games; {ok} match ESPN on every field. "
                          f"ESPN requests {espn.requests_made} (cache hits {espn.cache_hits}).")
        for name in ("not on ESPN", "season", "teams", "completed", "final", "neutral"):
            self.stdout.write(f"  {name:12s} mismatches: {problems[name]}")
        for line in examples[:40]:
            self.stdout.write(f"  {line}")
        if problems:
            self.stdout.write(self.style.ERROR("FAIL"))
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("PASS: every final matches ESPN"))

    def _scoreboards(self, espn, season, wanted, refresh) -> dict:
        first = espn.scoreboard(season, 1, 2, refresh=refresh)
        weeks = []
        for block in (first.get("leagues") or [{}])[0].get("calendar", []):
            st = ESPN_SEASON_TYPES.get(str(block.get("value")))
            if st:
                weeks += [(int(block["value"]), int(e["value"])) for e in block.get("entries", [])]
        seen = {}
        for group in (80, 81):
            for st, wk in weeks:
                if wanted <= set(seen):
                    return seen
                data = first if (group, st, wk) == (80, 2, 1) else espn.scoreboard(season, wk, st, group=group,
                                                                                  refresh=refresh)
                for ev in scoreboard_events(data):
                    if ev["id"] in wanted:
                        seen[ev["id"]] = ev
        return seen

    @staticmethod
    def _from_summary(data: dict) -> dict:
        comp = data["header"]["competitions"][0]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        score = lambda s: int(sides[s]["score"]) if sides[s].get("score") not in (None, "") else None  # noqa: E731
        return {"id": int(data["header"]["id"]), "season": data["header"].get("season", {}).get("year"),
                "home_id": int(sides["home"]["id"]), "away_id": int(sides["away"]["id"]),
                "home_score": score("home"), "away_score": score("away"),
                "completed": bool(comp["status"]["type"].get("completed")), "neutral": bool(comp.get("neutralSite"))}
