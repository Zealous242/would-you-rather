from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("game", "0003_category_created_at"),
    ]

    operations = [
        # Added without auto_now_add first, which would give every existing
        # question today's date instead of leaving it unknown.
        migrations.AddField(
            model_name="question",
            name="created_at",
            field=models.DateTimeField(null=True),
        ),
        migrations.AlterField(
            model_name="question",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
    ]
