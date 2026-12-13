"""Walk-forward (out-of-sample) test of NBA team-rating variants. Read-only; all solves in memory.

Run: uv run python manage.py shell < .../followup/walkforward.py   -> games.csv, summary_*.csv
For each season 2005-2026: weekly snapshots starting 21 days after the first game. At snapshot date d the
ratings use only counted regular-season games dated < d; they predict every game in [d, d+7).
The first three weeks of each season are not predicted (same games dropped for every variant).

Variants
  current  services.ratings_engine.iterative_adjust with today's NBA_RATINGS_CONFIG (production)
  A        current, then Adj O and Adj D shifted so their means equal the training games' pts/100
  C        symmetric context + one weight per game + converged (tol 1e-6) from the training pts/100
  C2       C with the HCA/B2B re-derived under C (derive_constants.py), rest 0.4
  C3       C2 with rest = the OLS-extension estimate
Prediction (production path): api.matchup_engine.forecast_game with each variant's Adj O/D and net,
nat_avg_ortg = the variant's mean Adj O, pace = each team's mean possessions in the training games,
site = home. Same params for every variant: hca_points = previous season's mean home margin (2005: the
season's own games before d), sigma = NBA_SIGMA_DEFAULT (12.0), no OLS scale (the stored calibration
rows cover 2016-2026 only and were fit on older ratings).
Also nba_eval_model's own win probability: sigmoid((net_h - net_a + configured HCA) / 10).
"""
import csv, json, math, os, statistics as st
from collections import defaultdict
from datetime import timedelta

from api.matchup_engine import forecast_game
from nba.matchup_engine import NBA_SIGMA_DEFAULT
from nba.models import NBASeason, NBATeamGameStats
from services.ratings_engine import GameRecord, RatingsConfig, iterative_adjust

H = os.path.expanduser('~/Workspace/macfax-runs/nba-centering')
exec(open(f'{H}/centering_diag.py').read().split("seasons_rows, var_rows")[0])  # ctx_of/solve/BASE/CFGS
K = json.load(open(f'{H}/followup/constants.json'))
CUR = CFGS['NEW']
C2 = dict(home_court_adj=K['C_new_constants']['hca'], b2b_penalty=K['C_new_constants']['b2b'], rest_adj_per_day=K['C_new_constants']['rest'])
C3 = dict(home_court_adj=K['C_new_constants_with_rest']['hca'], b2b_penalty=K['C_new_constants_with_rest']['b2b'],
          rest_adj_per_day=K['C_new_constants_with_rest']['rest'])
VARIANTS = ['current', 'A']  # A1 rerun: 'current' is now the re-centring engine


def sigmoid(x):
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def logloss(p, y):
    p = min(max(p, 1e-15), 1 - 1e-15)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def season_rows(season):
    stats = list(NBATeamGameStats.objects.filter(
        game__season=season, game__counts_toward_regular_season=True, poss__isnull=False, poss__gt=0,
    ).select_related('game'))
    by_game = defaultdict(dict)
    for s in stats:
        by_game[s.game_id][s.team_id] = s
    rows = []
    for s in stats:
        opp = next((o for t, o in by_game[s.game_id].items() if t != s.team_id), None)
        if opp is None or s.raw_ortg is None or s.raw_drtg is None or s.pts is None or opp.pts is None:
            continue
        g = s.game
        rows.append(dict(date=g.date, gid=s.game_id, team=s.team_id, opp=opp.team_id, pts=s.pts, opp_pts=opp.pts,
                         rec=GameRecord(team_id=s.team_id, opp_id=opp.team_id, raw_ortg=s.raw_ortg, raw_drtg=s.raw_drtg,
                                        poss=s.poss, is_home=s.is_home,
                                        rest_days=g.rest_days_home if s.is_home else g.rest_days_away,
                                        is_b2b=g.home_b2b if s.is_home else g.away_b2b, counts_toward_ratings=True)))
    return rows


