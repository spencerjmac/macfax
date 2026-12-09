"""
Task 0.10c: recompute 2020-21 and 2021-22 (seasons 2021, 2022) after the canceled-games fix.

Until 2026-12-04 canceled and postponed games were stored as 'final' 0-0 (0.10b,
2026-12-04_canceled_games.py). The relabel fixed the games, but the stored ratings of these two seasons
were built on the old data: compute_hca and compute_sigma counted the 0-0 games, the solver counted
them as games played (shrinkage), and game 103275 (Towson-Delaware, suspended) sat inside 2021-22.
Every other season had at most a few such games and moved by <= 0.044 HCA, so only these two are redone.

The chain is the nightly's (update_ncaa_teams), for each season, full season then pre-tournament:
  full: compute_team_metrics, compute_national_averages, compute_adjusted_ratings (also Game Scores),
        compute_hca --recompute, compute_sigma, compute_adjusted_four_factors, compute_four_factor_index,
        train_four_factor_regression, compute_sor, compute_game_value, compute_sos (also luck), compute_wab
  pre:  PRE_TOURNAMENT_CHAIN (metrics, ratings, adjusted four factors, FFI, SOS, WAB; --pre-tournament)
Left out: seed_conferences (conference labels stay as they are), fetch_net_rankings (live), forecasts.

Everything runs in one transaction. Before it commits, the script checks that no other season's rows
changed in the four tables the chain writes, that conference labels and games did not change, and (with
--expect-hca) that the new home-court values are the ones the rehearsal showed; otherwise it rolls back.

Run from backend/:
  python data_fixes/2026-12-08_recompute_2021_2022.py --out DIR                  # rehearsal, rolled back
  python data_fixes/2026-12-08_recompute_2021_2022.py --out DIR --apply --expect-hca 2021=2.87,2022=3.15
  python data_fixes/2026-12-08_recompute_2021_2022.py --restore DIR [--apply]     # undo from DIR/before/

DIR must be new or empty. DIR/before/ is written before anything changes: every row of the two seasons
in core_teamseasonratings, core_teamseasonmetrics, core_nationalaverages and core_teamgamestats (CSV,
all columns). DIR/after/ holds the same rows after the chain, DIR/out/ each command's output and
DIR/summary.txt the step times and checks. --restore writes every column of DIR/before/ back by id
(rolled back unless --apply).
"""

import argparse
import csv
import io
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402
from django.db import connection, transaction  # noqa: E402

from ncaa.management.commands._pipeline_base import PRE_TOURNAMENT_CHAIN  # noqa: E402

SEASONS = (2021, 2022)
POST = [
    ("compute_team_metrics", {}),
    ("compute_national_averages", {}),
    ("compute_adjusted_ratings", {}),
    ("compute_hca", {"recompute": True}),
    ("compute_sigma", {}),
    ("compute_adjusted_four_factors", {}),
    ("compute_four_factor_index", {}),
    ("train_four_factor_regression", {}),
    ("compute_sor", {}),
    ("compute_game_value", {}),
    ("compute_sos", {}),
    ("compute_wab", {}),
]
PRE = [(cmd, {"pre_tournament": True}) for cmd in PRE_TOURNAMENT_CHAIN]

SEASON_IDS = "(select id from core_season where year in %(seasons)s)"
GAME_IDS = "(select id from core_game where season_year in %(seasons)s)"
# table -> rows of the two seasons
TABLES = {
    "core_teamseasonratings": f"season_id in {SEASON_IDS}",
    "core_teamseasonmetrics": f"season_id in {SEASON_IDS}",
    "core_nationalaverages": f"season_id in {SEASON_IDS}",
    "core_teamgamestats": f"game_id in {GAME_IDS}",
}
# Must be identical before and after the chain
GUARDS = {
    **{f"{t} (other seasons)": f"select * from {t} t where not ({w})" for t, w in TABLES.items()},
    "conference labels (TSM.conference_id)":
        "select id, conference_id from core_teamseasonmetrics t",
    "games (status, scores, sites, flags)":
        "select id, season_year, game_date, status, home_team_id, away_team_id, home_score, away_score, "
        "neutral_site, is_conference from core_game t",
}


class Rollback(Exception):
    pass


def params():
    return {"seasons": SEASONS}


def fingerprint(sql: str) -> str:
    with connection.cursor() as c:
        c.execute(f"select md5(string_agg(md5(q::text), '' order by q.id)) from ({sql}) q", params())
        return c.fetchone()[0] or "empty"


def copy_out(table: str, where: str, path: Path) -> int:
    with connection.cursor() as c:
        sql = c.mogrify(f"select * from {table} where {where} order by id", params()).decode()
        with open(path, "w", newline="") as f:
            c.cursor.copy_expert(f"copy ({sql}) to stdout with csv header", f)
    with open(path) as f:
        return sum(1 for _ in f) - 1


def dump(dirpath: Path) -> dict:
    dirpath.mkdir(parents=True, exist_ok=False)
    return {t: copy_out(t, w, dirpath / f"{t}.csv") for t, w in TABLES.items()}


