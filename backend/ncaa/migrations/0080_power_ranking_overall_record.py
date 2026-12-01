from django.db import migrations, models


class Migration(migrations.Migration):
    """PowerRanking: the D-I record becomes di_wins/di_losses; add the overall (public) record."""

    dependencies = [
        ("core", "0079_power_rankings"),
    ]

    operations = [
        migrations.RenameField(model_name="powerranking", old_name="wins", new_name="di_wins"),
        migrations.RenameField(model_name="powerranking", old_name="losses", new_name="di_losses"),
        migrations.AlterField(
            model_name="powerranking", name="di_wins",
            field=models.IntegerField(help_text="D-I v D-I wins through as_of_date (the model's games)"),
        ),
        migrations.AddField(
            model_name="powerranking", name="overall_wins",
            field=models.IntegerField(
                default=0, help_text="All final games through as_of_date, incl. non-D-I (public record)"),
        ),
        migrations.AddField(
            model_name="powerranking", name="overall_losses",
            field=models.IntegerField(default=0),
        ),
    ]
