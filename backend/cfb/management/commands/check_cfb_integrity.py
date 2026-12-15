"""
Read-only integrity checks for the CFB games and play-by-play tables, in the check_ncaa_integrity runner's shape
(one row per problem: season, severity, detail; exit 1 if any check FAILs).

  duplicate_ids      one row per game, drive and play id
  play_drive_game    every play's drive belongs to the play's game
  stored_closure     each game's check row matches its stored plays: play and drive counts, the derived final (score
                     after the last play), matches_final against the game's final; plays without a check row
  flag_cause         every flagged game has a known source-side cause and stored evidence; closed games have neither
  training_sets      play_based_games() = closed games plus the try-only cause; wp_training_games() = closed games
  fbs_counts         FBS teams and completed games per season against the cached CFBD /teams/fbs and /games
  neutral            is_neutral present on every game (WARN: a season with no neutral game)
  roster_rule        stored player box rows equal the roster rule recomputed from the cached CFBD responses, and the
                     run logs' "roster rule:" lines (--run-logs) name the same cases

CFBD is read from the raw cache only (no requests): a season not cached is a WARN, not a fetch.

    python manage.py check_cfb_integrity
    python manage.py check_cfb_integrity --season 2021 --examples 20
"""

import json
import re
import sys
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from cfb import ingest_detail as D
from cfb.ingest import level_of
from cfb.models import (LEVEL_FBS, CFBGame, CFBGamePlayCheck, CFBPlayerGameStats, CFBTeamSeason, play_based_games,
                        wp_training_games)
from cfb.providers.cfbd import CallBudgetExceeded, CFBDClient

GAMES_IN = "g.season between %(lo)s and %(hi)s"

SQL_CHECKS = [
    ("duplicate_ids", "one row per game / drive / play id", f"""
        select g.season, 'FAIL' severity, 'game id ' || g.espn_id || ' x' || count(*) detail
        from cfb_cfbgame g where {GAMES_IN} group by g.season, g.espn_id having count(*) > 1
        union all
        select min(g.season), 'FAIL', 'drive id ' || d.espn_id || ' x' || count(*)
        from cfb_cfbdrive d join cfb_cfbgame g on g.id = d.game_id where {GAMES_IN} group by d.espn_id
        having count(*) > 1
        union all
        select min(g.season), 'FAIL', 'play id ' || p.espn_id || ' x' || count(*)
        from cfb_cfbplay p join cfb_cfbgame g on g.id = p.game_id where {GAMES_IN} group by p.espn_id
        having count(*) > 1
    """),
    ("play_drive_game", "play's drive is in the play's game", f"""
        select g.season, 'FAIL' severity, 'play ' || p.espn_id || ' in game ' || g.espn_id || ': drive ' || d.espn_id
               || ' belongs to another game' detail
        from cfb_cfbplay p join cfb_cfbgame g on g.id = p.game_id join cfb_cfbdrive d on d.id = p.drive_id
        where {GAMES_IN} and d.game_id <> p.game_id
    """),
    ("stored_closure", "check row matches the stored plays and drives", f"""
        with pl as (
            select p.game_id, count(*) n,
                   (array_agg(p.home_score order by p.sequence desc))[1] h,
                   (array_agg(p.away_score order by p.sequence desc))[1] a
            from cfb_cfbplay p join cfb_cfbgame g on g.id = p.game_id where {GAMES_IN} group by p.game_id),
        dr as (select d.game_id, count(*) n from cfb_cfbdrive d join cfb_cfbgame g on g.id = d.game_id
               where {GAMES_IN} group by d.game_id)
        select g.season, 'FAIL' severity, 'game ' || g.espn_id || ': check ' || c.plays || ' plays / ' || c.drives
               || ' drives, derived ' || c.derived_home || '-' || c.derived_away || ', matches ' || c.matches_final
               || '; stored ' || coalesce(pl.n, 0) || ' plays / ' || coalesce(dr.n, 0) || ' drives, last score '
               || coalesce(pl.h, 0) || '-' || coalesce(pl.a, 0) || ', final ' || coalesce(g.home_points::text, '-')
               || '-' || coalesce(g.away_points::text, '-') detail
        from cfb_cfbgameplaycheck c join cfb_cfbgame g on g.id = c.game_id
        left join pl on pl.game_id = g.id left join dr on dr.game_id = g.id
        where {GAMES_IN} and (c.plays <> coalesce(pl.n, 0) or c.drives <> coalesce(dr.n, 0)
              or c.derived_home <> coalesce(pl.h, 0) or c.derived_away <> coalesce(pl.a, 0)
              or c.matches_final <> coalesce(c.derived_home = g.home_points and c.derived_away = g.away_points, false))
        union all
        select g.season, 'FAIL', 'game ' || g.espn_id || ': ' || pl.n || ' plays but no check row'
        from pl join cfb_cfbgame g on g.id = pl.game_id
        where not exists (select 1 from cfb_cfbgameplaycheck c where c.game_id = g.id)
        union all
        select g.season, 'WARN', 'game ' || g.espn_id || ' completed with no stored plays'
        from cfb_cfbgame g
        where {GAMES_IN} and g.completed and g.home_points is not null
          and not exists (select 1 from cfb_cfbgameplaycheck c where c.game_id = g.id)
          and exists (select 1 from cfb_cfbgameplaycheck c join cfb_cfbgame g2 on g2.id = c.game_id
                      where g2.season = g.season)
    """),
]


