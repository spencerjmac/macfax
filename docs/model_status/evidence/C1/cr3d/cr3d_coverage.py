"""CR-3d step 0: coverage of the context inputs on the eval rows. Read-only DB; CFBD cache only.

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3d/cr3d_coverage.py OUT_DIR
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── baseline chains")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (data only)
from cfb.l1 import ET  # noqa: E402

exec(compile((HERE / "cr3d_features.py").read_text(), str(HERE / "cr3d_features.py"), "exec"))   # noqa: S102
COV = coverage()
# descriptive distributions (FBS-v-FBS)
m = fb
rd = F["rest_home"][m]
desc = {"rest_values_fbs": {str(int(k)): int(v) for k, v in zip(*np.unique(np.nan_to_num(np.concatenate([F["rest_home"][m], F["rest_away"][m]]), nan=-1), return_counts=True))},
        "travel_away_miles_campus_games": {q: float(np.nanpercentile(F["d_away"][m & ~NEUTRAL], q)) for q in (10, 50, 90, 99)},
        "home_dist_campus_games_over_50mi": int((F["d_home"][m & ~NEUTRAL] > 50).sum()),
        "venue_elev_over_1000m_games": int((F["elev_venue"][m] > 1000).sum()),
        "neutral_games": int((m & NEUTRAL).sum()), "requests": cfbd.requests_made}
json.dump({"coverage": COV, "desc": desc}, open(OUT / "cr3d_coverage.json", "w"), indent=1)
for lab in ("fbs_v_fbs", "fbs_v_fcs"):
    print(lab, json.dumps(COV[lab]["all"]))
    print("  min by season", {k: min(v[k] for y, v in COV[lab].items() if y != "all") for k in ("venue_coords", "venue_elev", "campus_coords_both", "campus_elev_both", "rest_both_known", "all_inputs")})
print(json.dumps(desc))
