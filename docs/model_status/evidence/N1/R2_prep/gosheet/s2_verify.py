#!/usr/bin/env python3
"""Model 2.1 Stage 2 verification (read-only). In /opt/macfax: python3 backups/rollout-21/s2_verify.py [BASE_URL]

Checks the live 2027 rankings API after the 2.1 chain: AdjEM = AdjO - AdjD, mean AdjEM ~ 0, the top 25 against
the local dry run (local games through 2026-12-07; prod has later games, so expect most, not all, to match), the
move against the pre-switch (2.0) rankings saved by s2_backup.sh, and the validation API on model 2.1. Exit 1 on a
hard failure."""
import json, sys, time, urllib.request
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://macfax.usu.edu"
PRE = "backups/rollout-21/stage2/rankings_2027_pre.json"
# Local dry run of this stage (2027 chain under 2.1 on the stored 2024-26 finals, local games through 2026-12-07), in order.
DRY_RUN_TOP25 = ("illinois houston duke florida kansas vanderbilt arizona connecticut st-johns iowa-st utah-st "
                 "miami-fl gonzaga auburn ucla texas iowa texas-tech byu virginia michigan nebraska tennessee "
                 "michigan-st louisville").split()


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=90) as r:
        return json.load(r)


def rows(d):
    return d["results"] if isinstance(d, dict) and "results" in d else d


hard = []
now = rows(get(f"/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache={int(time.time())}"))
n = len(now)
ident = max(abs(r["adj_em"] - (r["adj_o"] - r["adj_d"])) for r in now)
mean_em = sum(r["adj_em"] for r in now) / n
top = [r["team_slug"] for r in sorted(now, key=lambda r: -r["adj_em"])[:25]]
overlap = len(set(top) & set(DRY_RUN_TOP25))
print(f"teams {n}; max |AdjEM-(AdjO-AdjD)| {ident:.5f}; mean AdjEM {mean_em:+.3f}")
print(f"top 25 overlap with the local dry run: {overlap}/25; #1 {top[0]}, #2 {top[1]}, #3 {top[2]}")
if ident > 0.001: hard.append("AdjEM != AdjO - AdjD")
if abs(mean_em) > 0.25: hard.append("mean AdjEM is not near 0")
if overlap < 15: hard.append("top-25 overlap with the dry run under 15")
try:
    pre = rows(json.load(open(PRE)))
except FileNotFoundError:
    pre = None
if pre:
    prank = {r["team_slug"]: i + 1 for i, r in enumerate(sorted(pre, key=lambda r: -r["adj_em"]))}
    pem = {r["team_slug"]: r["adj_em"] for r in pre}
    common = [r for r in now if r["team_slug"] in pem]
    mad = sum(abs(r["adj_em"] - pem[r["team_slug"]]) for r in common) / len(common)
    mx = max(abs(r["adj_em"] - pem[r["team_slug"]]) for r in common)
    print(f"vs 2.0 (pre-switch): mean |dAdjEM| {mad:.3f}, max {mx:.3f} (dry run 0.954 / 3.847); top-25 rank before -> now:")
    print("  " + ", ".join(f"{t} {prank.get(t)}->{i + 1}" for i, t in enumerate(top)))
    newest = max(r["computed_at"] for r in now); before = max(r["computed_at"] for r in pre)
    print(f"computed_at newest now {newest} vs before {before}")
    if newest <= before: hard.append("ratings were not recomputed (computed_at unchanged)")
    if mad == 0: hard.append("ratings identical to 2.0")
v = get("/api/validation/summary/?season=2027")
print(f"validation summary: model_version {v['model_version']}, {len(v['summaries'])} summary rows (empty until 2.1 forecasts are scored)")
if v["model_version"] != "2.1": hard.append("validation API not on model 2.1")
if hard:
    print("FAIL: " + "; ".join(hard)); sys.exit(1)
print("S2 VERIFY OK")
