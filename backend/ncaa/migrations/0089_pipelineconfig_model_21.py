from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0088_pipelineconfig_adj_prior_v'),
    ]

    operations = [
        migrations.AddField(
            model_name='pipelineconfig',
            name='model_21',
            field=models.BooleanField(default=False, help_text='Model 2.1 (needs last_seasons): luck-neutral solve + additive forecast weights, seasons >= 2027'),
        ),
    ]
