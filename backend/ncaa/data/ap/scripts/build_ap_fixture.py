"""Build backend/ncaa/data/ap/ap_polls.csv from raw ESPN polls. Run inside manage.py shell with
AP_RAW=<raw dir> AP_OUT=<csv path>. Read-only on the DB (team mapping)."""
import csv, glob, json, os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from ncaa.models import TeamExternalId, Team

ET = ZoneInfo("America/New_York")
espn = {x.external_id: x.team_id for x in TeamExternalId.objects.filter(source="espn")}
slug = dict(Team.objects.values_list("id", "slug"))
rows, unmapped = [], {}
for f in sorted(glob.glob(os.path.join(os.environ["AP_RAW"], "*.json"))):
    d = json.load(open(f))
    p = d["poll"]
    if not p or not p.get("ranks"):
        continue
    y = int(os.path.basename(f)[:4])
    start = datetime.fromisoformat(d["week"]["startDate"].replace("Z", "+00:00")).astimezone(ET).date()
    as_of = start - timedelta(days=(start.weekday() + 1) % 7 or 7)      # the Sunday before the week starts
    entries = [(e, True) for e in p["ranks"]] + [(e, False) for e in sorted(p.get("others", []), key=lambda e: -e["points"])]
    for order, (e, ranked) in enumerate(entries, start=1):
        eid = e["team"]["$ref"].split("/teams/")[1].split("?")[0]
        tid = espn.get(eid)
        if tid is None:
            unmapped[eid] = unmapped.get(eid, 0) + 1
        rows.append({"season": y, "poll_type": d["type"], "poll_week": d["week"]["number"],
                     "poll_label": p.get("occurrence", {}).get("displayValue", ""), "week_start": start.isoformat(),
                     "as_of": as_of.isoformat(), "rank": e["current"] if ranked else "", "order": order,
                     "points": int(e.get("points") or 0), "first_place_votes": int(e.get("firstPlaceVotes") or 0),
                     "record": (e.get("record") or {}).get("summary", ""), "espn_team_id": eid,
                     "team_id": tid or "", "team_slug": slug.get(tid, ""), "source_url": d["source_url"]})
with open(os.environ["AP_OUT"], "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader(); w.writerows(rows)
print("rows", len(rows), "polls", len({(r["season"], r["poll_type"], r["poll_week"]) for r in rows}), "unmapped", unmapped)
