"""CFP-V1: side-by-side of L1 v0 and L1 v1 for the 2026-27 CFP. Read-only DB.

    python ../docs/model_status/evidence/C1/cfpv1/compare.py V0_PROJ_DIR V1_PROJ_DIR OUT.md [V0_MODEL V1_MODEL]
V*_PROJ_DIR hold the bracket.json written by cfb_cfp_project for each model. Prints and writes markdown.
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(os.getcwd()) / ".env")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, os.getcwd())
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402

from cfb.models import CFBTeamRating  # noqa: E402

d0, d1, out = (Path(a).expanduser() for a in sys.argv[1:4])
M0 = sys.argv[4] if len(sys.argv) > 4 else "l1-v0-cfpv1"
M1 = sys.argv[5] if len(sys.argv) > 5 else "l1-v1"
B0, B1 = (json.loads((d / "bracket.json").read_text()) for d in (d0, d1))


def table(model, asof):
    rows = list(CFBTeamRating.objects.filter(model=model, season=2026, as_of=asof, level="fbs").select_related("team"))
    return {r.team.espn_id: r for r in rows}


T0, T1 = table(M0, B0["ratings_as_of"]), table(M1, B1["ratings_as_of"])
assert set(T0) == set(T1) and len(T0) == 138
name = {e: r.team.school for e, r in T0.items()}
r0 = np.array([T0[e].rating for e in T0])
r1 = np.array([T1[e].rating for e in T0])
ids = list(T0)
L = [f"# CFP-V1: L1 v1 vs L1 v0 for the 2026-27 CFP", "",
     f"Ratings as of {B0['ratings_as_of']} (v0: model {M0}; v1: model {M1}); FBS teams {len(ids)}. Campus HFA: v0 {B0['campus_hfa']}, "
     f"v1 {B1['campus_hfa']}. Margins and scores only.", ""]
spearman = float(np.corrcoef(np.argsort(np.argsort(-r0)), np.argsort(np.argsort(-r1)))[0, 1])
L += [f"Rating spread (SD over FBS): v0 {r0.std():.2f}, v1 {r1.std():.2f}. Rank correlation over 138 FBS teams {spearman:.3f}; "
      f"mean |rank change| {np.mean([abs(T0[e].rank - T1[e].rank) for e in ids]):.1f}.", ""]
L += ["## Top 25 (by rank, either model)", "", "| v0 rank | Team | v0 rating | v1 rank | v1 rating | rank Δ (v0 − v1) | CFP seed |", "|---|---|---|---|---|---|---|"]
seed = {t["espn_id"]: t["seed"] for t in B0["teams"]}
shown = sorted([e for e in ids if T0[e].rank <= 25 or T1[e].rank <= 25], key=lambda e: (T1[e].rank, T0[e].rank))
for e in shown:
    a, b = T0[e], T1[e]
    L.append(f"| {a.rank} | {name[e]} | {a.rating:+.1f} | {b.rank} | {b.rating:+.1f} | {a.rank - b.rank:+d} | {seed.get(e, '')} |")
L += ["", "CFP field, seed order:", "", "| Seed | Team | v0 rank | v0 rating | v1 rank | v1 rating | v1 − v0 rating |", "|---|---|---|---|---|---|---|"]
for t in sorted(B0["teams"], key=lambda t: t["seed"]):
    e = t["espn_id"]
    L.append(f"| {t['seed']} | {t['school']} | {T0[e].rank} | {T0[e].rating:+.1f} | {T1[e].rank} | {T1[e].rating:+.1f} | {T1[e].rating - T0[e].rating:+.1f} |")


def gm(B):
    return {g["slot"]: g for g in B["games"]}


G0, G1 = gm(B0), gm(B1)


def line(g):
    h, a = g["home"], g["away"]
    return (f"{g['favorite']} by {g['favorite_by']:.1f}" + (" (lean)" if g["favorite_by"] < 3.0 else ""),
            f"{h['school']} {g['projected_score']['home']}, {a['school']} {g['projected_score']['away']}", g["pick"])


L += ["", "## First round (campus home field)", "",
      "| Game | Site | v0 margin | v0 score | v0 pick | v1 margin | v1 score | v1 pick | Pick differs |", "|---|---|---|---|---|---|---|---|---|"]
diff_first = []
for s in ("R1-1", "R1-2", "R1-3", "R1-4"):
    a, b = G0[s], G1[s]
    la, lb = line(a), line(b)
    d = a["pick"] != b["pick"]
    if d:
        diff_first.append(s)
    L.append(f"| ({a['home']['seed']}) {a['home']['school']} v ({a['away']['seed']}) {a['away']['school']} | {a['site']} | "
             f"{la[0]} | {la[1]} | {la[2]} | {lb[0]} | {lb[1]} | {lb[2]} | {'YES' if d else 'no'} |")
L += ["", "Raw margins (home − away), v0 / v1: " + "; ".join(f"{s} {G0[s]['projected_margin_home']:+.1f} / {G1[s]['projected_margin_home']:+.1f}"
                                                         for s in ("R1-1", "R1-2", "R1-3", "R1-4")), ""]

L += ["## Full MacFax bracket (picks by projected margin; completed games override; later rounds neutral)", "",
      "| Slot | Round | v0 game | v0 margin | v0 pick | v1 game | v1 margin | v1 pick | Differs |", "|---|---|---|---|---|---|---|---|---|"]
diff = []
for s in G0:
    a, b = G0[s], G1[s]
    same_game = {a["home"]["school"], a["away"]["school"]} == {b["home"]["school"], b["away"]["school"]}
    d = a["pick"] != b["pick"] or not same_game
    if d:
        diff.append(s)
    L.append(f"| {s} | {a['round']} | {a['home']['school']} v {a['away']['school']} | {a['favorite']} by {a['favorite_by']:.1f} | {a['pick']} | "
             f"{b['home']['school']} v {b['away']['school']} | {b['favorite']} by {b['favorite_by']:.1f} | {b['pick']} | {'YES' if d else 'no'} |")
L += ["", f"Champion: v0 **{B0['champion_pick']}**, v1 **{B1['champion_pick']}**.", ""]


def path(B, champ):
    return [(g["slot"], f"{g['home']['school']} v {g['away']['school']}", g["pick"], f"{g['projected_score']['home']}-{g['projected_score']['away']}")
            for g in B["games"] if champ in (g["home"]["school"], g["away"]["school"])]


for tag, B in (("v0", B0), ("v1", B1)):
    L += [f"{tag} champion path ({B['champion_pick']}): " + "; ".join(
        f"{s}: {m} ({sc}, {p} advance)" for s, m, p, sc in path(B, B["champion_pick"])), ""]

lean = lambda B: sorted(g["slot"] for g in B["games"] if g["favorite_by"] < 3.0)
L += [f"Differing slots: {', '.join(diff) if diff else 'none'}. First-round picks that differ: {', '.join(diff_first) or 'none'}.",
      f"Lean picks (margin under 3.0): v0 {', '.join(lean(B0)) or 'none'}; v1 {', '.join(lean(B1)) or 'none'}.", ""]
res = {"differing_slots": diff, "first_round_differs": diff_first, "champion_v0": B0["champion_pick"], "champion_v1": B1["champion_pick"],
       "any_change": bool(diff or B0["champion_pick"] != B1["champion_pick"])}
L += [f"Any pick or champion differs: **{res['any_change']}**.", ""]
out.write_text("\n".join(L))
(out.with_suffix(".json")).write_text(json.dumps(res, indent=2))
print("\n".join(L))
