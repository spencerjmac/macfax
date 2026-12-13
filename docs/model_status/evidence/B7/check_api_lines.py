"""Check the NBA Landscape API's rank lines: outcome counts and misplaced dots.

Usage: python3 check_api_lines.py <api origin> [out.json]
  e.g. python3 check_api_lines.py https://macfax.usu.edu
Reads /api/viz/nba-landscape/?season=Y for 2005-2027. Outcomes come from playoff_series.json (5a).
A dot is misplaced when its plotted net (o_rate - d_rate, as the chart draws it) is on the other side
of a line from its rank (rank <= N should be above).
"""
import json, os, sys, urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
base = sys.argv[1].rstrip('/')
series = json.load(open(os.path.join(HERE, 'playoff_series.json')))


def finishes(y):
    won = defaultdict(int); teams = set()
    for r in series[str(y)]['series']:
        teams.update((r['winner'], r['loser'])); won[r['winner']] += 1
    ch = max(won, key=won.get)
    return {t: 'Champion' if t == ch else ['Round 1', 'Conf Semis', 'Conf Finals', 'Runner-Up'][won.get(t, 0)] for t in teams}


c = defaultdict(int); misplaced = []; per_season = {}
for y in range(2005, 2028):
    req = urllib.request.Request(f'{base}/api/viz/nba-landscape/?season={y}', headers={'User-Agent': 'macfax-check'})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    L = d['lines']
    per_season[y] = {k: (v['n'], v['net']) for k, v in L.items()}
    assert L['champion']['net'] > L['contender']['net'] > L['playoff']['net'], (y, L)
    f = finishes(y) if y <= 2026 else {}
    for k, v in L.items():
        for t in d['teams']:
            pos = t['o_rate'] - t['d_rate']
            if (pos > v['net']) != (t['rank'] <= v['n']):
                misplaced.append((y, k, t['team_abbreviation'], t['rank'], round(pos, 4), v['net']))
            if y > 2026:
                continue
            fin = f.get(t['team_slug'], 'Missed'); a = t['rank'] <= v['n']
            c[(k, 'above')] += a
            c[(k, 'champ_above')] += a and fin == 'Champion'
            c[(k, 'champ_below')] += (not a) and fin == 'Champion'
            c[(k, 'cf_above')] += a and fin in ('Champion', 'Runner-Up', 'Conf Finals')
            c[(k, 'cf_below')] += (not a) and fin in ('Champion', 'Runner-Up', 'Conf Finals')
            c[(k, 'po_above')] += a and fin != 'Missed'

out = {'base': base, 'lines': per_season, 'misplaced': misplaced,
       'counts': {k: {m: c[(k, m)] for m in ('above', 'champ_above', 'champ_below', 'cf_above', 'cf_below', 'po_above')}
                  for k in ('champion', 'contender', 'playoff')}}
for k, v in out['counts'].items():
    print(f"{k:<10} champions above {v['champ_above']}/22 (below {v['champ_below']}), CF above {v['cf_above']}/88 "
          f"(below {v['cf_below']}), teams above {v['above']} -> made playoffs {v['po_above']} ({v['po_above']/v['above']:.1%})")
print('lines strictly ordered champion > contender > playoff in all 23 seasons')
print(f"misplaced dots 2005-2027: {len(misplaced)}", misplaced[:20])
if len(sys.argv) > 2:
    json.dump(out, open(sys.argv[2], 'w'), indent=1)
