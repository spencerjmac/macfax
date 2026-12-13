import sys
from datetime import date, timezone
import numpy as np
import django; django.setup()
from backtesting.walkforward import data as wd, closure as cl
from backtesting.walkforward.solver import solve
from ncaa.models import Game
from ncaa.utils.game_time import tip_off
for y in map(int, sys.argv[1:]):
    ids = wd.production_team_set(y); idx = {t: i for i, t in enumerate(ids)}
    d = wd.load_season(y, ids, played_only=False)
    old = {}
    nmoved = 0
    for gid, gd, st, raw in Game.objects.filter(season_year=y).values_list("id", "game_date", "start_time_utc", "raw_json").iterator():
        t = tip_off(st, raw)
        od = t.astimezone(timezone.utc).date() if t else gd
        nmoved += od != gd
        old[gid] = od.toordinal()
    print(y, "games whose UTC date differs:", nmoved)
    d.date = np.array([old[int(g)] for g in d.game]); d.all_game_dates = np.array([old[int(g)] for g in d.all_game_ids])
    o = np.argsort(d.date, kind="stable")
    for f in ("date","game","team","opp","fga","oreb","tov","fta","pts","opp_pts","opp_fga","opp_poss","minutes","home_away","neutral","game_elev","opp_elev"):
        setattr(d, f, getattr(d, f)[o])
    s = solve(d, date(y, 12, 31), cl.production_inputs(y, ids, cl.stored_metrics_init(y, ids)))
    st = wd.stored_final_ratings(y)
    m = max(max(abs(s.aor[i]-st[t][0]), abs(s.adr[i]-st[t][1]), abs(s.pace[i]-st[t][2])) for i, t in enumerate(ids))
    print(y, "UTC-date solve vs stored:", round(m, 6))
