from django.contrib import admin

from .models import Category, Question


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "description", "order"]
    list_editable = ["order"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["option_a", "option_b", "category", "is_active"]
    list_editable = ["is_active"]
    list_filter = ["category", "is_active"]
    search_fields = ["option_a", "option_b"]
