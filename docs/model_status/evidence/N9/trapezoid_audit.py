"""Read-only audit of the NCAA Trapezoid of Excellence against prod Selection Sunday data.

Input: prodapi/<year>.json pulled from https://macfax.usu.edu/api/viz/trapezoid/?season=Y&top=400 (2026-11-27),
seeds from ../landscape-lines/seeds_local.json (local Selection Sunday rows; prod is missing some seeds).
Florida Atlantic 2023 is patched to 'Final Four' (its finish is missing on prod; see landscape-lines notes).

Usage: python3 trapezoid_audit.py  -> prints tables, writes seasons.csv and final_four.csv
"""
import csv, json, os, statistics

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = {(s['year'], s['slug']): s['seed'] for s in json.load(open(os.path.join(HERE, '..', 'landscape-lines', 'seeds_local.json')))}
YEARS = [y for y in range(2005, 2028) if y != 2020]
FIN = ('Champ', 'Runner-Up', 'Final Four')
PACE_PAD, Q_BOT, Q_L, Q_R = 0.75, 0.97, 0.30, 0.75


def load(y):
    d = json.load(open(os.path.join(HERE, 'prodapi', f'{y}.json')))
    if y == 2023:
        for t in d['teams']:
            if t['team_slug'] == 'florida-atlantic':
                t['tournament_finish'] = 'Final Four'
    return d


season_rows, ff_rows = [], []
for y in YEARS:
    d = load(y)
    tz, teams = d['trapezoid'], d['teams']
    tempo = np.array([t['adj_tempo'] for t in teams]); em = np.array([t['adj_em'] for t in teams])
    # recompute which branch the backend took (elite subset vs fallback to all teams)
    y_bot = float(np.quantile(em, Q_BOT))
    elite = tempo[em >= y_bot]
    branch = 'elite'
    if len(elite) < 10:
        branch = 'fallback:<10 elite'
    else:
        xl, xr = elite.min() - PACE_PAD, elite.max() + PACE_PAD
        lb, rb = np.quantile(elite, Q_L), np.quantile(elite, Q_R)
        if not (xl < lb < rb < xr):
            branch = 'fallback:ordering'
    inside = [t for t in teams if t['inside_trapezoid']]
    in_x_band = sum(1 for t in teams if tz['x_left_top'] <= t['adj_tempo'] <= tz['x_right_top'] and t['adj_em'] >= tz['y_bot'])
    above_floor = sum(1 for t in teams if t['adj_em'] >= tz['y_bot'])
    fins = [t for t in teams if t['tournament_finish'] in FIN]
    champ = next((t for t in teams if t['tournament_finish'] == 'Champ'), None)
    row = {
        'season': y, 'n_teams': len(teams), 'snapshot': y != 2027,
        'avg_tempo': d['averages']['avg_tempo'],
        'tempo_p10': round(float(np.percentile(tempo, 10)), 1), 'tempo_p90': round(float(np.percentile(tempo, 90)), 1),
        'y_bot': round(tz['y_bot'], 2), 'y_top': round(tz['y_top'], 2), 'max_em': round(float(em.max()), 2),
        'x_left_top': round(tz['x_left_top'], 2), 'x_left_bot': round(tz['x_left_bot'], 2),
        'x_right_bot': round(tz['x_right_bot'], 2), 'x_right_top': round(tz['x_right_top'], 2),
        'bottom_width': round(tz['x_right_bot'] - tz['x_left_bot'], 2), 'top_width': round(tz['x_right_top'] - tz['x_left_top'], 2),
        'elite_n': int(len(elite)), 'branch': branch,
        'above_floor': above_floor, 'inside': len(inside), 'cut_by_slant': above_floor - len(inside),
        'ff_inside': sum(1 for t in fins if t['inside_trapezoid']), 'ff_n': len(fins),
        'champ': champ['team_name'] if champ else '', 'champ_inside': (champ['inside_trapezoid'] if champ else None),
        'champ_tempo': champ['adj_tempo'] if champ else None, 'champ_em': champ['adj_em'] if champ else None,
        'champ_rank': champ['rank'] if champ else None, 'champ_margin': champ['trapezoid_margin'] if champ else None,
    }
    season_rows.append(row)
    for t in fins:
        ff_rows.append({'season': y, 'finish': t['tournament_finish'], 'team': t['team_name'],
                        'seed': SEEDS.get((y, t['team_slug']), ''), 'rank': t['rank'], 'adj_tempo': t['adj_tempo'],
                        'adj_em': t['adj_em'], 'inside': t['inside_trapezoid'], 'margin': t['trapezoid_margin']})

for name, rows in (('seasons.csv', season_rows), ('final_four.csv', ff_rows)):
    with open(os.path.join(HERE, name), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

hist = [r for r in season_rows if r['season'] != 2027]
ins = [r['inside'] for r in hist]
print(f"seasons {len(hist)}: champions inside {sum(r['champ_inside'] for r in hist)}/{len(hist)}, "
      f"Final Four inside {sum(r['ff_inside'] for r in hist)}/{sum(r['ff_n'] for r in hist)}, "
      f"teams inside median {statistics.median(ins)} ({min(ins)}-{max(ins)})")
hdr = ('season n avgT p10-p90 | y_bot y_top | xLT xLB xRB xRT | botW topW | elite branch | floor inside slantcut | '
       'FF in | champ (tempo, EM, rank, margin)')
print(hdr)
for r in season_rows:
    print(f"{r['season']} {r['n_teams']} {r['avg_tempo']:.1f} {r['tempo_p10']}-{r['tempo_p90']} | {r['y_bot']:.1f} {r['y_top']:.1f} | "
          f"{r['x_left_top']:.1f} {r['x_left_bot']:.1f} {r['x_right_bot']:.1f} {r['x_right_top']:.1f} | {r['bottom_width']:.1f} {r['top_width']:.1f} | "
          f"{r['elite_n']} {r['branch']} | {r['above_floor']} {r['inside']} {r['cut_by_slant']} | {r['ff_inside']}/{r['ff_n']} | "
          f"{r['champ']} {'IN' if r['champ_inside'] else ('OUT' if r['champ_inside'] is not None else '-')} "
          f"({r['champ_tempo']}, {r['champ_em']}, {r['champ_rank']}, {r['champ_margin']})")
print('\nFinal Four teams outside:')
for f in ff_rows:
    if not f['inside']:
        print(f"  {f['season']} {f['finish']:10} {f['team']:18} seed {f['seed']:>2} rank {f['rank']:>3} tempo {f['adj_tempo']:.1f} EM {f['adj_em']:.1f} margin {f['margin']}")
