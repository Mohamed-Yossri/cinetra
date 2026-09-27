from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("studio", "0005_narrative_planning")]
    operations = [
        migrations.AddField(
            model_name="tutorturn", name="request_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="tutorturn",
            constraint=models.UniqueConstraint(fields=("job", "request_id"), name="unique_tutor_request"),
        ),
    ]