def flag_cause(lo, hi, ctx) -> list:
    rows = []
    qs = CFBGamePlayCheck.objects.filter(game__season__range=(lo, hi)).values_list(
        "game__season", "game__espn_id", "matches_final", "flag_cause", "flag_evidence")
    for season, gid, ok, cause, evidence in qs.iterator(chunk_size=2000):
        if ok and (cause or evidence):
            rows.append((season, "FAIL", f"game {gid} closes but has cause {cause!r} / evidence"))
        elif not ok:
            if cause not in D.SOURCE_SIDE_CAUSES:
                rows.append((season, "FAIL", f"game {gid} flagged with cause {cause!r}"))
            if not evidence:
                rows.append((season, "FAIL", f"game {gid} flagged with no evidence"))
    return rows


def training_sets(lo, hi, ctx) -> list:
    rows = []
    checks = CFBGamePlayCheck.objects.filter(game__season__range=(lo, hi))
    closed = set(checks.filter(matches_final=True).values_list("game_id", flat=True))
    try_only = set(checks.filter(matches_final=False, flag_cause=D.CAUSE_TRY_MISSING)
                   .values_list("game_id", flat=True))
    for name, got, want in (("play_based_games", set(play_based_games(ctx["seasons"]).values_list("id", flat=True)),
                             closed | try_only),
                            ("wp_training_games", set(wp_training_games(ctx["seasons"]).values_list("id", flat=True)),
                             closed)):
        diff = got ^ want
        if diff:
            games = dict(CFBGame.objects.filter(id__in=diff).values_list("id", "season"))
            rows += [(games[g], "FAIL", f"{name}: game pk {g} {'extra' if g in got else 'missing'}") for g in diff]
    ctx["notes"].append(f"training_sets: {len(closed)} closed, {len(try_only)} try-only; play_based "
                        f"{len(closed | try_only)}, wp {len(closed)}")
    return rows


def fbs_counts(lo, hi, ctx) -> list:
    rows = []
    cfbd = ctx["cfbd"]
    for season in ctx["seasons"]:
        try:
            teams = cfbd.fbs_teams(season)
            games = cfbd.games(season)
        except CallBudgetExceeded:
            rows.append((season, "WARN", "CFBD /teams/fbs or /games not cached; not compared"))
            continue
        n_teams = CFBTeamSeason.objects.filter(season=season, level=LEVEL_FBS).count()
        if n_teams != len(teams):
            rows.append((season, "FAIL", f"FBS teams: {n_teams} stored, CFBD lists {len(teams)}"))
        src = {int(r["id"]) for r in games if r.get("completed") and "fbs" in (
            level_of(r.get("homeClassification")), level_of(r.get("awayClassification")))}
        ours = set(CFBGame.objects.filter(season=season, completed=True).values_list("espn_id", flat=True))
        if src != ours:
            rows.append((season, "FAIL", f"completed games: {len(ours)} stored, CFBD {len(src)}; missing "
                                         f"{sorted(src - ours)[:5]} extra {sorted(ours - src)[:5]}"))
    return rows


def neutral(lo, hi, ctx) -> list:
    with connection.cursor() as cur:
        cur.execute("select season, count(*) filter (where is_neutral is null), count(*) filter (where is_neutral) "
                    "from cfb_cfbgame where season between %s and %s group by season", [lo, hi])
        out = cur.fetchall()
    rows = [(s, "FAIL", f"{missing} games without is_neutral") for s, missing, _ in out if missing]
    return rows + [(s, "WARN", "no neutral-site game in the season") for s, _, n in out if not n]


def logged_cases(path: Path) -> set | None:
    """{(game pk, athlete id, kept team pk)} from a run log's "roster rule:" lines; None without the log."""
    if not path.exists():
        return None
    out = set()
    for line in path.read_text().splitlines():
        m = re.match(r"\s*roster rule: (\{.*\})\s*$", line)
        if m:
            c = json.loads(m.group(1))
            out.add((c["game"], c["athlete"], c["kept"]))
    return out


