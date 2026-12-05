"""Sizes of the bundled question bank, read from questions.json.

Tests use these so they don't need updating whenever questions are added.
"""
import json
from pathlib import Path

DATA = json.loads(
    (Path(__file__).resolve().parent / "data" / "questions.json").read_text(encoding="utf-8")
)
QUESTIONS = sum(len(entry["questions"]) for entry in DATA)
CATEGORIES = len(DATA)


def in_category(slug):
    """How many bundled questions the category with this slug has."""
    return len(next(entry for entry in DATA if entry["slug"] == slug)["questions"])


def matching(slug, word):
    """How many bundled questions in the category mention the word, ignoring case."""
    entry = next(entry for entry in DATA if entry["slug"] == slug)
    word = word.lower()
    return sum(word in f"{a} {b}".lower() for a, b in entry["questions"])