def rate(train, variant):
    recs = [r['rec'] for r in train]; gids = [r['gid'] for r in train]
    pp100 = 100 * sum(r['pts'] for r in train) / sum(r['rec'].poss for r in train)
    if variant in ('current', 'A'):
        res = iterative_adjust(recs, RatingsConfig(**BASE, **CUR))
        sol = {t: (v['adj_off'], v['adj_def']) for t, v in res.items()}
        if variant == 'A':
            mo = st.mean(o for o, _ in sol.values()); md = st.mean(d for _, d in sol.values())
            sol = {t: (o - mo + pp100, d - md + pp100) for t, (o, d) in sol.items()}
        return sol
    cfg = {**BASE, **{'C': CUR, 'C2': C2, 'C3': C3}[variant]}
    sol, *_ = solve(recs, cfg, symmetric=True, iters=3000, tol=1e-6, init=pp100, gids=gids, game_weight=True)
    return sol


out = []
prev_hca = None
for y in range(2005, 2027):
    season = NBASeason.objects.get(year=y)
    rows = season_rows(season)
    home_rows = [r for r in rows if r['rec'].is_home]
    dates = sorted({r['date'] for r in rows})
    d = dates[0] + timedelta(days=21)
    while d <= dates[-1]:
        train = [r for r in rows if r['date'] < d]
        test = [r for r in home_rows if d <= r['date'] < d + timedelta(days=7)]
        if test:
            pace = defaultdict(list)
            for r in train:
                pace[r['team']].append(r['rec'].poss)
            pace = {t: st.mean(v) for t, v in pace.items()}
            hca = prev_hca if prev_hca is not None else st.mean(r['pts'] - r['opp_pts'] for r in train if r['rec'].is_home)
            sols = {v: rate(train, v) for v in VARIANTS}
            for r in test:
                h, a = r['team'], r['opp']
                if any(h not in s or a not in s for s in sols.values()) or h not in pace or a not in pace:
                    continue
                act_m, act_t = r['pts'] - r['opp_pts'], r['pts'] + r['opp_pts']
                rec = dict(season=y, date=str(r['date']), gid=r['gid'], actual_margin=act_m, actual_total=act_t,
                           home_win=int(act_m > 0), hca=round(hca, 3))
                for v, s in sols.items():
                    nat = st.mean(o for o, _ in s.values())
                    fc = forecast_game(adj_o_a=s[h][0], adj_d_a=s[h][1], adj_em_a=s[h][0] - s[h][1], tempo_a=pace[h],
                                       adj_o_b=s[a][0], adj_d_b=s[a][1], adj_em_b=s[a][0] - s[a][1], tempo_b=pace[a],
                                       nat_avg_ortg=nat, hca_points=hca, sigma=NBA_SIGMA_DEFAULT, site='home')
                    spread = (s[h][0] - s[h][1]) - (s[a][0] - s[a][1]) + CUR['home_court_adj']
                    rec[f'{v}_margin'] = fc['margin']; rec[f'{v}_total'] = fc['total']; rec[f'{v}_p'] = fc['prob_a']
                    rec[f'{v}_p_eval'] = round(sigmoid(spread / 10.0), 5)
                out.append(rec)
        d += timedelta(days=7)
    prev_hca = st.mean(r['pts'] - r['opp_pts'] for r in home_rows)
    print(y, 'games predicted', sum(1 for r in out if r['season'] == y), flush=True)

with open(f'{H}/a1/wf_games.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)


def summarise(rs):
    row = {'games': len(rs)}
    for v in VARIANTS:
        row[f'{v}_margin_mae'] = round(st.mean(abs(r[f'{v}_margin'] - r['actual_margin']) for r in rs), 3)
        row[f'{v}_logloss'] = round(st.mean(logloss(r[f'{v}_p'], r['home_win']) for r in rs), 4)
        row[f'{v}_logloss_eval'] = round(st.mean(logloss(r[f'{v}_p_eval'], r['home_win']) for r in rs), 4)
        row[f'{v}_total_bias'] = round(st.mean(r[f'{v}_total'] - r['actual_total'] for r in rs), 2)
        row[f'{v}_total_mae'] = round(st.mean(abs(r[f'{v}_total'] - r['actual_total']) for r in rs), 3)
    return row


by = defaultdict(list)
for r in out:
    by[r['season']].append(r)
rows = [{'season': y, **summarise(rs)} for y, rs in sorted(by.items())] + [{'season': 'all', **summarise(out)}]
with open(f'{H}/a1/wf_summary_by_season.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(json.dumps(rows[-1], indent=1))
