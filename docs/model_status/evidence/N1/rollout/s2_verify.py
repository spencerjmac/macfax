#!/usr/bin/env python3
"""Stage 2 verification (read-only). In /opt/macfax: python3 backups/rollout-v/s2_verify.py [BASE_URL]

Checks the live 2027 rankings API after the V chain: AdjEM = AdjO - AdjD, mean AdjEM ~ 0, the top 25 against the
local dry run (local games through 2026-12-06; prod has later games, so expect most, not all, to match), and
the move against the pre-switch rankings saved by s2_backup.sh. Exit 1 on a hard failure."""
import json, sys, time, urllib.request
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://macfax.usu.edu"
PRE = "backups/rollout-v/stage2/rankings_2027_pre.json"
# Local rehearsal of exactly this stage (2027-only chain on the stored 2024-26 finals, local games through 2026-12-06), in order.
DRY_RUN_TOP25 = ("illinois houston duke kansas florida vanderbilt arizona st-johns utah-st connecticut miami-fl iowa-st "
                 "texas-tech ucla gonzaga auburn michigan-st texas iowa byu tennessee virginia nebraska texas-am mississippi").split()

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=90) as r:
        return json.load(r)

def rows(d):
    return d["results"] if isinstance(d, dict) and "results" in d else d

hard = []
# rankings are cached for 5 minutes; a fresh query parameter gives a new cache key, so this is the live body
now = rows(get(f"/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache={int(time.time())}"))
n = len(now)
ident = max(abs(r["adj_em"] - (r["adj_o"] - r["adj_d"])) for r in now)
mean_em = sum(r["adj_em"] for r in now) / n
mean_o = sum(r["adj_o"] for r in now) / n
mean_d = sum(r["adj_d"] for r in now) / n
top = [r["team_slug"] for r in sorted(now, key=lambda r: -r["adj_em"])[:25]]
overlap = len(set(top) & set(DRY_RUN_TOP25))
print(f"teams {n}; max |AdjEM-(AdjO-AdjD)| {ident:.5f}; mean AdjEM {mean_em:+.3f} (O {mean_o:.2f}, D {mean_d:.2f})")
print(f"top 25 overlap with the local rehearsal: {overlap}/25; #1 {top[0]}, #2 {top[1]}, #3 {top[2]}")
if ident > 0.001: hard.append("AdjEM != AdjO - AdjD")
if abs(mean_em) > 0.25: hard.append("mean AdjEM is not near 0")
if overlap < 15: hard.append("top-25 overlap with the rehearsal under 15")
try:
    pre = rows(json.load(open(PRE)))
except FileNotFoundError:
    pre = None
if pre:
    prank = {r["team_slug"]: i + 1 for i, r in enumerate(sorted(pre, key=lambda r: -r["adj_em"]))}
    pmean = sum(r["adj_em"] for r in pre) / len(pre)
    moved = [(t, prank.get(t), i + 1) for i, t in enumerate(top)]
    print(f"pre-switch mean AdjEM {pmean:+.3f}; top-25 teams with rank before -> now:")
    print("  " + ", ".join(f"{t} {b}->{a}" for t, b, a in moved))
    newest = max(r["computed_at"] for r in now); oldest_pre = max(r["computed_at"] for r in pre)
    print(f"computed_at newest now {newest} vs before {oldest_pre}")
    if newest <= oldest_pre: hard.append("ratings were not recomputed (computed_at unchanged)")
v = get("/api/validation/summary/?season=2027")
print(f"validation summary: model_version {v['model_version']}, {len(v['summaries'])} summary rows (empty until 2.0 forecasts are scored)")
if v["model_version"] != "2.0": hard.append("validation API not on model 2.0")
if hard:
    print("FAIL: " + "; ".join(hard)); sys.exit(1)
print("S2 VERIFY OK")
