import json
from collections import defaultdict
from ncaa.analytics.player_value import d1_games
from ncaa.analytics.player_value.bpr.constants import MIN_GP_BOX_BPR, MIN_MPG_BOX_BPR
from ncaa.models import Player, PlayerSeasonStats
out = {}
for y in range(2015, 2028):
    rows = d1_games.overlay_d1_box(list(PlayerSeasonStats.objects.filter(season__year=y).values(
        "player_id", "team_id", "gp", "mpg", "off_poss", "def_poss")), year=y, replace_poss=True)
    by = defaultdict(list)
    for r in rows:
        by[r["player_id"]].append(r)
    two = {p: rs for p, rs in by.items() if len(rs) > 1 and any((r["gp"] or 0) >= MIN_GP_BOX_BPR and (r["mpg"] or 0) >= MIN_MPG_BOX_BPR for r in rs)}
    names = dict(Player.objects.filter(pk__in=list(two)).values_list("pk", "display_name"))
    out[y] = [(p, names.get(p), [(r["team_id"], r["gp"], r["mpg"]) for r in rs]) for p, rs in two.items()]
print(json.dumps(out, default=str))
