"""N1 P2b: the bar with the revised line 2 (docs/model_status/prereg/N1_P2b_recency.md)."""

from __future__ import annotations

from backtesting.p2a0 import bars as p2b


def bar(t: dict) -> dict:
    r = p2b.bar(t)
    old = r["2"]
    worse2, worse1 = [], []
    for kind, rows in (("month", t["month"]), ("games", t["gp"])):
        for row in rows:
            c = row.get("vs_base_mae")
            if not c:
                continue
            item = {"bucket": f"{kind} {row.get('month', row.get('bin'))}", "d_mae": c["delta"], "se": c["se"]}
            if c["delta"] > 2 * c["se"]:
                worse2.append(item)
            if c["delta"] > c["se"]:
                worse1.append(item)
    r["2_old"] = old
    r["2"] = {"worse_by_more_than_2se": worse2, "worse_by_more_than_1se": worse1,
              "pass": not worse2 and len(worse1) <= 1}
    r["all"] = all(r[k]["pass"] for k in "123")
    return r