def national(label: str) -> list[str]:
    with connection.cursor() as c:
        c.execute(
            "select s.year, na.hca_points, na.prediction_sigma, na.avg_ortg, na.avg_pace, na.total_games "
            "from core_nationalaverages na join core_season s on s.id = na.season_id "
            "where s.year in %(seasons)s order by s.year", params())
        return [f"{label} {y}: hca {h:.4f} sigma {s:.4f} avg_ortg {o:.4f} avg_pace {p:.4f} games {g}"
                for y, h, s, o, p, g in c.fetchall()]


def run_chain(out: Path, log) -> None:
    (out / "out").mkdir(parents=True, exist_ok=True)
    for year in SEASONS:
        for phase, steps in (("post", POST), ("pre", PRE)):
            for cmd, extra in steps:
                buf = io.StringIO()
                t0 = time.time()
                try:
                    call_command(cmd, season=year, stdout=buf, stderr=buf, **extra)
                    status = "ok"
                except BaseException as e:  # noqa: BLE001 -- SystemExit from a command included
                    status = f"ERROR {type(e).__name__}: {e}"
                (out / "out" / f"{year}_{phase}_{cmd}.txt").write_text(buf.getvalue() + "\n" + status + "\n")
                log(f"{year} {phase} {cmd} {time.time() - t0:.0f}s {status}")
                if status != "ok":  # all or nothing: any failed step rolls the whole run back
                    raise Rollback(f"{year} {phase} {cmd} failed")


def parse_expect(text: str | None) -> dict[int, float]:
    if not text:
        return {}
    return {int(k): float(v) for k, v in (part.split("=") for part in text.split(","))}


def recompute(a) -> None:
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    summary = open(out / "summary.txt", "a")

    def log(line: str) -> None:
        print(line, flush=True)
        summary.write(line + "\n")
        summary.flush()

    expect = parse_expect(a.expect_hca)
    log(f"mode: {'APPLY' if a.apply else 'rehearsal (rolled back)'}; seasons {SEASONS}")
    counts = dump(out / "before")
    log(f"before/: {counts}")
    try:
        with transaction.atomic():
            guards = {name: fingerprint(sql) for name, sql in GUARDS.items()}
            for line in national("before"):
                log(line)
            run_chain(out, log)
            for line in national("after"):
                log(line)
            log(f"after/: {dump(out / 'after')}")
            bad = [name for name, sql in GUARDS.items() if fingerprint(sql) != guards[name]]
            for name in GUARDS:
                log(f"guard {'CHANGED' if name in bad else 'unchanged'}: {name}")
            if bad:
                raise Rollback(f"guard changed: {bad}")
            if expect:
                with connection.cursor() as c:
                    c.execute("select s.year, na.hca_points from core_nationalaverages na join core_season s "
                              "on s.id = na.season_id where s.year in %(seasons)s", params())
                    got = dict(c.fetchall())
                off = {y: got.get(y) for y, v in expect.items() if got.get(y) is None or abs(got[y] - v) > 0.005}
                if off:
                    raise Rollback(f"--expect-hca {expect}, got {got}")
                log(f"--expect-hca matches: {got}")
            if not a.apply:
                raise Rollback("rehearsal: rolled back")
        log("COMMITTED")
    except Rollback as e:
        log(f"ROLLED BACK: {e}")
        if a.apply:
            sys.exit(1)


def restore(a) -> None:
    src = Path(a.restore) / "before"
    print(f"restore from {src}: {'APPLY' if a.apply else 'rehearsal (rolled back)'}", flush=True)
    try:
        with transaction.atomic(), connection.cursor() as c:
            for table, where in TABLES.items():
                path = src / f"{table}.csv"
                with open(path) as f:
                    cols = next(csv.reader(f))
                tmp = f"restore_{table}"
                c.execute(f"create temp table {tmp} (like {table} including defaults) on commit drop")
                with open(path) as f:
                    c.cursor.copy_expert(f"copy {tmp} ({', '.join(cols)}) from stdin with csv header", f)
                sets = ", ".join(f"{col} = r.{col}" for col in cols if col != "id")
                c.execute(f"update {table} t set {sets} from {tmp} r where t.id = r.id")
                updated = c.rowcount
                c.execute(f"select count(*) from {tmp}")
                n = c.fetchone()[0]
                c.execute(f"select count(*) from {table} t where {where} and t.id not in (select id from {tmp})",
                          params())
                extra = c.fetchone()[0]
                print(f"{table}: {updated}/{n} rows written back; rows not in the backup: {extra}", flush=True)
                if updated != n or extra:
                    raise Rollback(f"{table}: backup and table rows differ; nothing restored")
            if not a.apply:
                raise Rollback("rehearsal: rolled back")
        print("RESTORED", flush=True)
    except Rollback as e:
        print(f"ROLLED BACK: {e}", flush=True)
        if a.apply:
            sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="Output directory (new or empty)")
    ap.add_argument("--apply", action="store_true", help="Commit (default: roll back)")
    ap.add_argument("--expect-hca", help="e.g. 2021=2.87,2022=3.15: roll back unless the new HCA matches (±0.005)")
    ap.add_argument("--restore", metavar="DIR", help="Write DIR/before/ back")
    a = ap.parse_args()
    if a.restore:
        restore(a)
    elif a.out:
        recompute(a)
    else:
        ap.error("--out DIR or --restore DIR")


if __name__ == "__main__":
    main()
