from django.db import migrations, models


class Migration(migrations.Migration):
    """PowerRankingRun: the late-games cutoff (HH:MM ET) the run used."""

    dependencies = [
        ("core", "0081_team_metrics_opponent_shooting"),
    ]

    operations = [
        migrations.AddField(
            model_name="powerrankingrun",
            name="late_games_until",
            field=models.CharField(
                blank=True, default="", max_length=5,
                help_text="HH:MM ET: games dated as_of_date + 1 that tipped before it are included ('' = none)"),
        ),
    ]
