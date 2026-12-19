"""
Show or switch the adjusted-ratings prior in PipelineConfig (the only row, pk=1).

    python manage.py set_ratings_prior                         # show
    python manage.py set_ratings_prior --mode last_seasons     # V, model 2.0
    python manage.py set_ratings_prior --mode projection       # back to the 1.0 model (rollback)
    python manage.py set_ratings_prior --model21 on            # model 2.1 on top of V (needs last_seasons)
    python manage.py set_ratings_prior --model21 off           # back to 2.0

Only adj_prior_mode and model_21 change; V's constants (adj_prior_seasons, _season_rho, _k0_games, _decay_games, _floor_games)
keep their stored values, printed before and after. Nothing is recomputed: run the ratings chain afterwards.
"""

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Show or switch PipelineConfig.adj_prior_mode (projection = 1.0, last_seasons = V, 2.0) and model_21 (2.1)"

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=("projection", "last_seasons"), default=None)
        parser.add_argument("--model21", choices=("on", "off"), default=None,
                            help="model 2.1 (luck-neutral solve + additive forecast weights, seasons >= 2027)")

    def show(self, cfg, label):
        self.stdout.write(
            f"{label}: adj_prior_mode={cfg.adj_prior_mode} model_21={'on' if cfg.model_21 else 'off'} "
            f"(model {cfg.ratings_model_version}); "
            f"seasons={cfg.adj_prior_seasons} rho={cfg.adj_prior_season_rho:g} K0={cfg.adj_prior_k0_games:g} "
            f"G={cfg.adj_prior_decay_games:g} floor={cfg.adj_prior_floor_games:g}; "
            f"use_bpr_prior={cfg.use_bpr_prior} bpr_prior_decay_games={cfg.bpr_prior_decay_games}")

    def handle(self, *args, **opts):
        from django.core.management.base import CommandError
        from ncaa.models import PipelineConfig
        cfg = PipelineConfig.get_config()
        mode, m21 = opts["mode"], opts["model21"]
        self.show(cfg, "before" if (mode or m21) else "current")
        fields = []
        if mode and mode != cfg.adj_prior_mode:
            cfg.adj_prior_mode = mode
            fields.append("adj_prior_mode")
        if m21 is not None and (m21 == "on") != cfg.model_21:
            cfg.model_21 = m21 == "on"
            fields.append("model_21")
        if cfg.model_21 and cfg.adj_prior_mode != PipelineConfig.ADJ_PRIOR_LAST_SEASONS:
            if m21 == "on":
                raise CommandError("model 2.1 is built on V: switch --mode last_seasons first (nothing changed)")
            # leaving V switches 2.1 off too, so a later --mode last_seasons gives 2.0
            cfg.model_21 = False
            fields.append("model_21")
        if not fields:
            return
        cfg.save(update_fields=fields)
        self.show(PipelineConfig.get_config(), "after")
