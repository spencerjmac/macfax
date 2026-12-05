"""
Remove the 2026-11-02 Detroit Mercy exhibition from the games (Power 30 Task 10i). Run from backend/:
  python data_fixes/2026-12-03_detroit_mercy_exhibition.py            # rehearsal (rolled back)
  python data_fixes/2026-12-03_detroit_mercy_exhibition.py --apply

NCAA game 6653175 (Wayne St. (MI) 82 at Detroit Mercy 75) is on the NCAA scoreboard as a final, but Detroit Mercy's
schedule lists it as "Wayne State (Exh.)" and their statistics leave it out; ESPN does not list it. Exhibitions are
not stored, so the game and its two TeamGameStats rows are deleted. ingest_gamelogs.EXHIBITION_GAME_IDS keeps it
from coming back.
Guards (any failure aborts): the stored row is that game (date, teams, score), and nothing but the two team rows
hangs off it. Idempotent: with the game absent it changes nothing.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402

from ncaa.models import Game  # noqa: E402

SOURCE_GAME_ID = "6653175"


class Rollback(Exception):
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="commit (default: rehearsal, rolled back)")
    args = ap.parse_args()

    try:
        with transaction.atomic():
            game = (Game.objects.select_related("home_team", "away_team")
                    .filter(source_game_id=SOURCE_GAME_ID).first())
            if game is None:
                print(f"game {SOURCE_GAME_ID} not stored: nothing to do")
                return
            found = (game.source, game.game_date, game.home_team.slug, game.away_team.name,
                     game.home_score, game.away_score)
            expected = ("ncaa", date(2026, 11, 2), "detroit-mercy", "Wayne St. (MI)", 75, 82)
            if found != expected:
                raise SystemExit(f"unexpected row {found}, expected {expected}")
            game_id = game.pk
            _, per_model = game.delete()
            print(f"game id {game_id}: deleted {per_model}")
            if per_model != {"core.Game": 1, "core.TeamGameStats": 2}:
                raise SystemExit("expected exactly 1 game and 2 team rows")
            if not args.apply:
                raise Rollback
    except Rollback:
        print("REHEARSAL: rolled back. Re-run with --apply to commit.")
        return
    print("APPLIED.")


if __name__ == "__main__":
    main()
