"""
Fold duplicate NCAA players (a second ESPN athlete id for the same person) into the player with the box rows.

    python manage.py merge_ncaa_players --pair DUP:KEEPER [--pair ...] [--apply] [--expect N]
    python manage.py merge_ncaa_players --pairs-file pairs.json [--apply] [--expect N]   # [{"dup": .., "keeper": ..}]

Rehearses (rolls back) unless --apply. Per pair, in one transaction:
- refuses when the normalized names differ (ncaa.utils.player_ids.normalize_name) or both players have a box
  row in the same game;
- the duplicate's ESPN id (and any aliases it had) become PlayerEspnAlias rows of the keeper, so the box and
  play-by-play syncs resolve it to the keeper from now on;
- every row that points at the duplicate (box rows, stints, season rows, projections, market values,
  availability, recruiting profiles, missing-box rows) moves to the keeper; where the keeper already has the
  row a unique constraint allows once (same game stint slot, season and team, ...), the duplicate's row is
  deleted instead: stints of those games are rebuilt and season rows recomputed afterwards;
- the duplicate Player is deleted.
Prints per pair what moved and what was deleted, and the seasons and games to rebuild.
"""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ncaa.models import Player, PlayerEspnAlias, PlayerGameStats
from ncaa.utils.player_ids import normalize_name


class _Rollback(Exception):
    pass


def _unique_sets(model) -> list[tuple]:
    out = [tuple(c.fields) for c in model._meta.constraints if getattr(c, "fields", None)]
    out += [tuple(u) for u in model._meta.unique_together]
    return [u for u in out if "player" in u]


def merge_pair(dup: Player, keeper: Player) -> dict:
    """Merge dup into keeper (caller holds the transaction). Returns {"moved", "deleted", "games", "seasons"}."""
    if normalize_name(dup.display_name) != normalize_name(keeper.display_name):
        raise CommandError(f"names differ: {dup.pk} {dup.display_name!r} vs {keeper.pk} {keeper.display_name!r}")
    both = (set(PlayerGameStats.objects.filter(player=dup).values_list("game_id", flat=True))
            & set(PlayerGameStats.objects.filter(player=keeper).values_list("game_id", flat=True)))
    if both:
        raise CommandError(f"{dup.pk} and {keeper.pk} both have box rows in games {sorted(both)[:10]}")
    report = {"moved": {}, "deleted": {}, "games": set(), "seasons": set()}
    for rel in Player._meta.related_objects:
        model, fk = rel.related_model, rel.field.name
        if model is PlayerEspnAlias:
            continue
        uniques = _unique_sets(model)
        moved = deleted = 0
        for row in model.objects.filter(**{fk: dup}):
            if hasattr(row, "game_id"):
                report["games"].add(row.game_id)
            season = getattr(row, "season_id", None)
            if season is not None:
                report["seasons"].add(season)
            clash = any(model.objects.filter(**{fk: keeper}, **{f: getattr(row, f if f != "player" else fk)
                                                                for f in u if f != "player"}).exists()
                        for u in uniques)
            if clash:
                row.delete()
                deleted += 1
            else:
                setattr(row, fk, keeper)
                row.save(update_fields=[fk])
                moved += 1
        if moved or deleted:
            report["moved"][model.__name__] = moved
            report["deleted"][model.__name__] = deleted
    PlayerEspnAlias.objects.filter(player=dup).update(player=keeper)
    PlayerEspnAlias.objects.create(espn_athlete_id=dup.espn_athlete_id, player=keeper,
                                   note=f"merged duplicate player {dup.pk} ({dup.display_name})")
    dup.delete()
    return report


class Command(BaseCommand):
    help = "Merge duplicate NCAA players onto the player with box rows (rehearses unless --apply)."

    def add_arguments(self, parser):
        parser.add_argument("--pair", action="append", default=[], help="DUP:KEEPER player ids")
        parser.add_argument("--pairs-file", default=None, help='JSON list of {"dup": id, "keeper": id}')
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--expect", type=int, default=None, help="Refuse unless exactly N pairs are given")

    def handle(self, *args, **options):
        pairs = [tuple(int(x) for x in p.split(":")) for p in options["pair"]]
        if options["pairs_file"]:
            pairs += [(int(p["dup"]), int(p["keeper"])) for p in json.load(open(options["pairs_file"]))]
        if not pairs:
            raise CommandError("no pairs (--pair DUP:KEEPER or --pairs-file)")
        if options["expect"] is not None and len(pairs) != options["expect"]:
            raise CommandError(f"{len(pairs)} pairs, expected {options['expect']}")
        dups = [d for d, _ in pairs]
        if len(set(dups)) != len(dups) or set(dups) & {k for _, k in pairs}:
            raise CommandError("a player is the duplicate of two pairs, or both a duplicate and a keeper")
        games, seasons = set(), set()
        try:
            with transaction.atomic():
                for d, k in pairs:
                    dup, keeper = Player.objects.get(pk=d), Player.objects.get(pk=k)
                    label = f"{dup.pk} {dup.display_name} (ESPN {dup.espn_athlete_id}) -> {keeper.pk} (ESPN {keeper.espn_athlete_id})"
                    r = merge_pair(dup, keeper)
                    games |= r["games"]
                    seasons |= r["seasons"]
                    self.stdout.write(f"{label}: moved {r['moved']} deleted {r['deleted']}")
                if not options["apply"]:
                    raise _Rollback
        except _Rollback:
            self.stdout.write("REHEARSAL: rolled back (pass --apply to write)")
        from ncaa.models import Season
        years = sorted(Season.objects.filter(pk__in=seasons).values_list("year", flat=True))
        self.stdout.write(f"{len(pairs)} pairs; games touched {len(games)}; seasons {years}")
        self.stdout.write("GAMES " + " ".join(str(g) for g in sorted(games)))
