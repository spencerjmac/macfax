# s2_guard diagnostic (read-only)

Why `s2_guard` hashed 2025 and 2026 differently on prod. Nothing here writes: the session is set `default_transaction_read_only = on` (a write raises), every solve is `--no-write`, no lock needed.
Takes about 2 minutes (16 full-season solves, ~5 s each locally). Tested locally with the mode at `last_seasons` (2026 all-zero differences; 2027 self-test shows the difference report and top 5); the local DB is back on `projection`.

## 1. Install and run [S], in /opt/macfax

```bash
cat > backups/rollout-v/s2_guard_diag.py <<'GOSHEET_EOF'
# Season guard DIAGNOSTIC. READ-ONLY: the session is set read-only (any write raises), every solve is
# --no-write, nothing is stored. Run on the server (no lock needed), keep the output:
#   docker compose exec -T backend python manage.py shell < backups/rollout-v/s2_guard_diag.py 2>&1 | tee backups/rollout-v/s2_guard_diag.out
#
# For 2025 and 2026 it solves four times, with the mode at last_seasons (config) = A and with
# --prior-mode projection = B, in the order A1 B1 A2 B2, twice: pass 1 as the failed s2_guard did
# (autocommit), pass 2 inside ONE repeatable-read read-only transaction (same snapshot for every solve).
# Same-path pairs (A1/A2, B1/B2) are the run-to-run noise floor: if they differ as much as A1/B1, the
# guard is fine and the solve is not reproducible on this server.
import difflib
import hashlib
import io
import os
import platform
import re
import sys
import time

import django
from django.core.management import call_command
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from ncaa.management.commands.compute_adjusted_ratings import Command
from ncaa.models import NationalAverages, PipelineConfig, Season, Team, TeamSeasonProjection

YEARS = [int(y) for y in os.environ.get("DIAG_YEARS", "2026,2025").split(",")]
FIELDS = ("aor", "adr", "pace")
TERMS = ("sum_weights", "k", "prior_off", "prior_def")
KEY_LINES = re.compile(
    r"^(Season guard|National Average|Max Iterations|Convergence Threshold|Recency|Importance Weighting|"
    r"BPR prior|Dynamic Shrinkage|Fixed Shrinkage|Adaptive Freeze|Fixed Freeze|Last-seasons|Loaded |"
    r"Pre-computed|Computed recency|Processing|Teams with box|.*Converged|.*Did not converge|"
    r"  ✓ Importance|  Importance stats)")


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def hr(title):
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


# ── read-only guarantee ───────────────────────────────────────────────────────────────────────────
q("SET default_transaction_read_only = on")
assert q("show transaction_read_only")[0][0] == "on", "session is not read-only: stop"
print("session read-only: on (a write would raise)")

# ── environment ───────────────────────────────────────────────────────────────────────────────────
hr("ENVIRONMENT")
print(f"python {sys.version.split()[0]} {platform.platform()}; django {django.get_version()}; cpus {os.cpu_count()}")
print("postgres:", q("select version()")[0][0][:90])
for s in ("max_parallel_workers_per_gather", "max_parallel_workers", "synchronize_seqscans", "jit", "shared_buffers",
          "work_mem", "default_statistics_target", "random_page_cost"):
    print(f"  {s} = {q('show ' + s)[0][0]}")
print(f"ADJ_PRIOR_V_FIRST_SEASON = {PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON}")
cfg = PipelineConfig.get_config()
print("PipelineConfig (every field the solve can read):")
for f in cfg._meta.concrete_fields:
    if f.name != "id":
        print(f"  {f.name} = {getattr(cfg, f.name)!r}")
print("model_version tag:", cfg.ratings_model_version)


def table_stats(label):
    print(f"table stats {label}:")
    rows = q("select relname, n_live_tup, n_dead_tup, n_mod_since_analyze, n_tup_upd, n_tup_hot_upd, "
             "to_char(last_autovacuum,'MM-DD HH24:MI:SS'), to_char(last_autoanalyze,'MM-DD HH24:MI:SS'), "
             "to_char(last_vacuum,'MM-DD HH24:MI:SS'), to_char(last_analyze,'MM-DD HH24:MI:SS') "
             "from pg_stat_user_tables where relname in ('core_teamgamestats','core_game','core_team',"
             "'core_teamseasonmetrics','core_teamseasonmembership','core_teamseasonprojection') order by 1")
    print("  relname | live | dead | mod_since_analyze | upd | hot_upd | autovac | autoanalyze | vac | analyze")
    for r in rows:
        print("  " + " | ".join(str(x) for x in r))


table_stats("before")
active0 = q("select count(*) from pg_stat_activity where state='active' and pid<>pg_backend_pid()")[0][0]
print(f"other active backends now: {active0}")

# ── helpers ───────────────────────────────────────────────────────────────────────────────────────


class Run:
    pass


def solve(year, mode, label, capture=False):
    c, out = Command(), io.StringIO()
    kw = {} if mode is None else {"prior_mode": mode}
    r = Run()
    r.label, r.year = label, year
    t0 = time.perf_counter()
    if capture:
        with CaptureQueriesContext(connection) as ctx:
            call_command(c, season=year, no_write=True, stdout=out, stderr=out, **kw)
        r.queries = [x["sql"] for x in ctx.captured_queries]
    else:
        call_command(c, season=year, no_write=True, stdout=out, stderr=out, **kw)
    r.secs = time.perf_counter() - t0
    r.solved = {k: dict(v) for k, v in c.solved.items()}
    r.terms = {k: tuple(v) for k, v in c.team_terms.items()}
    r.prior_mode, r.use_bpr = c.prior_mode, c.use_bpr_prior
    r.text = out.getvalue()
    m = re.findall(r"Max AdjEM change: ([0-9.eE+-]+)", r.text)
    r.changes = m
    r.iters = len(m)
    return r


def stat_line(name, diffs):
    n = len(diffs)
    mx = max(diffs) if diffs else 0.0
    return (f"    {name:<12} max|diff| {mx:.3e}   differ(!=) {sum(d != 0 for d in diffs):>4}/{n}   "
            f">1e-9 {sum(d > 1e-9 for d in diffs):>4}   >1e-6 {sum(d > 1e-6 for d in diffs):>4}   "
            f">1e-3 {sum(d > 1e-3 for d in diffs):>4}")


def compare(x, y, names, top=0):
    """Print and return the max |AdjEM diff| between two runs."""
    ids = sorted(set(x.solved) & set(y.solved))
    only = (set(x.solved) ^ set(y.solved))
    print(f"  {names}: {len(ids)} common teams, {len(only)} only in one run; iterations {x.iters} vs {y.iters}; "
          f"prior_mode {x.prior_mode} vs {y.prior_mode}; use_bpr_prior {x.use_bpr} vs {y.use_bpr}")
    dem = []
    for f in FIELDS:
        print(stat_line(f, [abs(x.solved[t][f] - y.solved[t][f]) for t in ids]))
    dem = [abs((x.solved[t]["aor"] - x.solved[t]["adr"]) - (y.solved[t]["aor"] - y.solved[t]["adr"])) for t in ids]
    print(stat_line("AdjEM", dem))
    for i, nm in enumerate(TERMS):
        print(stat_line(nm, [abs(x.terms[t][i] - y.terms[t][i]) for t in ids if t in x.terms and t in y.terms]))
    mx = max(dem) if dem else 0.0
    if top and mx > 0:
        order = sorted(range(len(ids)), key=lambda i: -dem[i])[:top]
        names_by_id = dict(Team.objects.filter(id__in=[ids[i] for i in order]).values_list("id", "name"))
        print(f"    top {top} by |dAdjEM|:")
        for i in order:
            t = ids[i]
            ax, ay = x.solved[t], y.solved[t]
            print(f"      {names_by_id.get(t, t)!s:<22} AdjEM {ax['aor'] - ax['adr']:.9f} vs {ay['aor'] - ay['adr']:.9f}  "
                  f"d={dem[i]:.3e}  aor d={abs(ax['aor'] - ay['aor']):.2e} adr d={abs(ax['adr'] - ay['adr']):.2e} "
                  f"pace d={abs(ax['pace'] - ay['pace']):.2e}  terms {x.terms.get(t)} vs {y.terms.get(t)}")
    return mx


def data_fingerprint(year):
    return q("select count(*), sum(t.pts), sum(t.fga), sum(t.oreb), sum(t.tov), sum(t.fta), "
             "md5(string_agg(t.game_id::text||':'||t.team_id||':'||coalesce(t.pts,0)||':'||coalesce(t.fga,0)||':'||"
             "coalesce(t.oreb,0)||':'||coalesce(t.tov,0)||':'||coalesce(t.fta,0), ',' order by t.game_id, t.team_id)) "
             "from core_teamgamestats t join core_game g on g.id = t.game_id "
             "where g.season_year = %s and g.status = 'final'", [year])[0]


def pass_block(year, tag, in_txn):
    print(f"\n--- {year} {tag} ---")
    runs = {}
    plan = (("A1", None), ("B1", "projection"), ("A2", None), ("B2", "projection"))
    for label, mode in plan:
        runs[label] = solve(year, mode, f"{tag} {label}", capture=(label == "A1"))
    print("  solve times: " + ", ".join(f"{k} {v.secs:.1f}s" for k, v in runs.items()))
    print("  prior_mode: " + ", ".join(f"{k}={v.prior_mode}" for k, v in runs.items()))
    print("  last Max AdjEM change: " + ", ".join(f"{k}={v.changes[-1] if v.changes else '-'} (iter {v.iters})"
                                                  for k, v in runs.items()))
    ab = compare(runs["A1"], runs["B1"], "A1 vs B1 (the failed comparison)", top=5)
    aa = compare(runs["A1"], runs["A2"], "A1 vs A2 (same path, noise floor)")
    bb = compare(runs["B1"], runs["B2"], "B1 vs B2 (same path, noise floor)")
    ab2 = compare(runs["A2"], runs["B2"], "A2 vs B2", top=0)
    noise = max(aa, bb)
    if ab == 0 and noise == 0:
        verdict = "A == B exactly and the solve is reproducible"
    elif ab == 0:
        verdict = f"A == B exactly this time, but the same path differs run to run by up to {noise:.2e}"
    elif noise > 0 and ab <= max(10 * noise, 1e-9):
        verdict = (f"A != B by {ab:.2e}, the same size as run-to-run noise of one path ({noise:.2e}): the solve is "
                   "not reproducible here; the guard is not the cause")
    elif noise == 0:
        verdict = (f"A != B by {ab:.2e} while each path reproduces exactly: the two paths are fed different "
                   "inputs or parameters (see the transcript diff and the parameter dump)")
    else:
        verdict = f"A != B by {ab:.2e}, more than run-to-run noise ({noise:.2e}); also not reproducible"
    print(f"  VERDICT {year} {tag}: {verdict}")
    return runs


# ── per year ──────────────────────────────────────────────────────────────────────────────────────
results = {}
for year in YEARS:
    hr(f"SEASON {year}")
    season = Season.objects.get(year=year)
    na = NationalAverages.objects.get(season=season)
    print("Season row:", {f.name: getattr(season, f.name) for f in season._meta.concrete_fields
                          if f.name in ("year", "display_name", "is_current", "selection_sunday_date")})
    print("NationalAverages (both paths read avg_ortg and avg_pace):")
    for f in na._meta.concrete_fields:
        if f.name not in ("id", "season"):
            print(f"  {f.name} = {getattr(na, f.name)!r}")
    n_proj = TeamSeasonProjection.objects.filter(projected_season_year=year, projected_adj_o__isnull=False,
                                                 projected_adj_d__isnull=False).count()
    print(f"projection prior source: TeamSeasonProjection rows projected_season_year={year}: {n_proj}")
    print("HCA: not an input to this solve. Site factors are the constants 0.9862/1.0140 (home/away), 1.0 neutral, "
          "plus 0.001 per 1,000 ft elevation (compute_adjusted_ratings.py); stored HCA is only used after the solve.")
    fp0 = data_fingerprint(year)
    print(f"input fingerprint (final team-game rows: count, sum pts/fga/oreb/tov/fta, md5): {fp0}")

    # pass 1: autocommit, as the failed s2_guard
    runs1 = pass_block(year, "pass 1 (autocommit, as s2_guard ran)", in_txn=False)

    # parameters and inputs, from the transcripts of A1 and B1
    print("\n  Parameters and inputs each path used (key lines of the solver's own log):")
    for lab in ("A1", "B1"):
        print(f"   [{lab}] prior_mode={runs1[lab].prior_mode} use_bpr_prior={runs1[lab].use_bpr}")
        for line in runs1[lab].text.splitlines():
            if KEY_LINES.match(line):
                print("      " + line.strip())
    print("   Per path, from the code: k = Dynamic Shrinkage line above (same schedule: adj_ratings_shrinkage_*); "
          "tempo prior = league average pace in both (V's tempo prior and season weights rho are not used: guarded); "
          "fade = bpr_prior_decay_games over TeamSeasonProjection when coverage >= bpr_prior_min_coverage.")
    a_lines = [l for l in runs1["A1"].text.splitlines()]
    b_lines = [l for l in runs1["B1"].text.splitlines()]
    d = [l for l in difflib.unified_diff(a_lines, b_lines, "A1", "B1", n=0, lineterm="")
         if not l.startswith(("---", "+++", "@@"))]
    print(f"\n  Transcript diff A1 vs B1 ({len(d)} differing lines; the Season guard line is expected):")
    for l in d[:40]:
        print("   " + l)

    # row order of the solver's main query, run repeatedly
    sql = next((s for s in runs1["A1"].queries if "core_teamgamestats" in s and "went_to_ot" in s
                and s.lstrip().upper().startswith("SELECT")), None)
    print("\n  Row order of the solver's team-game query (no ORDER BY in the code):")
    if sql is None:
        print("   (query not captured)")
    else:
        try:
            orders = []
            for _ in range(4):
                with connection.cursor() as cur:
                    cur.execute(sql)
                    orders.append([(r[2], r[0]) for r in cur.fetchall()])
            base = orders[0]
            same_set = all(sorted(o) == sorted(base) for o in orders)
            moved = [sum(a != b for a, b in zip(base, o)) for o in orders[1:]]
            print(f"   rows {len(base)}; same rows every run: {same_set}; "
                  f"positions that differ from run 1 in runs 2-4: {moved}")
            with connection.cursor() as cur:
                cur.execute("EXPLAIN " + sql)
                plan = [r[0] for r in cur.fetchall()]
            para = [l for l in plan if "Gather" in l or "Parallel" in l]
            print(f"   plan lines {len(plan)}; parallel/Gather lines: {len(para)}")
            for l in plan[:14]:
                print("     " + l[:150])
        except Exception as e:
            print(f"   could not re-run the query: {e!r}")

    # pass 2: one repeatable-read read-only transaction, one snapshot for all four solves
    with transaction.atomic():
        q("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        runs2 = pass_block(year, "pass 2 (one repeatable-read snapshot)", in_txn=True)
    fp1 = data_fingerprint(year)
    print(f"\n  input fingerprint after both passes equal to before: {fp0 == fp1}")
    results[year] = (runs1, runs2)

hr("AFTER")
table_stats("after")
active1 = q("select count(*) from pg_stat_activity where state='active' and pid<>pg_backend_pid()")[0][0]
print(f"other active backends now: {active1} (was {active0})")
print("S2 GUARD DIAG DONE (nothing was written)")
GOSHEET_EOF
docker compose exec -T backend python manage.py shell < backups/rollout-v/s2_guard_diag.py 2>&1 | tee backups/rollout-v/s2_guard_diag.out | tail -5
```

