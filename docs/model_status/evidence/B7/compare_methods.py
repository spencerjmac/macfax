"""Task 5b (read-only): compare drift-free definitions for the NBA Landscape lines.

Methods (a team is "above" a line when its metric <= cutoff; smaller is better):
  gap1  = max net - net                 (0.1 grid, nets as the API rounds them)
  gap3  = mean(top-3 nets) - net        (cutoffs on the 0.1 grid, rounded up, as NCAA landscape_lines does)
  rank  = rank by adj_net (API `rank`)  (integer)
None of these move when every team in a season shifts by the same amount (the centring drift).

Inputs: prodapi/<Y>.json (5a pulls), playoff_series.json (5a). Outputs: compare_methods.csv, compare_summary.md
"""
import csv, json, math, os, statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SEASONS = list(range(2005, 2027))
EARLY, LATE = list(range(2005, 2016)), list(range(2016, 2027))
EPS = 1e-9
METHODS = ['gap1', 'gap3', 'rank']
GRID = {'gap1': [round(i / 10, 1) for i in range(0, 301)],
        'gap3': [round(i / 10, 1) for i in range(-50, 301)],
        'rank': list(range(1, 31))}
series = json.load(open(os.path.join(HERE, 'playoff_series.json')))


def finishes(year):
    won = defaultdict(int); teams = set()
    for r in series[str(year)]['series']:
        teams.update((r['winner'], r['loser'])); won[r['winner']] += 1
    champ = max(won, key=won.get)
    return {t: 'Champion' if t == champ else ['Round 1', 'Conf Semis', 'Conf Finals', 'Runner-Up'][won.get(t, 0)] for t in teams}


rows = []  # one per team-season
for y in SEASONS + [2027]:
    teams = json.load(open(os.path.join(HERE, 'prodapi', f'{y}.json')))['teams']
    nets = sorted((t['net'] for t in teams), reverse=True)
    top1, top3 = nets[0], sum(nets[:3]) / 3
    fin = finishes(y) if y in SEASONS else {}
    for t in teams:
        f = fin.get(t['team_slug'], 'Missed') if y in SEASONS else None
        rows.append({'season': y, 'team': t['team_abbreviation'], 'net': t['net'], 'finish': f,
                     'gap1': round(top1 - t['net'], 1), 'gap3': top3 - t['net'], 'rank': t['rank'],
                     'champ': f == 'Champion', 'cf': f in ('Champion', 'Runner-Up', 'Conf Finals'),
                     'playoff': f not in (None, 'Missed')})

hist = [r for r in rows if r['season'] in SEASONS]
today = [r for r in rows if r['season'] == 2027]


def above(r, m, c):
    return r[m] <= c + EPS


def smallest_catching(m, grp, need):
    """Smallest grid cutoff with at least `need` of grp above."""
    for c in GRID[m]:
        if sum(above(r, m, c) for r in grp) >= need:
            return c


def stats(m, c, yrs=SEASONS):
    rs = [r for r in hist if r['season'] in yrs]
    per = [sum(above(r, m, c) for r in rs if r['season'] == y) for y in yrs]
    ab = [r for r in rs if above(r, m, c)]
    return {'champ_above': sum(r['champ'] for r in ab), 'champ_total': sum(r['champ'] for r in rs),
            'cf_above': sum(r['cf'] for r in ab), 'cf_total': sum(r['cf'] for r in rs),
            'playoff_above': sum(r['playoff'] for r in ab), 'playoff_total': sum(r['playoff'] for r in rs),
            'teams_above_total': len(ab),
            'share_above_cf': round(sum(r['cf'] for r in ab) / len(ab), 3) if ab else '',
            'share_above_playoff': round(sum(r['playoff'] for r in ab) / len(ab), 3) if ab else '',
            'teams_above_median': st.median(per), 'teams_above_min': min(per), 'teams_above_max': max(per)}


def fmt(m, c):
    return f'{c}' if m == 'rank' else f'{c:.1f}'


def who(rs, m):
    return '; '.join(f"{r['season']} {r['team']} {r['finish']} net {r['net']:+.1f} #{r['rank']} "
                     f"{m} {fmt(m, r[m]) if m == 'rank' else round(r[m], 2)}" for r in rs)


