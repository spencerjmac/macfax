# R-prep diff: ratings after the V chain (DB) against the stored ratings before it (backup CSV) and against the live
# configuration (1.0) recomputed in memory on the same games. Read-only.
# Run: R_BEFORE=<core_teamseasonratings_pre.csv> python manage.py shell -c "exec(open('<this file>').read())"
import csv, io, json, os, statistics
from django.core.management import call_command
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import Season, Team, TeamSeasonRatings
from ncaa.utils.d1 import d1_q

OUT = os.path.expanduser(os.environ.get("R_OUT", "~/Workspace/macfax-runs/rollout-v"))
BEFORE = os.path.expanduser(os.environ.get("R_BEFORE", "~/Workspace/macfax-runs/rollout-v/backup/core_teamseasonratings_pre.csv"))
sid = {s.id: s.year for s in Season.objects.all()}
slug = dict(Team.objects.values_list("id", "slug"))
FL = lambda v: None if v in ("", None) else float(v)   # noqa: E731
before = {}
for r in csv.DictReader(open(BEFORE)):
    key = (sid[int(r["season_id"])], r["is_pre_tournament"] == "t")
    before.setdefault(key, {})[int(r["team_id"])] = {
        "em": FL(r["adj_em"]), "wab": FL(r["wab"]), "sor": FL(r["sor_rank"]), "sos": FL(r["sos_rank"]),
        "finish": r["tournament_finish"], "seed": r["tournament_seed"]}


def ranks(em):
    return {t: i + 1 for i, t in enumerate(sorted(em, key=lambda t: (-em[t], t)))}


def top_moves(old, new, n=25):
    ro, rn = ranks(old), ranks(new)
    to, tn = {t for t, r in ro.items() if r <= n}, {t for t, r in rn.items() if r <= n}
    moves = sorted(((slug[t], ro[t], rn[t]) for t in to | tn), key=lambda x: x[1])
    return {"entered": sorted((slug[t], ro[t], rn[t]) for t in tn - to),
            "left": sorted((slug[t], ro[t], rn[t]) for t in to - tn),
            "max_move_in_old_top": max((abs(rn[t] - ro[t]) for t in to), default=0),
            "mean_abs_move_in_old_top": statistics.fmean(abs(rn[t] - ro[t]) for t in to) if to else 0,
            "number_one": (slug[min(ro, key=ro.get)], slug[min(rn, key=rn.get)]),
            "moves": moves}


def emdiff(old, new):
    common = old.keys() & new.keys()
    d = {t: new[t] - old[t] for t in common}
    w = max(d, key=lambda t: abs(d[t]))
    return {"n": len(common), "mean_abs": statistics.fmean(abs(v) for v in d.values()),
            "mean": statistics.fmean(d.values()), "max_abs": abs(d[w]), "worst": (slug[w], round(d[w], 3))}


res = []
for y in range(2005, 2028):
    season = Season.objects.get(year=y)
    for pre in ((False, True) if y < 2027 else (False,)):
        rows = {t: (em, wab, sor, sos, fin) for t, em, wab, sor, sos, fin in TeamSeasonRatings.all_objects.filter(
            d1_q(season, "team"), season=season, is_pre_tournament=pre).values_list(
            "team_id", "adj_em", "wab", "sor_rank", "sos_rank", "tournament_finish")}
        new = {t: v[0] for t, v in rows.items() if v[0] is not None}
        b = before.get((y, pre), {})
        old = {t: v["em"] for t, v in b.items() if t in new and v["em"] is not None}
        s = Solver()
        call_command(s, season=str(y), no_write=True, pre_tournament=pre, prior_mode="projection", stdout=io.StringIO())
        live = {t: r["aor"] - r["adr"] for t, r in s.solved.items() if t in new}
        row = {"season": y, "pre": pre, "vs_stored": emdiff(old, new), "vs_live": emdiff(live, new),
               "top25_vs_stored": top_moves(old, {t: new[t] for t in old}),
               "top25_vs_live": top_moves(live, {t: new[t] for t in live})}
        # WAB / SOR / SOS against the stored values
        wd = [(rows[t][1] - b[t]["wab"]) for t in rows if t in b and rows[t][1] is not None and b[t]["wab"] is not None]
        sor_old = {t: b[t]["sor"] for t in rows if t in b and b[t]["sor"] is not None}
        sor_new = {t: rows[t][2] for t in rows if rows[t][2] is not None}
        top50o = {t for t, r in sor_old.items() if r <= 50}; top50n = {t for t, r in sor_new.items() if r <= 50}
        champ = [t for t in rows if (rows[t][4] or "") in ("Champion", "Champ", "National Champion")]
        row["wab"] = {"n": len(wd), "mean_abs": statistics.fmean(abs(x) for x in wd) if wd else None,
                      "max_abs": max((abs(x) for x in wd), default=None)}
        row["sor_top50_overlap"] = len(top50o & top50n) if top50o else None
        row["champion"] = [{"team": slug[t], "em_rank_old": ranks(old).get(t), "em_rank_new": ranks(new).get(t),
                            "wab_old": b.get(t, {}).get("wab"), "wab_new": rows[t][1],
                            "sor_old": b.get(t, {}).get("sor"), "sor_new": rows[t][2]} for t in champ]
        res.append(row)
        print(json.dumps({k: row[k] for k in ("season", "pre", "vs_stored", "vs_live")}), flush=True)
json.dump(res, open(os.path.join(OUT, "v_diff.json"), "w"), indent=1)
print("DIFF DONE")