Expect the last line `S2 GUARD DIAG DONE (nothing was written)`. Send me `backups/rollout-v/s2_guard_diag.out`.

## 2. What it prints, per season (2026, then 2025)

- Environment: Postgres settings that change plans (parallel workers, synchronize_seqscans, jit), every `PipelineConfig` field, `pg_stat_user_tables` for `core_teamgamestats` (dead rows, rows modified since analyze, last autovacuum/autoanalyze) before and after.
- Inputs: the season's `NationalAverages` row, projection-prior row count, an order-independent fingerprint of the final team-game rows (compared before and after), HCA note (constants, not an input).
- Two passes of four solves each, A1 B1 A2 B2, where A = config mode (`last_seasons`, guarded) and B = `--prior-mode projection`:
  - pass 1 autocommit (as `s2_guard` ran), pass 2 inside one repeatable-read read-only transaction (one snapshot).
  - For A1/B1 (the failed comparison), A1/A2 and B1/B2 (same path twice = noise floor), A2/B2: max |diff| for AdjO, AdjD, tempo, AdjEM and for the prior terms (sum of weights, k, prior off, prior def), the number of teams that differ (`!=`, >1e-9, >1e-6, >1e-3), and the top 5 teams by |dAdjEM| with their terms.
  - Iterations and last `Max AdjEM change` per run.
  - `VERDICT` line per pass.
- The solver's own log lines for A1 and B1 (k schedule, freeze iteration, recency, importance, BPR prior count and coverage, convergence) and a line diff of the two logs (only the `Season guard` line should differ).
- The solver's team-game query run 4 times: same rows? same order? and its `EXPLAIN` (parallel/Gather lines).

## 3. How to read it

| Output | Meaning |
|---|---|
| A1/B1 diff 0, but A1/A2 or B1/B2 diff > 0 | solve not reproducible on this server; the guard is fine |
| A1/B1 diff tiny (<=1e-9) and the same size as A1/A2 | float noise from row order (the solver's main query has no ORDER BY and sums in row order) |
| A1/B1 differ, A1/A2 and B1/B2 exactly 0 | the two paths get different inputs or parameters: look at the log diff and parameter dump |
| row order differs between runs, or the plan has Gather/Parallel | the cause of the noise |
| input fingerprint after != before | data changed while it ran (a writer was active) |
| pass 1 noisy but pass 2 (one snapshot) exact | something wrote or re-planned between solves (autovacuum/autoanalyze after the Stage 2 chain) |
