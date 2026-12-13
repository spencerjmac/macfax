"""Task 2b (read-only): compare three ways to place the NCAA Landscape threshold lines.

Input: prodapi/<year>.json, pulled 2026-11-27 from https://macfax.usu.edu/api/viz/landscape/?season=Y&top=400
(the chart's exact rows: D1, games_played>0, Selection Sunday snapshot for 2005-2026, full-season rows for 2027).
Same row rules as landscape_audit.py, but on prod data. Florida Atlantic 2023 patched to 'Final Four'
(missing on prod).

Metrics (lower = better; a team is "above" a line when metric <= cutoff):
  gap1  = AdjEM(#1) - AdjEM
  gap3  = mean AdjEM(top 3) - AdjEM
  rank  = AdjEM rank (1-based position in the D1 list)

Usage: python3 landscape_compare.py   -> writes landscape_lines.csv, prints summary
"""
import csv, json, math, os, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
YEARS = [y for y in range(2005, 2027) if y != 2020]
EXEMPT = {(2011, 'connecticut'), (2014, 'connecticut')}
FINISH = ('Champ', 'Runner-Up', 'Final Four')
METHODS = ['gap1', 'gap3', 'rank']


def load(year):
    d = json.load(open(os.path.join(HERE, 'prodapi', f'{year}.json')))
    teams = sorted(d['teams'], key=lambda t: -t['net'])
    if year == 2023:
        for t in teams:
            if t['team_slug'] == 'florida-atlantic':
                t['tournament_finish'] = 'Final Four'
    top1 = teams[0]['net']
    top3 = statistics.mean(t['net'] for t in teams[:3])
    for i, t in enumerate(teams):
        t['gap1'] = round(top1 - t['net'], 1)
        t['gap3'] = round(top3 - t['net'], 4)
        t['rank'] = i + 1
    return teams


DATA = {y: load(y) for y in YEARS}
NOW = load(2027)

champs = {y: next(t for t in DATA[y] if t['tournament_finish'] == 'Champ') for y in YEARS}
ff = [(y, t) for y in YEARS for t in DATA[y] if t['tournament_finish'] in FINISH]
assert len(champs) == 21 and len(ff) == 84, (len(champs), len(ff))


def ceil_cut(m, v):
    """Report a gap cutoff on the 0.1 grid without losing a team at the boundary."""
    return v if m == 'rank' else math.ceil(v * 10 - 1e-9) / 10


def above(teams, m, c):
    return sum(1 for t in teams if t[m] <= c + 1e-9)


def per_season(m, c, years=YEARS):
    return {y: above(DATA[y], m, c) for y in years}


def nonexempt_champs(years):
    return [(y, champs[y]) for y in years if (y, champs[y]['team_slug']) not in EXEMPT]


rows = []


def add(m, line, c, note=''):
    c = ceil_cut(m, c)
    ps = per_season(m, c)
    vals = list(ps.values())
    ch = sum(1 for y in YEARS if champs[y][m] <= c + 1e-9)
    f = sum(1 for _, t in ff if t[m] <= c + 1e-9)
    r = {'method': m, 'line': line, 'cutoff': c,
         'champs_caught': ch, 'champs_of': 21, 'ff_caught': f, 'ff_of': 84, 'ff_pct': round(100 * f / 84, 1),
         'teams_above_median': statistics.median(vals), 'teams_above_min': min(vals), 'teams_above_max': max(vals),
         'teams_above_2027': above(NOW, m, c), 'note': note}
    r.update({f'y{y}': ps[y] for y in YEARS})
    rows.append(r)
    return r


loyo = {}
for m in METHODS:
    # 1. Title: smallest cutoff catching every champion except the UConn exemptions
    title = max(t[m] for _, t in nonexempt_champs(YEARS))
    # LOYO over the 19 non-exempt seasons: fit on the other 20 seasons, test the held-out champion
    misses = []
    for y, t in nonexempt_champs(YEARS):
        cut = ceil_cut(m, max(c[m] for yy, c in nonexempt_champs([x for x in YEARS if x != y])))
        if t[m] > cut + 1e-9:
            misses.append(f"{y} {t['team_name']} ({t[m]:g} > {cut:g})")
    loyo[m] = misses
    add(m, 'title_all', title, f"LOYO caught {19 - len(misses)}/19" + (f"; missed: {'; '.join(misses)}" if misses else ''))
    # 2. Title fit on 2021-2026 only (no exemption needed: no UConn 2011/2014 in range)
    recent = [y for y in YEARS if y >= 2021]
    add(m, 'title_2021_2026', max(champs[y][m] for y in recent), 'fit on 2021-2026 champions only')
    # 3. Final Four coverage cutoffs
    fv = sorted(t[m] for _, t in ff)
    for p in (75, 80, 85, 90):
        k = math.ceil(p / 100 * 84)
        add(m, f'ff_{p}', fv[k - 1], f'>= {k}/84 Final Four teams')
    # 4. Floor: 0 champions and at most 5% of Final Four teams (<= 4 of 84) below
    allowed_below = math.floor(0.05 * 84)
    floor = max(max(champs[y][m] for y in YEARS), fv[84 - allowed_below - 1])
    add(m, 'floor', floor, f'0 champions and <= {allowed_below}/84 Final Four teams below')

