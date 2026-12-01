import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from game.models import Category, Question

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "questions.json"


class Command(BaseCommand):
    help = (
        "Load the bundled questions into an empty game. Use --add-missing to add "
        "new ones later; this also brings back any that moderators have deleted."
    )

    def add_arguments(self, parser):
        parser.add_argument("--add-missing", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if Question.objects.exists() and not options["add_missing"]:
            self.stdout.write(
                "The game already has questions, so nothing was changed. "
                "Use --add-missing to add any that are missing."
            )
            return
        created_count = 0
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        for order, entry in enumerate(data):
            category, _ = Category.objects.get_or_create(
                slug=entry["slug"],
                defaults={
                    "name": entry["name"],
                    "description": entry["description"],
                    "order": order,
                },
            )
            for option_a, option_b in entry["questions"]:
                _, created = Question.objects.get_or_create(
                    category=category, option_a=option_a, option_b=option_b
                )
                created_count += created
        self.stdout.write(
            self.style.SUCCESS(
                f"Added {created_count} questions. "
                f"The game now has {Question.objects.count()}."
            )
        )
