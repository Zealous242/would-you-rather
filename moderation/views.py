from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.auth.views import RedirectURLMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, Q
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
)

from game.models import Category, Question, Vote, percentages

from .adding import MAX_ROWS, blank_rows, checked_rows, save_rows, with_another_row
from .forms import CategoryForm, QuestionForm
from .sorting import (
    CATEGORY_SORTS,
    CATEGORY_STATUSES,
    QUESTION_SORTS,
    QUESTION_STATUSES,
    find_categories,
    find_questions,
)

def menu(choices):
    """The values and labels of some sorting or status choices."""
    return [(value, choice[0]) for value, choice in choices.items()]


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
    category = None  # set when the page is for a single category

    def get_queryset(self):
        return find_questions(self.request.GET)

    def paginate_queryset(self, queryset, page_size):
        # Show the nearest page if the one asked for has gone, e.g. after a delete.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        page.object_list = list(page.object_list)
        for question in page.object_list:
            question.percent_a, question.percent_b = percentages(
                question.votes_a, question.vote_count
            )
        return paginator, page, page.object_list, page.has_other_pages()

    def get_context_data(self, **kwargs):
        categories = list(Category.objects.all())
        slug = self.request.GET.get("category")
        viewed = self.category or next((c for c in categories if c.slug == slug), None)
        context = super().get_context_data(
            categories=categories,
            category=self.category,
            sorts=[
                choice
                for choice in menu(QUESTION_SORTS)
                if not (self.category and choice[0] == "category")
            ],
            statuses=menu(QUESTION_STATUSES),
            **kwargs,
        )
        if self.request.user.has_perm("game.add_question"):
            # Start the add form on the category being viewed.
            context["rows"] = blank_rows(viewed)
            context["max_rows"] = MAX_ROWS
        return context


class CategoryQuestions(QuestionList):
    """One category's questions, with the same tools as the full list."""

    permission_required = ["game.view_category", "game.view_question"]

    def get_queryset(self):
        self.category = get_object_or_404(Category, pk=self.kwargs["pk"])
        return find_questions(
            {**self.request.GET.dict(), "category": self.category.slug}
        )


class QuestionAdd(ModeratorView, RedirectURLMixin, TemplateView):
    """Add one or more questions to a category, all together or not at all."""

    permission_required = "game.add_question"
    template_name = "moderation/add.html"
    next_page = "moderation:list"

    def get_context_data(self, **kwargs):
        if "rows" not in kwargs:
            slug = self.request.GET.get("category")
            kwargs["rows"] = blank_rows(Category.objects.filter(slug=slug).first())
        return super().get_context_data(
            next=self.get_redirect_url(), max_rows=MAX_ROWS, **kwargs
        )

    def post(self, request, *args, **kwargs):
        if "more" in request.POST:
            context = {"rows": with_another_row(request.POST)}
            return self.render_to_response(self.get_context_data(**context))
        rows, valid = checked_rows(request.POST)
        too_many = len(rows) > MAX_ROWS
        if too_many or not valid:
            context = {"rows": rows, "too_many": too_many}
            return self.render_to_response(self.get_context_data(**context))
        save_rows(rows)
        count = len(rows)
        messages.success(
            request, "Question added." if count == 1 else f"{count} questions added."
        )
        return HttpResponseRedirect(self.get_success_url())


class QuestionEdit(QuestionChange, UpdateView):
    permission_required = "game.change_question"
    form_class = QuestionForm
    template_name = "moderation/form.html"
    success_message = "Question updated."


class QuestionDelete(QuestionChange, DeleteView):
    permission_required = "game.delete_question"
    template_name = "moderation/delete.html"
    success_message = "Question deleted."


class DeleteSeveral(ModeratorView, RedirectURLMixin, TemplateView):
    """Delete everything ticked in a list, after confirming."""

    one, many = "question", "questions"

    def sent(self):
        return self.request.POST if self.request.method == "POST" else self.request.GET

    def selected(self):
        # Anything too long to be an id can't match one.
        ids = {i for i in self.sent().getlist("ids") if i.isdecimal() and len(i) < 19}
        return self.model.objects.filter(pk__in=ids)

    def dispatch(self, request, *args, **kwargs):
        if self.has_permission():
            if not self.sent().getlist("ids"):
                messages.error(request, f"Select at least one {self.one} first.")
                return HttpResponseRedirect(self.get_success_url())
            if not self.selected().exists():
                raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(next=self.get_redirect_url(), **kwargs)

    def post(self, request, *args, **kwargs):
        _, deleted = self.selected().delete()
        count = deleted.get(self.model._meta.label, 0)
        messages.success(
            request,
            f"{self.one.capitalize()} deleted."
            if count == 1
            else f"{count} {self.many} deleted.",
        )
        return HttpResponseRedirect(self.get_success_url())


class QuestionDeleteSeveral(DeleteSeveral):
    permission_required = "game.delete_question"
    template_name = "moderation/delete_several.html"
    next_page = "moderation:list"

    def get_context_data(self, **kwargs):
        questions = (
            self.selected()
            .select_related("category")
            .annotate(vote_count=Count("votes"))
            .order_by("category__order", "category__name", "pk")
        )
        return super().get_context_data(
            questions=questions,
            vote_count=sum(question.vote_count for question in questions),
            **kwargs,
        )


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
            sorts=menu(CATEGORY_SORTS),
            statuses=menu(CATEGORY_STATUSES),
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


class CategoryDeleteSeveral(DeleteSeveral):
    # This deletes the categories' questions as well, so it needs both.
    permission_required = ["game.delete_category", "game.delete_question"]
    template_name = "moderation/category_delete_several.html"
    next_page = "moderation:categories"
    model = Category
    one, many = "category", "categories"

    def get_context_data(self, **kwargs):
        categories = find_categories({}).filter(pk__in=self.selected())
        return super().get_context_data(
            categories=categories,
            question_count=sum(category.question_count for category in categories),
            vote_count=sum(category.vote_count for category in categories),
            everything=len(categories) == Category.objects.count(),
            **kwargs,
        )