out = os.path.join(HERE, 'landscape_lines.csv')
with open(out, 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

print(f'wrote {out} ({len(rows)} rows)')
hdr = f"{'method':6} {'line':16} {'cutoff':>7} {'champs':>7} {'FF':>9} {'above med (min-max)':>20} {'2027':>5}  note"
print(hdr)
for r in rows:
    print(f"{r['method']:6} {r['line']:16} {r['cutoff']:>7g} {r['champs_caught']:>4}/21 {r['ff_caught']:>3}/84 "
          f"{r['ff_pct']:>4}% {r['teams_above_median']:>8g} ({r['teams_above_min']}-{r['teams_above_max']}){'':>6}"
          f"{r['teams_above_2027']:>5}  {r['note']}")
print('\nchampion metrics:')
for y in YEARS:
    t = champs[y]
    print(f"  {y} {t['team_name']:14} gap1 {t['gap1']:5.1f}  gap3 {t['gap3']:6.2f}  rank {t['rank']}")
print(f"\n2027 top 5: {[(t['team_name'], t['net']) for t in NOW[:5]]}")


# ---------------------------------------------------------------------------
# Task 2b.2 (--era): Final Four line by era, gap-to-top-3-average (gap3) only.
# Seeds come from seeds_local.json (local DB Selection Sunday rows): prod's landscape/trapezoid APIs
# do not expose seeds, and several prod snapshots are missing seeds (2a). Seeds don't change on recompute.
# ---------------------------------------------------------------------------
import sys

if '--era' in sys.argv:
    seeds = {(s['year'], s['slug']): s['seed'] for s in json.load(open(os.path.join(HERE, 'seeds_local.json')))}
    M = 'gap3'
    ERAS = {'2021-2026': [y for y in YEARS if y >= 2021], '2005-2019': [y for y in YEARS if y <= 2019], 'all': YEARS}

    print('\n== 2b.2 Final Four teams 2021-2026 (gap3 = top-3 avg AdjEM - AdjEM) ==')
    print(f"{'season':6} {'finish':10} {'team':16} {'seed':>4} {'rank':>4} {'gap3':>6}")
    for y, t in sorted(((y, t) for y, t in ff if y >= 2021), key=lambda z: (z[0], z[1][M])):
        print(f"{y:<6} {t['tournament_finish']:10} {t['team_name']:16} {seeds.get((y, t['team_slug']), '?'):>4} {t['rank']:>4} {t[M]:>6.2f}")

    era_rows = []
    for fit, years in ERAS.items():
        fit_ff = sorted(t[M] for y, t in ff if y in years)
        n = len(fit_ff)
        other = [y for y in YEARS if y not in years]
        for p in (70, 75, 80):
            k = math.ceil(p / 100 * n)
            c = ceil_cut(M, fit_ff[k - 1])
            ps = per_season(M, c, years)
            vals = list(ps.values())
            ff_in = sum(1 for y, t in ff if y in years and t[M] <= c + 1e-9)
            n_above = sum(vals)
            r = {'fit': fit, 'target_pct': p, 'cutoff': c, 'ff_caught': ff_in, 'ff_of': n,
                 'ff_pct': round(100 * ff_in / n, 1),
                 'teams_above_median': statistics.median(vals), 'teams_above_min': min(vals), 'teams_above_max': max(vals),
                 'teams_above_total': n_above, 'ff_share_of_above_pct': round(100 * ff_in / n_above, 1),
                 'teams_above_2027': above(NOW, M, c)}
            if other:
                o_ff = [t for y, t in ff if y in other]
                o_in = sum(1 for t in o_ff if t[M] <= c + 1e-9)
                o_vals = list(per_season(M, c, other).values())
                r.update({'other_era_ff_caught': f'{o_in}/{len(o_ff)}', 'other_era_ff_pct': round(100 * o_in / len(o_ff), 1),
                          'other_era_above_median': statistics.median(o_vals),
                          'other_era_ff_share_of_above_pct': round(100 * o_in / sum(o_vals), 1)})
            else:
                r.update({'other_era_ff_caught': '', 'other_era_ff_pct': '', 'other_era_above_median': '',
                          'other_era_ff_share_of_above_pct': ''})
            era_rows.append(r)

    out2 = os.path.join(HERE, 'landscape_ff_era.csv')
    with open(out2, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(era_rows[0].keys()))
        w.writeheader()
        w.writerows(era_rows)
    print(f'\nwrote {out2} ({len(era_rows)} rows)')
    print(f"{'fit':10} {'pct':>3} {'cutoff':>6} {'FF caught':>10} {'above med (min-max)':>20} {'FF share':>8} {'2027':>5} | other era: FF caught, above med, FF share")
    for r in era_rows:
        oth = (f"{r['other_era_ff_caught']} ({r['other_era_ff_pct']}%), {r['other_era_above_median']:g}, {r['other_era_ff_share_of_above_pct']}%"
               if r['other_era_ff_caught'] else '-')
        print(f"{r['fit']:10} {r['target_pct']:>3} {r['cutoff']:>6g} {r['ff_caught']:>3}/{r['ff_of']:<2} {r['ff_pct']:>4}% "
              f"{r['teams_above_median']:>7g} ({r['teams_above_min']}-{r['teams_above_max']}){'':>7} {r['ff_share_of_above_pct']:>6}% {r['teams_above_2027']:>5} | {oth}")
