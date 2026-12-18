"""
Show or switch the adjusted-ratings prior in PipelineConfig (the only row, pk=1).

    python manage.py set_ratings_prior                         # show
    python manage.py set_ratings_prior --mode last_seasons     # V, model 2.0
    python manage.py set_ratings_prior --mode projection       # back to the 1.0 model (rollback)

Only adj_prior_mode changes; V's constants (adj_prior_seasons, _season_rho, _k0_games, _decay_games, _floor_games)
keep their stored values, printed before and after. Nothing is recomputed: run the ratings chain afterwards.
"""

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Show or switch PipelineConfig.adj_prior_mode (projection = 1.0, last_seasons = V, 2.0)"

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=("projection", "last_seasons"), default=None)

    def show(self, cfg, label):
        self.stdout.write(
            f"{label}: adj_prior_mode={cfg.adj_prior_mode} (model {cfg.ratings_model_version}); "
            f"seasons={cfg.adj_prior_seasons} rho={cfg.adj_prior_season_rho:g} K0={cfg.adj_prior_k0_games:g} "
            f"G={cfg.adj_prior_decay_games:g} floor={cfg.adj_prior_floor_games:g}; "
            f"use_bpr_prior={cfg.use_bpr_prior} bpr_prior_decay_games={cfg.bpr_prior_decay_games}")

    def handle(self, *args, **opts):
        from ncaa.models import PipelineConfig
        cfg = PipelineConfig.get_config()
        self.show(cfg, "before" if opts["mode"] else "current")
        if not opts["mode"] or opts["mode"] == cfg.adj_prior_mode:
            return
        cfg.adj_prior_mode = opts["mode"]
        cfg.save(update_fields=["adj_prior_mode"])
        self.show(PipelineConfig.get_config(), "after")
