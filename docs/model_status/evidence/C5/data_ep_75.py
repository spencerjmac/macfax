"""DATA-EP: why does 1st & 10 at yards-to-goal 75 have ~13x its neighbours' plays and an observed next-score value of 0.27?

Read-only DB, no model fits, no CFBD calls. Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C5/data_ep_75.py OUT.json [SAMPLE.txt]
Uses cfb.ep's play rules and next-score labels (CR-4a; unchanged). Writes the breakdown JSON and, with a second path, the
hand-check sample (context windows around 40 sampled plays).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv

load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from django.db import connection  # noqa: E402

from cfb import ep  # noqa: E402
from cfb.models import play_based_games  # noqa: E402

OUT = sys.argv[1]
SAMPLE = sys.argv[2] if len(sys.argv) > 2 else None
R = ep.load_rows(range(2014, 2027))
n = len(R["game"])
VAL = ep.VALUES[R["y"]]
SEC = np.where(np.isin(R["period"], (1, 3)), R["clock"] + 900, R["clock"]).astype(float)

# ── extra columns in the same row order as load_rows: scores, home team, source, text, drive offense ────────
games = list(play_based_games(list(range(2014, 2027))).values_list("id", flat=True))
SQL = """select p.espn_id, p.home_score, p.away_score, g.home_team_id, p.offense_id, d.offense_id, p.source, p.play_text, p.clock, p.period
         from cfb_cfbplay p join cfb_cfbgame g on g.id = p.game_id left join cfb_cfbdrive d on d.id = p.drive_id
         where p.game_id = any(%s) order by p.game_id, p.sequence"""
cols = {k: [] for k in ("espn", "hs", "as", "home", "off", "doff", "src", "text")}
with connection.chunked_cursor() as cur:
    cur.execute(SQL, [games])
    for e, hs, as_, home, off, doff, src, text, _, _ in cur:
        for k, v in zip(cols, (e, hs, as_, home, off, doff, src, text or "")):
            cols[k].append(v)
assert (np.array(cols["espn"]) == R["play_espn"]).all(), "row order differs from load_rows"
HS, AS = np.array(cols["hs"]), np.array(cols["as"])
HOME, OFF_SQL, DOFF = np.array(cols["home"]), np.array(cols["off"]), np.array([-1 if x is None else x for x in cols["doff"]])
SRC, TEXT = np.array(cols["src"], dtype=object), np.array(cols["text"], dtype=object)

# ── drive-opening plays = first EP row of the drive ────────────────────────────────────────────────────
ep_idx = np.flatnonzero(R["is_ep"])
d, g = R["drive"][ep_idx], R["game"][ep_idx]
FIRST = np.zeros(n, bool)
FIRST[ep_idx] = np.r_[True, (d[1:] != d[:-1]) | (g[1:] != g[:-1])]
S1 = R["is_ep"] & (R["down"] == 1) & (R["distance"] == 10)


def prev_substantive(i):
    p = i - 1
    while p >= 0 and R["game"][p] == R["game"][i] and R["play_type"][p] in ("Timeout", "End Period"):
        p -= 1
    return p if (p >= 0 and R["game"][p] == R["game"][i]) else -1


KINDS = {"td": 7, "fg": 3, "safety": 2}


def start_type(i):
    """How the drive that opens with row i started (mutually exclusive)."""
    p = prev_substantive(i)
    if p < 0:
        return "game start (no prior row)"
    t, tx = R["play_type"][p], TEXT[p].lower()
    if t == "Kickoff" or t == "Kickoff Return (Offense)" or "kickoff" in tx[:60] and t in ("Kickoff Return Touchdown",):
        if t == "Kickoff" and R["period"][p] in (1, 3) and R["clock"][p] >= 899:
            return "kickoff: start of half"
        if "touchback" in tx:
            return "kickoff: touchback"
        if "fair catch" in tx:
            return "kickoff: fair catch"
        if t == "Kickoff Return (Offense)" or re.search(r"return|returned", tx):
            return "kickoff: return"
        return "kickoff: other (no result in text)"
    if t in ("Punt", "Punt Return", "Blocked Punt"):
        return "punt"
    if t in ("Field Goal Missed", "Blocked Field Goal", "Missed Field Goal Return"):
        return "missed field goal"
    if R["offense"][p] != R["offense"][i]:
        return "turnover / downs / other change of possession"
    return "same offense as the prior row"


def kickoff_after_score(i):
    """For a drive opened after a Kickoff row: was the kickoff row preceded (substantively) by a scoring row?"""
    p = prev_substantive(i)
    if p < 0 or R["play_type"][p] != "Kickoff":
        return None
    q = prev_substantive(p)
    return bool(q >= 0 and R["kind"][q] != "")


def stats(mask):
    k = np.flatnonzero(mask)
    return {"n": int(len(k)), "mean": float(VAL[k].mean()) if len(k) else None}


# ── 1. gap by season / start type / time left / source ─────────────────────────────────────────────────
rep = {}
y75, y7476 = S1 & (R["ytg"] == 75), S1 & np.isin(R["ytg"], (74, 76))
rep["totals"] = {"ytg75": stats(y75), "ytg75_drive_opening": stats(y75 & FIRST), "ytg75_not_opening": stats(y75 & ~FIRST),
                 "ytg74_76": stats(y7476), "ytg74_76_drive_opening": stats(y7476 & FIRST), "ytg74_76_not_opening": stats(y7476 & ~FIRST),
                 "ytg74": stats(S1 & (R["ytg"] == 74)), "ytg76": stats(S1 & (R["ytg"] == 76))}
rep["by_season"] = {}
for s in range(2014, 2027):
    ms = R["season"] == s
    rep["by_season"][s] = {"ytg75_opening": stats(y75 & FIRST & ms), "ytg74_76_opening": stats(y7476 & FIRST & ms),
                           "ytg75_all": stats(y75 & ms), "ytg74_76_all": stats(y7476 & ms),
                           "plays_ytg73": int((S1 & (R["ytg"] == 73) & ms).sum()), "plays_ytg77": int((S1 & (R["ytg"] == 77) & ms).sum())}

near = np.flatnonzero(S1 & FIRST & (R["ytg"] >= 60) & (R["ytg"] <= 90))
ST = {int(i): start_type(i) for i in near}
STYPE = np.full(n, "", dtype=object)
for i, v in ST.items():
    STYPE[i] = v
rep["by_start_type"] = {}
for t in sorted(set(ST.values())):
    mt = STYPE == t
    rep["by_start_type"][t] = {"ytg75": stats(y75 & FIRST & mt), "ytg74_76": stats(y7476 & FIRST & mt),
                               "ytg60_90_all_yardlines": stats(S1 & FIRST & mt & (R["ytg"] >= 60) & (R["ytg"] <= 90))}
# the same start type at other yard lines: mean next-score by yards to goal, kickoff-touchback vs punt
rep["by_start_type_and_ytg"] = {}
for t in ("kickoff: touchback", "kickoff: start of half", "kickoff: fair catch", "kickoff: return", "punt", "turnover / downs / other change of possession"):
    rep["by_start_type_and_ytg"][t] = {int(y): stats(S1 & FIRST & (STYPE == t) & (R["ytg"] == y)) for y in range(64, 87)}
# touchbacks: after a score vs not
after = {int(i): kickoff_after_score(i) for i in np.flatnonzero(y75 & FIRST & np.isin(STYPE, ("kickoff: touchback", "kickoff: start of half", "kickoff: fair catch", "kickoff: other (no result in text)", "kickoff: return")))}
AFT = np.full(n, "", dtype=object)
for i, v in after.items():
    AFT[i] = "after a scoring row" if v else "not after a scoring row"
rep["kickoff_openers_ytg75_by_after_score"] = {t: {a: stats(y75 & FIRST & (STYPE == t) & (AFT == a)) for a in ("after a scoring row", "not after a scoring row")}
                                               for t in ("kickoff: touchback", "kickoff: start of half", "kickoff: fair catch", "kickoff: other (no result in text)", "kickoff: return")}
# time left in the half (seconds)
edges = [0, 120, 300, 600, 900, 1200, 1500, 1801]
lab = [f"{a}-{b - 1 if b < 1801 else 1800}s" for a, b in zip(edges[:-1], edges[1:])]
bucket = np.digitize(SEC, edges[1:-1])
rep["by_time_left"] = {lab[b]: {"ytg75_opening": stats(y75 & FIRST & (bucket == b)), "ytg74_76_opening": stats(y7476 & FIRST & (bucket == b))} for b in range(len(lab))}
rep["by_time_left_kickoff_touchback_vs_punt"] = {lab[b]: {"touchback75": stats(y75 & FIRST & (bucket == b) & (STYPE == "kickoff: touchback")),
                                                          "punt75": stats(y75 & FIRST & (bucket == b) & (STYPE == "punt")),
                                                          "punt74_76": stats(y7476 & FIRST & (bucket == b) & (STYPE == "punt"))} for b in range(len(lab))}
# stored source
rep["by_source"] = {s: {"ytg75_opening": stats(y75 & FIRST & (SRC == s)), "ytg74_76_opening": stats(y7476 & FIRST & (SRC == s)),
                        "ytg75_touchback": stats(y75 & FIRST & (SRC == s) & (STYPE == "kickoff: touchback")),
                        "ytg74_76_punt": stats(y7476 & FIRST & (SRC == s) & (STYPE == "punt"))} for s in sorted(set(SRC[y75 | y7476]))}
rep["start_type_share_ytg75"] = {t: int((y75 & FIRST & (STYPE == t)).sum()) for t in sorted(set(ST.values()))}
rep["start_type_share_ytg74_76"] = {t: int((y7476 & FIRST & (STYPE == t)).sum()) for t in sorted(set(ST.values()))}
# a start-type-matched gap: weight the 75 means by the 74/76 mix (and vice versa)
mix = {}
for t in rep["start_type_share_ytg74_76"]:
    a, b = rep["by_start_type"][t]["ytg75"], rep["by_start_type"][t]["ytg74_76"]
    mix[t] = (rep["start_type_share_ytg74_76"][t], a["mean"], b["mean"], a["n"])
tot = sum(v[0] for v in mix.values())
rep["standardised"] = {"ytg75_mean_at_ytg74_76_start_mix": sum(v[0] * v[1] for v in mix.values() if v[1] is not None and v[3] >= 30) / sum(v[0] for v in mix.values() if v[1] is not None and v[3] >= 30),
                       "ytg74_76_mean_actual": rep["totals"]["ytg74_76_drive_opening"]["mean"], "ytg75_mean_actual": rep["totals"]["ytg75_drive_opening"]["mean"]}

# ── 3. non-scrimmage rows at the 75 ──────────────────────────────────────────────────────────────────────
allm = (R["down"] == 1) & (R["distance"] == 10) & (R["ytg"] == 75) & (R["period"] >= 1) & (R["period"] <= 4)
rep["rows_at_1_and_10_ytg75"] = {"all_rows_periods_1_4": int(allm.sum()), "ep_rows": int((allm & R["is_ep"]).sum()),
                                 "excluded_by_reason": {k: int((allm & (R["reason"] == k)).sum()) for k in sorted(set(R["reason"][allm]))}}
ep75 = allm & R["is_ep"]
rep["ep_rows_ytg75_by_type"] = {t: {**stats(ep75 & (R["play_type"] == t)), "opening": int((ep75 & (R["play_type"] == t) & FIRST).sum())}
                                for t in pd.Series(R["play_type"][ep75]).value_counts().index[:14]}
PAT = {"kickoff": r"kick\s*off|kickoff", "touchback": r"touchback", "timeout": r"time\s*out|timeout", "end of period/half/game": r"end of (?:the )?(?:1st|2nd|3rd|4th|quarter|half|game|period)|end quarter|end of regulation",
       "kneel/knee": r"kneel|takes? a knee|took a knee", "spike": r"spike", "coin toss": r"coin toss", "no play": r"no play", "penalty word": r"penalty",
       "punt": r"\bpunt", "field goal": r"field goal|\bfg\b", "two-point": r"two[- ]point|2[- ]pt|2pt", "extra point": r"extra point|\bpat\b|kick attempt"}
txt75 = {k: int(sum(bool(re.search(p, TEXT[i], re.I)) for i in np.flatnonzero(ep75))) for k, p in PAT.items()}
rep["ep_rows_ytg75_text_patterns"] = txt75
# the same patterns at 74 and 76 (rates), and typed Penalty share
for y in (74, 76):
    m = S1 & (R["ytg"] == y)
    rep[f"ep_rows_ytg{y}_text_patterns"] = {k: int(sum(bool(re.search(p, TEXT[i], re.I)) for i in np.flatnonzero(m))) for k, p in PAT.items()}
    rep[f"ep_rows_ytg{y}_n"] = int(m.sum())
rep["ep_rows_ytg75_n"] = int(ep75.sum())
# unnamed kneels: rushes for a loss with few seconds left in period 2 or 4, no kneel word
rush_loss = ep75 & np.isin(R["play_type"], ["Rush"]) & (SEC < 120) & np.isin(R["period"], (2, 4))
rep["rush_rows_ytg75_last_120s"] = int(rush_loss.sum())
rep["rush_rows_ytg75_last_120s_with_kneel_word"] = int(sum(bool(re.search(PAT["kneel/knee"], TEXT[i], re.I)) for i in np.flatnonzero(rush_loss)))
# EP rows that look like kickoff-return penalties: typed Penalty, opening, at the 75
pen = ep75 & (R["play_type"] == "Penalty") & FIRST
rep["penalty_rows_opening_ytg75"] = {**stats(pen), "share_of_openers": float(pen.sum() / (ep75 & FIRST).sum())}
penall = S1 & FIRST & (R["play_type"] == "Penalty")
rep["penalty_opening_share_by_ytg"] = {int(y): float((penall & (R["ytg"] == y)).sum() / max((S1 & FIRST & (R["ytg"] == y)).sum(), 1)) for y in (70, 72, 73, 74, 75, 76, 77, 78)}
# duplicate state: an opening Penalty row at 75 followed by the next EP row at the same state in the same drive
nxt_same = 0
pi_ = np.flatnonzero(pen)
for i in pi_:
    j = i + 1
    while j < n and R["game"][j] == R["game"][i] and not R["is_ep"][j]:
        j += 1
    if j < n and R["game"][j] == R["game"][i] and R["drive"][j] == R["drive"][i] and R["down"][j] == 1 and R["distance"][j] == 10 and R["ytg"][j] == 75:
        nxt_same += 1
rep["opening_penalty_rows_followed_by_same_state_row"] = {"penalty_rows": int(len(pi_)), "followed_by_1&10@75_in_same_drive": nxt_same}

# ── 2. automatic checks over all drive-opening plays at 74/75/76 ─────────────────────────────────────────
chk = {}
for y in (74, 75, 76):
    k = np.flatnonzero(S1 & FIRST & (R["ytg"] == y))
    # offense of the play == drive offense; offense == offense column in SQL
    chk[f"ytg{y}"] = {"n": int(len(k)), "play_offense_ne_drive_offense": int((OFF_SQL[k] != DOFF[k]).sum()),
                      "drive_missing": int((DOFF[k] < 0).sum())}
    # after a Kickoff row: the opening offense must be the receiving side (kicking team's row offense != opening offense)
    kk = [(i, prev_substantive(i)) for i in k]
    kk = [(i, p) for i, p in kk if p >= 0 and R["play_type"][p] == "Kickoff"]
    chk[f"ytg{y}"]["after_kickoff_row"] = len(kk)
    chk[f"ytg{y}"]["after_kickoff_same_offense_as_kicker_row"] = int(sum(R["offense"][i] == R["offense"][p] for i, p in kk))
chk["all_rows_ytg75_play_offense_ne_drive_offense"] = int((S1 & (R["ytg"] == 75) & (OFF_SQL != DOFF) & (DOFF >= 0)).sum())
rep["offense_checks"] = chk


def label_from_scores(i):
    """Independent next-score label for EP row i from the running score columns: the first later (or same) row in the
    same half whose (home, away) score differs from the previous row's, excluding try rows and 1-point changes. Returns
    (class_index_from_offense, value) using only the score columns, the game's home team and the row's offense."""
    half = ep.half_of(R["period"][i])
    gm = R["game"][i]
    prev_h, prev_a = (HS[i - 1], AS[i - 1]) if i > 0 and R["game"][i - 1] == gm else (0, 0)
    j = i
    while j < n and R["game"][j] == gm and ep.half_of(R["period"][j]) == half:
        dh, da = HS[j] - prev_h, AS[j] - prev_a
        if (dh or da) and R["play_type"][j] not in ep.TRY_TYPES and max(dh, da) != 1 and min(dh, da) >= 0:
            pts, home_scored = (dh, True) if dh else (da, False)
            kind = "td" if pts in (6, 7, 8) else "fg" if pts == 3 else "safety" if pts == 2 else None
            if kind:
                offense_is_home = R["offense"][i] == HOME[i]
                mine = home_scored == offense_is_home
                return ep.KIND_INDEX[kind] + (0 if mine else 4)
        prev_h, prev_a = HS[j], AS[j]
        j += 1
    return ep.NONE


lab_chk = {}
for y in (74, 75, 76):
    k = np.flatnonzero(S1 & FIRST & (R["ytg"] == y))
    new = np.array([label_from_scores(i) for i in k])
    old = R["y"][k]
    bad = np.flatnonzero(new != old)
    lab_chk[f"ytg{y}"] = {"n": int(len(k)), "label_differs": int(len(bad)), "share": float(len(bad) / len(k)),
                          "examples": [(int(R["play_espn"][k[b]]), int(old[b]), int(new[b])) for b in bad[:5]]}
    # also: value from the score-column label
    lab_chk[f"ytg{y}"]["mean_value_score_columns"] = float(ep.VALUES[new].mean())
rep["label_recheck_from_score_columns"] = lab_chk
# class mix of the next score, 75 vs 74/76 (drive openers), by start type group
cls = lambda mask: {c: float((R["y"][mask] == i).mean()) for i, c in enumerate(ep.CLASSES)}
rep["class_mix"] = {"ytg75_opening": cls(y75 & FIRST), "ytg75_kickoff_touchback": cls(y75 & FIRST & (STYPE == "kickoff: touchback")),
                    "ytg75_punt": cls(y75 & FIRST & (STYPE == "punt")), "ytg74_76_opening": cls(y7476 & FIRST)}
json.dump(rep, open(OUT, "w"), indent=1, default=float)
print(json.dumps({k: rep[k] for k in ("totals", "standardised")}, indent=1, default=float))

# ── 2b. hand-check sample ────────────────────────────────────────────────────────────────────────────────
if SAMPLE:
    rng = np.random.default_rng(20261218)
    picks = []
    for label, lo, hi, yy, cnt in (("A 75 2014-17", 2014, 2017, (75,), 10), ("B 75 2018-22", 2018, 2022, (75,), 10), ("C 75 2023-26", 2023, 2026, (75,), 10),
                                   ("D 74/76 2014-26", 2014, 2026, (74, 76), 10)):
        pool = np.flatnonzero(S1 & FIRST & np.isin(R["ytg"], yy) & (R["season"] >= lo) & (R["season"] <= hi))
        for i in rng.choice(pool, cnt, replace=False):
            picks.append((label, int(i)))
    names = dict(connection.cursor().execute("select id, school from cfb_cfbteam").fetchall() if False else [])
    with connection.cursor() as cur:
        cur.execute("select id, school from cfb_cfbteam")
        names = dict(cur.fetchall())
        cur.execute("select id, home_team_id, away_team_id, season, week from cfb_cfbgame where id = any(%s)", [[int(R["game"][i]) for _, i in picks]])
        ginfo = {r[0]: r[1:] for r in cur.fetchall()}
    lines = []
    for num, (label, i) in enumerate(picks, 1):
        gm = int(R["game"][i])
        ginf = ginfo[gm]
        nm = lambda t: names.get(int(t), str(t))
        lines.append(f"### [{num:02d}] {label} | game {gm} {nm(ginf[0])} (home) v {nm(ginf[1])} | {ginf[2]} wk {ginf[3]} | play {int(R['play_espn'][i])} | src {SRC[i]}")
        lines.append(f"start type: {STYPE[i]}; label (stored): {ep.CLASSES[R['y'][i]]} (value {VAL[i]:+.0f}); label from score columns: {ep.CLASSES[label_from_scores(i)]}")
        lo_ = max(i - 3, 0)
        j = i
        half = ep.half_of(R["period"][i])
        nxt = None
        jj = i
        while jj < n and R["game"][jj] == gm and ep.half_of(R["period"][jj]) == half:
            if R["kind"][jj] != "" and R["score_points"][jj] > 1:
                nxt = jj
                break
            jj += 1
        rows = list(range(lo_, min(i + 3, n))) + ([nxt] if nxt is not None and nxt > i + 2 else [])
        for r in rows:
            if R["game"][r] != gm:
                continue
            mark = ">>" if r == i else "  " if r != nxt else "SC"
            lines.append(f"{mark} p{R['period'][r]} {int(R['clock'][r] // 60):02d}:{int(R['clock'][r] % 60):02d} {R['play_type'][r][:22]:22s} off={nm(R['offense'][r])[:14]:14s} "
                         f"{int(R['down'][r])}&{int(R['distance'][r])}@{int(R['ytg'][r])} drive={int(R['drive'][r])} pts={int(R['score_points'][r])} "
                         f"score={HS[r]}-{AS[r]} | {TEXT[r][:110]}")
        lines.append("")
    open(SAMPLE, "w").write("\n".join(lines))
    print("sample written", SAMPLE)
