"""CR-3d context features (venue / campus coordinates and elevation, rest days) for the CR-2a harness's eval rows.

Exec'd by cr3d_run.py after the CR-2a harness head (needs: seasons, SBY, SEASONS, ALLY, Z, g26, N, season, fb, phase).
Read-only DB. Campus = the team's current home venue (CFBTeam.home_venue); venue = the game's venue (CFBGame.venue).
Elevation in metres as CFBD reports it. Rest days = Eastern-date days since the team's previous completed game of the same
season (all games with at least one FBS team; FCS teams' games against FCS opponents are not in the data).
"""
import math

from cfb.models import CFBGame, CFBTeam

R_EARTH_MI = 3958.8


def hav(a, b):
    if a is None or b is None:
        return np.nan
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH_MI * math.asin(math.sqrt(h))


CAMPUS = {}
for t in CFBTeam.objects.select_related("home_venue").all():
    v = t.home_venue
    CAMPUS[t.espn_id] = (None if v is None or v.latitude is None or v.longitude is None else (v.latitude, v.longitude),
                         None if v is None or v.elevation is None else float(v.elevation))
VENUE = {}
for g in CFBGame.objects.select_related("venue").filter(season__gte=2014).only("espn_id", "venue__latitude", "venue__longitude", "venue__elevation", "venue__dome"):
    v = g.venue
    VENUE[g.espn_id] = (None if v is None or v.latitude is None or v.longitude is None else (v.latitude, v.longitude),
                        None if v is None or v.elevation is None else float(v.elevation), None if v is None else v.dome)

# eval games in harness order
EG = []
for y in SEASONS:
    s = SBY[y]
    EG += [s.games[r] for r in s.eval_rows]
EG += list(g26)
assert len(EG) == N
gid = np.array([int(g["espn_id"]) for g in EG])
assert (gid[:len(Z["game"])] == Z["game"]).all()

# rest days: per season, per team, sorted Eastern dates of all completed games in the season's data
DAY = {}
for y in ALLY:
    s = SBY[y]
    for i in range(len(s.day)):
        for tt in (s.team_ids[s.home[i]], s.team_ids[s.away[i]]):
            DAY.setdefault((y, tt), []).append(int(s.day[i]))
for k in DAY:
    DAY[k] = sorted(set(DAY[k]))


def rest(y, t, d):
    ds = DAY.get((y, t), [])
    prev = [x for x in ds if x < d]
    return (d - prev[-1]) if prev else np.nan       # nan = first game of the season (in the data)


F = {k: np.full(N, np.nan) for k in ("d_home", "d_away", "elev_venue", "elev_home", "elev_away", "rest_home", "rest_away")}
F["dome"] = np.zeros(N, bool)
for i, g in enumerate(EG):
    vll, vel, dome = VENUE.get(int(g["espn_id"]), (None, None, None))
    hll, hel = CAMPUS.get(g["home_id"], (None, None))
    all_, ael = CAMPUS.get(g["away_id"], (None, None))
    F["d_home"][i], F["d_away"][i] = hav(hll, vll), hav(all_, vll)
    F["elev_venue"][i] = np.nan if vel is None else vel
    F["elev_home"][i] = np.nan if hel is None else hel
    F["elev_away"][i] = np.nan if ael is None else ael
    F["dome"][i] = bool(dome)
    d = g["start_date"].astimezone(ET).date().toordinal()
    F["rest_home"][i] = rest(season[i], g["home_id"], d)
    F["rest_away"][i] = rest(season[i], g["away_id"], d)
H_FCS = np.array([g["home_level"] != "fbs" for g in EG])
A_FCS = np.array([g["away_level"] != "fbs" for g in EG])
NEUTRAL = np.array([bool(g["is_neutral"]) for g in EG])


def coverage():
    out = {}
    for lab, mk in (("fbs_v_fbs", fb), ("fbs_v_fcs", ~fb)):
        r = {}
        for y in ALLY + ["all"]:
            m = mk & ((season == y) if y != "all" else np.ones(N, bool))
            n = int(m.sum())
            ok_v = ~np.isnan(F["d_home"]) | ~np.isnan(F["d_away"])
            venue_ll = np.array([VENUE.get(int(x), (None,))[0] is not None for x in gid])
            r[str(y)] = {"n": n,
                         "venue_coords": float(venue_ll[m].mean()),
                         "venue_elev": float((~np.isnan(F["elev_venue"]))[m].mean()),
                         "campus_coords_both": float((~np.isnan(F["d_home"]) & ~np.isnan(F["d_away"]))[m].mean()),
                         "campus_elev_both": float((~np.isnan(F["elev_home"]) & ~np.isnan(F["elev_away"]))[m].mean()),
                         "travel_both": float((~np.isnan(F["d_home"]) & ~np.isnan(F["d_away"]))[m].mean()),
                         "altitude_inputs": float((~np.isnan(F["elev_venue"]) & ~np.isnan(F["elev_home"]) & ~np.isnan(F["elev_away"]))[m].mean()),
                         "kickoff_date": 1.0,
                         "rest_both_known": float((~np.isnan(F["rest_home"]) & ~np.isnan(F["rest_away"]))[m].mean()),
                         "first_game_either": float((np.isnan(F["rest_home"]) | np.isnan(F["rest_away"]))[m].mean()),
                         "all_inputs": float((venue_ll & ~np.isnan(F["elev_venue"]) & ~np.isnan(F["d_home"]) & ~np.isnan(F["d_away"])
                                              & ~np.isnan(F["elev_home"]) & ~np.isnan(F["elev_away"]))[m].mean())}
        out[lab] = r
    return out