def roster_rule(lo, hi, ctx) -> list:
    rows, cfbd = [], ctx["cfbd"]
    by_school = D.team_by_cfbd_school()
    for season in ctx["seasons"]:
        stored = CFBPlayerGameStats.objects.filter(game__season=season)
        if not stored.exists():
            continue
        games = {g.espn_id: g for g in CFBGame.objects.filter(season=season)}
        try:
            raw = [r for st, w in sorted({(g.season_type, g.week) for g in games.values()})
                   for r in cfbd.game_player_stats(season, w, st)]
            roster = D.roster_team_ids(cfbd.roster(season), by_school)
        except CallBudgetExceeded:
            rows.append((season, "WARN", "CFBD player box or roster not cached; not compared"))
            continue
        parsed = []
        for r in raw:
            g = games.get(int(r["id"]))
            if g is None:
                continue
            stats, _ = D.player_stat_rows(r, {"home": g.home_team_id, "away": g.away_team_id})
            parsed += [(g.pk, team, pid, None) for team, pid in stats]
        kept, cases = D.resolve_both_teams(parsed, roster)
        want = {(g, t, pid) for g, t, pid, _ in kept}
        have = set(stored.values_list("game_id", "team_id", "player__espn_id"))
        if want != have:
            rows.append((season, "FAIL", f"player box rows: {len(have)} stored, rule gives {len(want)}; missing "
                                         f"{sorted(want - have)[:3]} extra {sorted(have - want)[:3]}"))
        dropped = sum(c["dropped"] for c in cases)
        ctx["notes"].append(f"roster_rule {season}: {len(cases)} cases, {dropped} rows dropped")
        logged = logged_cases(ctx["run_logs"] / f"season{season}.log")
        computed = {(c["game"], c["athlete"], c["kept"]) for c in cases}
        if logged is None:
            ctx["notes"].append(f"roster_rule {season}: no run log")
        elif logged != computed:
            rows.append((season, "FAIL", f"run log names {sorted(logged, key=str)[:3]}, recomputed "
                                         f"{sorted(computed, key=str)[:3]}"))
    return rows


CHECKS = SQL_CHECKS + [
    ("flag_cause", "flagged games have a cause and evidence", flag_cause),
    ("training_sets", "play-based and WP training sets", training_sets),
    ("fbs_counts", "FBS teams and completed games against CFBD (cache)", fbs_counts),
    ("neutral", "is_neutral present", neutral),
    ("roster_rule", "player box rows match the roster rule", roster_rule),
]


class Command(BaseCommand):
    help = "Read-only CFB integrity checks; exits 1 if any check fails."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, help="One season. Default: every season.")
        parser.add_argument("--examples", type=int, default=5, help="Examples printed per check (default 5).")
        parser.add_argument("--run-logs", default=str(Path.home() / "macfax-runs" / "cfb-3"),
                            help="Directory of season<S>.log files to compare roster-rule lines with")

    def handle(self, *args, **opts):
        lo, hi = (opts["season"], opts["season"]) if opts["season"] else (0, 9999)
        seasons = sorted(set(CFBGame.objects.filter(season__range=(lo, hi)).values_list("season", flat=True)))
        ctx = {"notes": [], "seasons": seasons, "run_logs": Path(opts["run_logs"]),
               # max_calls=0: a response that is not cached raises instead of spending a CFBD call
               "cfbd": CFBDClient(max_calls=0, api_key=settings.CFBD_API_KEY or "cache-only")}
        failed = []
        own_tx = not connection.in_atomic_block
        with transaction.atomic():
            with connection.cursor() as cur:
                if own_tx:
                    cur.execute("SET TRANSACTION READ ONLY")
                self.stdout.write(f"CFB integrity checks, seasons {seasons[0] if seasons else '-'}-"
                                  f"{seasons[-1] if seasons else '-'}")
                for name, desc, check in CHECKS:
                    if callable(check):
                        rows = sorted(check(lo, hi, ctx), key=lambda r: (r[1], r[0], r[2]))
                    else:
                        cur.execute(f"select season, severity, detail from ({check}) q order by severity, season, detail",
                                    {"lo": lo, "hi": hi})
                        rows = cur.fetchall()
                    n_fail = sum(1 for r in rows if r[1] == "FAIL")
                    n_warn = len(rows) - n_fail
                    status = "FAIL" if n_fail else ("WARN" if n_warn else "ok")
                    by_season = {}
                    for season, sev, _ in rows:
                        by_season.setdefault(season, [0, 0])[0 if sev == "FAIL" else 1] += 1
                    self.stdout.write(f"\n[{status}] {name}: {n_fail} fail, {n_warn} warn  ({desc})")
                    if by_season:
                        self.stdout.write("  by season: " + ", ".join(
                            f"{s}: {f}" + (f"+{w}w" if w else "") for s, (f, w) in sorted(by_season.items())))
                    for season, sev, detail in rows[:opts["examples"]]:
                        self.stdout.write(f"  {sev} {season}  {detail}")
                    if len(rows) > opts["examples"]:
                        self.stdout.write(f"  ... {len(rows) - opts['examples']} more")
                    if n_fail:
                        failed.append(name)
        for note in ctx["notes"]:
            self.stdout.write(f"note: {note}")
        if failed:
            self.stdout.write(self.style.ERROR(f"\nFAILED: {', '.join(failed)}"))
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("\nAll checks passed (warnings, if any, listed above)."))
