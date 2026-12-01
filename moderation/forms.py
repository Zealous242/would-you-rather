from django import forms
from django.db.models import Max, Q
from django.utils.text import slugify

from game.models import Category, Question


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


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description"]
        help_texts = {"description": "Optional. A few words shown under the name."}

    def clean_name(self):
        name = self.cleaned_data["name"]
        taken = Category.objects.filter(name__iexact=name)
        if taken.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("There is already a category with that name.")
        return name

    def save(self, commit=True):
        """Give a new category a unique web address and the last place in the list.

        Both stay the same when it's edited, so links to it keep working.
        """
        if self.instance.pk:
            return super().save(commit)
        base = slugify(self.instance.name)[:70] or "category"
        slug, number = base, 2
        while Category.objects.filter(slug=slug).exists():
            slug, number = f"{base}-{number}", number + 1
        self.instance.slug = slug
        last = Category.objects.aggregate(last=Max("order"))["last"]
        self.instance.order = 0 if last is None else last + 1
        return super().save(commit)
