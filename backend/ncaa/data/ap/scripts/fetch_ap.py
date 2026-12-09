"""Fetch every AP Top 25 poll (regular season weeks + postseason week 1) for seasons given, raw JSON per poll.
Run: python3 -I fetch_ap.py <raw_dir> 2012 2026"""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path

BASE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons"
out = Path(sys.argv[1]); y0, y1 = int(sys.argv[2]), int(sys.argv[3])


def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + attempt * 3)
        except Exception:
            time.sleep(2 + attempt * 3)
    raise RuntimeError(url)


for y in range(y0, y1 + 1):
    for typ in (2, 3):
        weeks = get(f"{BASE}/{y}/types/{typ}/weeks?limit=60")
        if not weeks:
            continue
        for item in weeks["items"]:
            wurl = item["$ref"].split("?")[0]
            wk = get(wurl)
            n = wk["number"]
            dest = out / f"{y}_t{typ}_w{n:02d}.json"
            if dest.exists():
                continue
            poll = get(f"{wurl}/rankings/1")
            rec = {"source_url": f"{wurl}/rankings/1", "week": {k: wk.get(k) for k in ("number", "startDate", "endDate", "text")},
                   "type": typ, "poll": poll}
            dest.write_text(json.dumps(rec))
            print(y, typ, n, wk.get("startDate"), "none" if poll is None else f"{len(poll.get('ranks', []))}+{len(poll.get('others', []))}", flush=True)
            time.sleep(0.3)
