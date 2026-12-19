"""DATA-EP: (a) unnamed kneels at 1st & 10 / ytg 75; (b) the kickoff-started openers whose kickoff text names no result.
Run from backend/: python ../docs/model_status/evidence/C5/data_ep_75_rows.py OUT.json"""
import json, os, re, sys
sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv
load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
import numpy as np
from django.db import connection
from cfb import ep

R = ep.load_rows(range(2014, 2027))
n = len(R["game"])
VAL = ep.VALUES[R["y"]]
with connection.cursor() as cur:
    cur.execute("select espn_id, play_text, source from cfb_cfbplay where game_id = any(%s)",
                [list(set(int(x) for x in R["game"]))])
    T = {r[0]: (r[1] or "", r[2]) for r in cur.fetchall()}
S1 = R["is_ep"] & (R["down"] == 1) & (R["distance"] == 10)
out = {}
# (a) unnamed kneels: Rush, last 60 s of period 2 or 4, gain <= 0 by text, no kneel word. Rate at 75 vs 74/76 vs all 1st&10.
SEC = R["clock"]
def gain(t):
    m = re.search(r"for (\d+) y(?:ar)?ds?", t)
    if m: return int(m.group(1))
    if re.search(r"loss of (\d+)", t): return -int(re.search(r"loss of (\d+)", t).group(1))
    if "no gain" in t: return 0
    return None
def kneelish(i):
    t = T[int(R["play_espn"][i])][0].lower()
    g = gain(t)
    return R["play_type"][i] == "Rush" and np.isin(R["period"][i], (2, 4)) and SEC[i] <= 60 and g is not None and g <= 0
for name, mask in (("ytg75", S1 & (R["ytg"] == 75)), ("ytg74_76", S1 & np.isin(R["ytg"], (74, 76))), ("ytg_60_90_not_75_74_76", S1 & (R["ytg"] >= 60) & (R["ytg"] <= 90) & ~np.isin(R["ytg"], (74, 75, 76)))):
    k = np.flatnonzero(mask)
    kn = [i for i in k if kneelish(i)]
    out[f"unnamed_kneel_like_{name}"] = {"rows": int(len(k)), "rush_last_60s_gain_le_0": len(kn), "share": len(kn) / len(k),
                                        "mean_value": float(VAL[kn].mean()) if kn else None}
# (b) openers at 75 after a Kickoff row whose text has no 'touchback', 'fair catch', 'return'
cand = np.flatnonzero(S1 & (R["ytg"] == 75))
firsts = {}
epi = np.flatnonzero(R["is_ep"]); dd, gg = R["drive"][epi], R["game"][epi]
first = np.zeros(n, bool); first[epi] = np.r_[True, (dd[1:] != dd[:-1]) | (gg[1:] != gg[:-1])]
samp, srcs, kinds = [], {}, {}
for i in cand:
    if not first[i]: continue
    p = i - 1
    while p >= 0 and R["game"][p] == R["game"][i] and R["play_type"][p] in ("Timeout", "End Period"): p -= 1
    if p < 0 or R["play_type"][p] != "Kickoff" or R["game"][p] != R["game"][i]: continue
    tx, src = T[int(R["play_espn"][p])]
    low = tx.lower()
    if re.search(r"touchback|fair catch|return", low) or (R["period"][p] in (1, 3) and R["clock"][p] >= 899): continue
    srcs[src] = srcs.get(src, 0) + 1
    m = re.search(r"kickoff (?:for|of)? ?(\d+) y", low)
    key = "kickoff for 65 yds (no result word)" if re.search(r"\b65 y", low) else "other length"
    kinds[key] = kinds.get(key, 0) + 1
    if len(samp) < 8 and np.random.default_rng(len(samp) + int(i)).random() < 0.003: samp.append(tx[:120])
out["kickoff_no_result_word"] = {"n": sum(srcs.values()), "by_source": srcs, "by_length": kinds, "sample_texts": samp}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps(out, indent=1))
