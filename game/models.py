from django.conf import settings
from django.db import models
from django.db.models import Count, Q


def percentages(votes_a, total):
    """Whole-number percentages for each option, which always total 100."""
    if not total:
        return 0, 0
    percent_a = round(votes_a * 100 / total)
    return percent_a, 100 - percent_a


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    description = models.CharField(max_length=200, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    # Unknown for categories made before this was recorded.
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Question(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.CASCADE, related_name="questions"
    )
    option_a = models.CharField(max_length=200)
    option_b = models.CharField(max_length=200)
    is_active = models.BooleanField(
        default=True, help_text="Untick to hide this question from the game."
    )
    # Unknown for questions made before this was recorded.
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["category", "option_a", "option_b"],
                name="unique_question_per_category",
            )
        ]

    def __str__(self):
        return f"{self.option_a} / {self.option_b}"

    def results(self):
        """Vote counts and whole-number percentages that always total 100."""
        counts = self.votes.aggregate(
            a=Count("pk", filter=Q(choice=Vote.Choice.A)),
            b=Count("pk", filter=Q(choice=Vote.Choice.B)),
        )
        total = counts["a"] + counts["b"]
        percent_a, percent_b = percentages(counts["a"], total)
        return {"total": total, "percent_a": percent_a, "percent_b": percent_b}


class Vote(models.Model):
    class Choice(models.TextChoices):
        A = "a", "Option A"
        B = "b", "Option B"

    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="votes"
    )
    # A vote belongs to an account, or to a guest's session, never both.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="votes",
        null=True,
        blank=True,
    )
    session_key = models.CharField(max_length=40, blank=True)
    choice = models.CharField(max_length=1, choices=Choice.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # One vote per player per question; answering again moves the vote.
            models.UniqueConstraint(
                fields=["question", "session_key"],
                condition=Q(user__isnull=True),
                name="one_vote_per_guest_session",
            ),
            models.UniqueConstraint(
                fields=["question", "user"], name="one_vote_per_user"
            ),
        ]

    def __str__(self):
        return f"{self.get_choice_display()} on question {self.question_id}"
