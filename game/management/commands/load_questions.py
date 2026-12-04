import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max

from game.models import Category, Question

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "questions.json"


class Command(BaseCommand):
    help = (
        "Load the bundled questions into an empty game. Use --add-missing to add "
        "new ones later; this also brings back any that moderators have deleted. "
        "Use --category to load only the given categories, even into a game that "
        "already has questions."
    )

    def add_arguments(self, parser):
        parser.add_argument("--add-missing", action="store_true")
        parser.add_argument(
            "--category",
            action="append",
            metavar="SLUG",
            help="Only load this category. Can be given more than once.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        only = options["category"]
        if Question.objects.exists() and not (options["add_missing"] or only):
            self.stdout.write(
                "The game already has questions, so nothing was changed. "
                "Use --add-missing to add any that are missing."
            )
            return
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if only:
            unknown = set(only) - {entry["slug"] for entry in data}
            if unknown:
                raise CommandError(
                    f"No bundled category with the slug: {', '.join(sorted(unknown))}"
                )
            data = [entry for entry in data if entry["slug"] in only]
        created_count = 0
        for entry in data:
            category = Category.objects.filter(slug=entry["slug"]).first()
            if category is None:
                # New categories go after every existing one, including any
                # that moderators have added.
                highest = Category.objects.aggregate(Max("order"))["order__max"]
                category = Category.objects.create(
                    slug=entry["slug"],
                    name=entry["name"],
                    description=entry["description"],
                    order=0 if highest is None else highest + 1,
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
