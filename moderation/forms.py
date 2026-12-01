from django import forms
from django.db.models import Q

from game.models import Question


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["category", "option_a", "option_b", "is_active"]
        labels = {
            "option_a": "Would you rather",
            "option_b": "Or",
            "is_active": "Show this question in the game",
        }
        help_texts = {"is_active": ""}

    def clean(self):
        cleaned = super().clean()
        category = cleaned.get("category")
        a, b = cleaned.get("option_a"), cleaned.get("option_b")
        if not (category and a and b):
            return cleaned
        if a.casefold() == b.casefold():
            self.add_error("option_b", "The two options must be different.")
            return cleaned
        # The same pair counts as a duplicate either way round.
        duplicates = Question.objects.filter(
            Q(option_a__iexact=a, option_b__iexact=b)
            | Q(option_a__iexact=b, option_b__iexact=a),
            category=category,
        ).exclude(pk=self.instance.pk)
        if duplicates.exists():
            self.add_error("option_b", "This question is already in that category.")
        return cleaned
