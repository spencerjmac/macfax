"""5.10 FINAL gate (no lasting writes): the committed-candidate code (native constants in
nba/outlook_constants.py), arms legacy (legacy world, as gate.py), final_noagefix (native,
NATIVE_DEV_AGE_OFFSET patched to 0) and final_agefix (native, offset 1). Compared, paired by
team-season, with gate.py's legacy and native_old rows (gate_rows.json).
Based on: 5.10 gate (no lasting writes): backtest_outlook_pipeline's leak-free wins backtest, three arms, pairs
2022->2023 .. 2025->2026, each in a rolled-back transaction, using the backtest command's own methods
(_seed_outlooks, _reconstruct_moves, compute_nba_team_outlooks, _collect, _actual_wins).
  legacy        : the pre-native world. Every regular row's obpr/dbpr/bpr/box_obpr/box_dbpr from the 5.1 snapshot
                  (backups/bpr_lebron_snapshot_20261116.csv), projection_value from the pre-native backup
                  (they agree with the snapshot on all 13,140 rows), raw columns and bpr_model cleared, no
                  NBASeasonRatingScale rows -> the earlier code path with the old constants.
  native_old    : native ratings, scale rows, old constants (diagnostic only).
  native_new    : native ratings, scale rows, the refit constants (constants_new.json) patched into
                  compute_nba_team_outlooks for the run.
Writes gate_rows.json (per team-season projected vs actual wins per arm) and prints the paired comparison."""
import csv, io, json, math
from django.core.management import call_command
from django.db import transaction
from nba.management.commands import compute_nba_team_outlooks as cto
from nba.management.commands.backtest_outlook_pipeline import Command as Backtest
from nba.models import NBAPlayerSeasonStats, NBASeason, NBASeasonRatingScale

R_ = "/home/spencer/Workspace/macfax-runs/t510"
PAIRS = [(2022, 2023), (2023, 2024), (2024, 2025), (2025, 2026)]
OLD_OFFSET = cto.NATIVE_DEV_AGE_OFFSET
old_rows = {(r["season"], r["nba_id"], r["team"]): r for r in json.load(open(f"{R_}/pre_native_regular_rows.json"))}
FIELDS = ["obpr", "dbpr", "bpr", "box_obpr", "box_dbpr", "projection_value", "obpr_raw", "dbpr_raw", "bpr_model"]


def to_legacy_world():
    rows = list(NBAPlayerSeasonStats.objects.filter(season_type="regular").select_related("player", "team", "season"))
    for r in rows:
        o = old_rows.get((r.season.year, r.player.player_id, r.team.abbreviation if r.team else ""))
        for f in ("obpr", "dbpr", "bpr", "box_obpr", "box_dbpr", "projection_value"):
            setattr(r, f, o[f] if o else None)
        r.obpr_raw = r.dbpr_raw = None
        r.bpr_model = None
    NBAPlayerSeasonStats.objects.bulk_update(rows, FIELDS, batch_size=2000)
    NBASeasonRatingScale.objects.all().delete()
    return len(rows)


bt = Backtest()
bt.stdout = io.StringIO()
result = []
for src, tgt in PAIRS:
    source, target = NBASeason.objects.get(year=src), NBASeason.objects.get(year=tgt)
    aw, an = bt._actual_wins(target), bt._actual_net(target)
    for arm in ("legacy", "final_noagefix", "final_agefix"):
        with transaction.atomic():
            if arm == "legacy":
                to_legacy_world()
            cto.NATIVE_DEV_AGE_OFFSET = 0 if arm == "final_noagefix" else OLD_OFFSET
            try:
                bt._seed_outlooks(target)
                bt._reconstruct_moves(source, target)
                call_command("compute_nba_team_outlooks", source_season=src, target_season=tgt,
                             allocator="demand", stdout=io.StringIO(), verbosity=0)
                rows = bt._collect(target, aw, an)
            finally:
                cto.NATIVE_DEV_AGE_OFFSET = OLD_OFFSET
                transaction.set_rollback(True)
        for r in rows:
            if r["act_w"] is not None:
                result.append({"pair": f"{src}->{tgt}", "arm": arm, "team_id": r["team_id"],
                               "proj_w": r["proj_w"], "act_w": r["act_w"]})
        print(f"{src}->{tgt} {arm} done", flush=True)
assert NBASeasonRatingScale.objects.count() == 21, "rollback check"
json.dump(result, open(f"{R_}/gate_final_rows.json", "w"), indent=0)

prev = {}
for r in json.load(open(f"{R_}/gate_rows.json")):
    if r["arm"] in ("legacy", "native_old"):
        prev.setdefault((r["pair"], r["team_id"]), {})[r["arm"] + "_prev"] = (r["proj_w"], r["act_w"])
by = {}
for r in result:
    by.setdefault((r["pair"], r["team_id"]), {})[r["arm"]] = (r["proj_w"], r["act_w"])
for k in by:
    by[k].update(prev.get(k, {}))
keys = sorted(k for k in by if len(by[k]) == 5)
same_legacy = all(by[k]["legacy"] == by[k]["legacy_prev"] for k in keys)
same_nf = all(by[k]["final_noagefix"] == by[k]["native_old_prev"] for k in keys)
print(f"\nteam-seasons {len(keys)}; legacy (new code) == legacy (gate.py): {same_legacy}; "
      f"final_noagefix == native_old: {same_nf}")
err = lambda k, a: abs(by[k][a][0] - by[k][a][1])


def paired(a, b, ks):
    d = [err(k, a) - err(k, b) for k in ks]
    n = len(d); m = sum(d) / n
    return m, math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) / math.sqrt(n), n


ARMS_ = ("legacy", "native_old_prev", "final_noagefix", "final_agefix")
print("\n| Pairs | legacy | native_old | final (no age fix) | final (age fix) | age fix - no fix (SE) | final(age fix) - legacy (SE) | final(age fix) - native_old (SE) |")
print("|---|---|---|---|---|---|---|---|")
for lab, ks in [(p, [k for k in keys if k[0] == p]) for p in [f"{s}->{t}" for s, t in PAIRS]] + [("pooled", keys)]:
    mae = {a: sum(err(k, a) for k in ks) / len(ks) for a in ARMS_}
    a1 = paired("final_agefix", "final_noagefix", ks); a2 = paired("final_agefix", "legacy", ks)
    a3 = paired("final_agefix", "native_old_prev", ks)
    print(f"| {lab} (n={len(ks)}) | {mae['legacy']:.2f} | {mae['native_old_prev']:.2f} | {mae['final_noagefix']:.2f} | "
          f"{mae['final_agefix']:.2f} | {a1[0]:+.3f} ({a1[1]:.3f}) | {a2[0]:+.3f} ({a2[1]:.3f}) | {a3[0]:+.3f} ({a3[1]:.3f}) |")
fix = paired("final_agefix", "final_noagefix", keys)
age_in = not (fix[0] > 1.96 * fix[1])
final = "final_agefix" if age_in else "final_noagefix"
g1 = paired(final, "legacy", keys); g2 = paired(final, "native_old_prev", keys)
print(f"\nage fix: {fix[0]:+.3f} (SE {fix[1]:.3f}) -> {'GOES IN' if age_in else 'OUT (worse beyond noise)'}")
for lab, g in (("vs legacy", g1), ("vs native_old", g2)):
    print(f"GATE {final} {lab}: {g[0]:+.3f} (SE {g[1]:.3f}), z {g[0] / g[1] if g[1] else 0:+.2f} -> "
          f"{'PASS' if g[0] < 1.96 * g[1] or g[0] <= 0 else 'FAIL'}")
