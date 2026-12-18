"""Derived summary of the prod API captures of the V rollout (stage1/{pre,post,switched}/ from s1_capture.sh).

Usage: python3 prod_rankings_summary.py <capture dir with stage1/> > prod_rankings_summary.json
The raw API bodies (about 1 MB each) stay outside git; this keeps their sha256 and the checks s2_verify.py made.
"""
import hashlib
import json
import sys
from pathlib import Path

REHEARSAL = ("illinois houston duke kansas florida vanderbilt arizona st-johns utah-st connecticut miami-fl iowa-st "
             "texas-tech ucla gonzaga auburn michigan-st texas iowa byu tennessee virginia nebraska texas-am "
             "mississippi").split()   # s2_verify.py: Option A local rehearsal, top 25 by AdjEM
root = Path(sys.argv[1]) / "stage1"
out = {"files": {}, "seasons": {}}
for f in sorted(root.glob("*/*.json")):
    out["files"][str(f.relative_to(root.parent))] = hashlib.sha256(f.read_bytes()).hexdigest()


def summary(path):
    rows = json.loads(path.read_text())["results"]
    by_em = sorted(rows, key=lambda r: -r["adj_em"])
    return {
        "teams": len(rows),
        "mean_adj_em": round(sum(r["adj_em"] for r in rows) / len(rows), 4),
        "mean_adj_o": round(sum(r["adj_o"] for r in rows) / len(rows), 4),
        "mean_adj_d": round(sum(r["adj_d"] for r in rows) / len(rows), 4),
        "max_abs_em_minus_o_minus_d": round(max(abs(r["adj_em"] - (r["adj_o"] - r["adj_d"])) for r in rows), 6),
        "computed_at_max": max(r["computed_at"] for r in rows if r.get("computed_at")),
        "top25": [[i + 1, r["team_slug"], r["adj_em"]] for i, r in enumerate(by_em[:25])],
    }, {r["team_slug"]: i + 1 for i, r in enumerate(by_em)}


for year in (2026, 2027):
    s = {}
    ranks = {}
    for stage in ("pre", "post", "switched"):
        s[stage], ranks[stage] = summary(root / stage / f"rankings_{year}.json")
    if year == 2027:
        top = [t for _, t, _ in s["switched"]["top25"]]
        s["switched_top25_overlap_with_rehearsal"] = len(set(top) & set(REHEARSAL))
        s["switched_top25_not_in_rehearsal"] = sorted(set(top) - set(REHEARSAL))
        s["rehearsal_not_in_switched_top25"] = sorted(set(REHEARSAL) - set(top))
        s["switched_top25_rank_before"] = {t: ranks["pre"][t] for t in top}
        moves = sorted(((abs(ranks["pre"][t] - r), t, ranks["pre"][t], r) for t, r in ranks["switched"].items()),
                       reverse=True)[:10]
        s["largest_rank_moves_pre_to_switched"] = [[t, a, b] for _, t, a, b in moves]
    out["seasons"][str(year)] = s
print(json.dumps(out, indent=1))
