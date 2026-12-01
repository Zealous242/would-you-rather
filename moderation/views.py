from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.auth.views import RedirectURLMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from game.models import Category, Question, Vote

from .forms import CategoryForm, QuestionForm
from .sorting import SORTS, STATUSES, find_categories

# The add form's fields need their own ids, as the list page can hold it and
# the edit form at the same time.
ADD_AUTO_ID = "add_%s"


@method_decorator(never_cache, name="dispatch")
class ModeratorView(PermissionRequiredMixin):
    """Guests are sent to log in; other registered users get a 403 page."""

    model = Question


class QuestionChange(ModeratorView, RedirectURLMixin, SuccessMessageMixin):
    """A form that returns to the same spot in the list it was opened from."""

    next_page = "moderation:list"

    def get_context_data(self, **kwargs):
        return super().get_context_data(next=self.get_redirect_url(), **kwargs)


class QuestionList(ModeratorView, ListView):
    permission_required = "game.view_question"
    template_name = "moderation/list.html"
    paginate_by = 25

    def get_queryset(self):
        questions = (
            Question.objects.select_related("category")
            .annotate(vote_count=Count("votes"))
            .order_by("category__order", "category__name", "pk")
        )
        params = self.request.GET
        if text := params.get("q", "").strip():
            questions = questions.filter(
                Q(option_a__icontains=text) | Q(option_b__icontains=text)
            )
        if slug := params.get("category"):
            questions = questions.filter(category__slug=slug)
        if params.get("status") in ("shown", "hidden"):
            questions = questions.filter(is_active=params["status"] == "shown")
        return questions

    def paginate_queryset(self, queryset, page_size):
        # Show the nearest page if the one asked for has gone, e.g. after a delete.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        categories = list(Category.objects.all())
        context = super().get_context_data(categories=categories, **kwargs)
        if self.request.user.has_perm("game.add_question"):
            # Start the add form on the category being viewed.
            slug = self.request.GET.get("category")
            viewed = next((c for c in categories if c.slug == slug), None)
            context["add_form"] = QuestionForm(
                initial={"category": viewed}, auto_id=ADD_AUTO_ID
            )
        return context


class QuestionAdd(QuestionChange, CreateView):
    permission_required = "game.add_question"
    form_class = QuestionForm
    template_name = "moderation/form.html"
    success_message = "Question added."

    def get_initial(self):
        category = Category.objects.filter(slug=self.request.GET.get("category"))
        return {**super().get_initial(), "category": category.first()}

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "auto_id": ADD_AUTO_ID}


class QuestionEdit(QuestionChange, UpdateView):
    permission_required = "game.change_question"
    form_class = QuestionForm
    template_name = "moderation/form.html"
    success_message = "Question updated."


class QuestionDelete(QuestionChange, DeleteView):
    permission_required = "game.delete_question"
    template_name = "moderation/delete.html"
    success_message = "Question deleted."


class CategoryView(ModeratorView):
    model = Category
    success_url = reverse_lazy("moderation:categories")


class CategoryList(CategoryView, ListView):
    permission_required = "game.view_category"
    template_name = "moderation/categories.html"
    context_object_name = "categories"

    def get_queryset(self):
        return find_categories(self.request.GET)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            sorts=[(value, label) for value, (label, _) in SORTS.items()],
            statuses=[(value, label) for value, (label, _) in STATUSES.items()],
            **kwargs,
        )


class CategoryAdd(CategoryView, SuccessMessageMixin, CreateView):
    permission_required = "game.add_category"
    form_class = CategoryForm
    template_name = "moderation/category_form.html"
    success_message = "Category added. Now add some questions to it."


class CategoryEdit(CategoryView, SuccessMessageMixin, UpdateView):
    permission_required = "game.change_category"
    form_class = CategoryForm
    template_name = "moderation/category_form.html"
    success_message = "Category updated."


class CategoryDelete(CategoryView, SuccessMessageMixin, DeleteView):
    # This deletes the category's questions as well, so it needs both.
    permission_required = ["game.delete_category", "game.delete_question"]
    template_name = "moderation/category_delete.html"
    success_message = "Category deleted."

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            question_count=self.object.questions.count(),
            vote_count=Vote.objects.filter(question__category=self.object).count(),
            **kwargs,
        )
