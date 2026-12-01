from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("game", "0002_vote_user"),
    ]

    operations = [
        # Added without auto_now_add first, which would give every existing
        # category today's date instead of leaving it unknown.
        migrations.AddField(
            model_name="category",
            name="created_at",
            field=models.DateTimeField(null=True),
        ),
        migrations.AlterField(
            model_name="category",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
    ]