out = []
log = []
for m in METHODS:
    champs = [r for r in hist if r['champ']]
    cfs = [r for r in hist if r['cf']]
    # 1. Champion, all 22
    c_ch = smallest_catching(m, champs, len(champs))
    loyo_miss = []
    for y in SEASONS:
        c_y = smallest_catching(m, [r for r in champs if r['season'] != y], len(champs) - 1)
        ch = next(r for r in champs if r['season'] == y)
        if not above(ch, m, c_y):
            loyo_miss.append(f"{y} {ch['team']} ({m} {fmt(m, ch[m]) if m == 'rank' else round(ch[m], 2)} > {fmt(m, c_y)})")
    binding = [r for r in champs if r[m] > c_ch - (1 if m == 'rank' else 0.1) + EPS]
    lines = [('champion', 'all 22 champions', c_ch,
              {'loyo_caught': f'{22 - len(loyo_miss)}/22', 'loyo_missed': '; '.join(loyo_miss),
               'binding': who(binding, m)})]
    # 2. Contender
    for pct in (75, 80, 85, 90):
        need = math.ceil(pct / 100 * len(cfs))
        lines.append((f'contender_{pct}', f'>= {pct}% of {len(cfs)} conf finalists ({need})',
                      smallest_catching(m, cfs, need), {}))
    # 3. Floor
    c_cf95 = smallest_catching(m, cfs, len(cfs) - math.floor(0.05 * len(cfs)))
    c_floor = max(c_ch, c_cf95)
    below = [r for r in cfs if not above(r, m, c_floor)]
    lines.append(('floor', '0 champions and <= 5% of conf finalists below', c_floor, {'below': who(below, m)}))
    # 4. Playoff-caliber: loosest cutoff whose teams-above are >= 90% playoff teams
    ok = [c for c in GRID[m] if (s := stats(m, c))['teams_above_total'] and s['share_above_playoff'] >= 0.90]
    c_po = max(ok)
    dips = [c for c in GRID[m] if c < c_po and stats(m, c)['teams_above_total'] and stats(m, c)['share_above_playoff'] < 0.90]
    lines.append(('playoff_caliber', '>= 90% of teams above made the playoffs (loosest such cutoff)', c_po,
                  {'note': f'precision below 90% at tighter cutoffs: {[fmt(m, c) for c in dips]}' if dips else ''}))
    for name, rule, c, extra in lines:
        s = stats(m, c)
        t27 = [r for r in sorted(today, key=lambda r: r['rank']) if above(r, m, c)]
        out.append({'method': m, 'line': name, 'fit_seasons': '2005-2026', 'rule': rule, 'cutoff': fmt(m, c), **s,
                    'playoff_below': s['playoff_total'] - s['playoff_above'],
                    'n_above_2027': len(t27), 'teams_above_2027': ', '.join(f"{r['team']} {r['net']:+.1f}" for r in t27),
                    'loyo_caught': extra.get('loyo_caught', ''), 'loyo_missed': extra.get('loyo_missed', ''),
                    'binding_or_below': extra.get('binding', extra.get('below', '')), 'note': extra.get('note', '')})
    # 5. Era check
    for era, yrs, other in (('2005-2015', EARLY, LATE), ('2016-2026', LATE, EARLY)):
        ch_e = [r for r in champs if r['season'] in yrs]
        cf_e = [r for r in cfs if r['season'] in yrs]
        era_lines = [('champion', 'all champions in era', smallest_catching(m, ch_e, len(ch_e)))]
        for pct in (75, 80, 85, 90):
            need = math.ceil(pct / 100 * len(cf_e))
            era_lines.append((f'contender_{pct}', f'>= {pct}% of {len(cf_e)} conf finalists ({need})', smallest_catching(m, cf_e, need)))
        for name, rule, c in era_lines:
            s = stats(m, c, yrs); so = stats(m, c, other)
            out.append({'method': m, 'line': name, 'fit_seasons': era, 'rule': rule, 'cutoff': fmt(m, c), **s,
                        'playoff_below': s['playoff_total'] - s['playoff_above'],
                        'note': f"applied to other era: champions {so['champ_above']}/{so['champ_total']}, "
                                f"conf finalists {so['cf_above']}/{so['cf_total']}, "
                                f"teams above median {so['teams_above_median']} ({so['teams_above_min']}-{so['teams_above_max']})"})

fields = list(out[0].keys())
with open(os.path.join(HERE, 'compare_methods.csv'), 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=fields, restval=''); w.writeheader(); w.writerows(out)
for r in out:
    print({k: v for k, v in r.items() if v != ''})
