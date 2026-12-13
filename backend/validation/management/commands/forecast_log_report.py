"""
forecast_log_report: accuracy of the locked pregame forecasts against finals and baselines (registry N2).

    python manage.py forecast_log_report --season 2027
    python manage.py forecast_log_report --season 2027 --from 2026-12-14 --to 2027-03-14
    python manage.py forecast_log_report --season 2027 --from 2026-12-07 --to 2026-12-13 --json /tmp/n2.json

Read-only: the whole report runs in a READ ONLY transaction. Prints one section per model_version, with a
block for the window and one per month. Selection rules, baselines and standard errors: validation/report.py.
"""

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from validation.report import build

METRICS = (("mae", "Margin MAE", "{:.2f}"), ("rmse", "Margin RMSE", "{:.2f}"), ("bias", "Margin bias", "{:+.2f}"),
           ("su", "Straight-up", "{:.1%}"), ("brier", "Brier", "{:.4f}"), ("logloss", "Log loss", "{:.4f}"))


def _diff(pair, fmt) -> str:
    value, se = pair
    scale = 100 if fmt.endswith("%}") else 1
    unit = " pts" if scale == 100 else ""
    digits = 1 if scale == 100 else (4 if "4f" in fmt else 2)
    text = f"{value * scale:+.{digits}f}{unit}"
    return text if se is None else f"{text} ± {se * scale:.{digits}f}"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(r) + " |" for r in rows]


def render_block(label: str, b: dict) -> list[str]:
    out = ["", f"### {label}: {b['n']} games", ""]
    out += _table(["Metric", "Model (all games)"], [[name, fmt.format(b["model"][k])] for k, name, fmt in METRICS])
    for name, base in b["baselines"].items():
        n = base["baseline"]["n"]
        out += ["", f"**vs {name}** ({n} games both cover; difference = model − baseline ± paired SE)", ""]
        out += _table(["Metric", "Model", name, "Difference"], [
            [label_, fmt.format(base["model_on_same_games"][k]), fmt.format(base["baseline"][k]),
             _diff(base["diff"][k], fmt)]
            for k, label_, fmt in METRICS])

    out += ["", "**Calibration** (fixed bins of the model's home win probability)", ""]
    out += _table(["P(home win)", "n", "Predicted", "Observed", "Gap"], [
        [f"{r['lo']:.1f}–{r['hi']:.1f}", str(r["n"])]
        + ([f"{r['predicted']:.1%}", f"{r['observed']:.1%}", f"{r['gap'] * 100:+.1f} pts"] if r["n"] else ["—"] * 3)
        for r in b["calibration"]])

    t = b["totals"]
    out += ["", "**Totals** (bias = projected − actual)", ""]
    rows = [["model, all games", str(t["model"]["n"]), f"{t['model']['mae']:.2f}", f"{t['model']['bias']:+.2f}"]]
    if "constant" in t:
        for key, label_ in (("model_on_same_games", "model, games with a constant"), ("constant", "constant")):
            rows.append([label_, str(t[key]["n"]), f"{t[key]['mae']:.2f}", f"{t[key]['bias']:+.2f}"])
        rows.append(["model − constant", str(t["constant"]["n"]), _diff(t["diff"]["mae"], "{:.2f}"),
                     _diff(t["diff"]["bias"], "{:.2f}")])
    out += _table(["Totals", "n", "MAE", "Bias"], rows)
    return out


def render(report: dict) -> str:
    window = f"{report['from'] or 'first game'} to {report['to'] or 'latest'}"
    out = [f"# Forecast log report, season {report['season']}, {window}", "", "## Selection", ""]
    out += _table(["Count", "Snapshots"], [[k, str(v)] for k, v in report["selection"].items()])
    if report["notes"]["locked_after_start_game_ids"]:
        out += ["", f"Locked after start, game ids: {report['notes']['locked_after_start_game_ids']}"]
    out += ["", f"Baseline last_season: {report['notes']['last_season']}",
            f"Baseline preseason: {report['notes']['preseason']}"]
    excluded = report["notes"].get("preseason_excluded_teams")
    if excluded:
        out += ["Preseason baseline, teams with no row (games excluded): "
                + ", ".join(f"{name} ({n})" for name, n in excluded.items())]
    if not report["versions"]:
        out += ["", "No graded games in this window."]
    for version, v in report["versions"].items():
        out += ["", f"## model_version {version} ({v['first_game']} to {v['last_game']})"]
        for label, b in v["windows"].items():
            out += render_block("Whole window" if label == "all" else label, b)
    return "\n".join(out) + "\n"


class Command(BaseCommand):
    help = "Read-only accuracy report on the locked pregame forecast log."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True, metavar="YEAR")
        parser.add_argument("--from", dest="date_from", type=date.fromisoformat, help="first game date (Eastern)")
        parser.add_argument("--to", dest="date_to", type=date.fromisoformat, help="last game date (Eastern)")
        parser.add_argument("--json", help="also write the report as JSON to this path")

    def handle(self, *args, **options):
        if options["date_from"] and options["date_to"] and options["date_from"] > options["date_to"]:
            raise CommandError("--from is after --to")
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
            report = build(options["season"], options["date_from"], options["date_to"])
        self.stdout.write(render(report))
        if options["json"]:
            Path(options["json"]).write_text(json.dumps(report, indent=1))
