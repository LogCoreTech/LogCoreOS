"""Tests for services/tags_service.py — the shared Goals+Tasks tag
vocabulary (2026-08-29)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from services import tags_service

USER = "Alice"


def test_register_new_tags(brain):
    result = tags_service.register_tags(USER, ["urgent", "family"])
    assert result == ["urgent", "family"]
    assert tags_service.get_tags(USER) == ["urgent", "family"]


def test_register_is_a_union_add_not_a_replace(brain):
    tags_service.register_tags(USER, ["urgent"])
    tags_service.register_tags(USER, ["family"])
    assert tags_service.get_tags(USER) == ["urgent", "family"]


def test_register_deduplicates_case_insensitively_keeping_first_casing(brain):
    tags_service.register_tags(USER, ["Urgent"])
    tags_service.register_tags(USER, ["urgent", "URGENT"])
    assert tags_service.get_tags(USER) == ["Urgent"]


def test_personal_and_pool_vocabularies_are_separate(brain):
    tags_service.register_tags(USER, ["solo"])
    tags_service.register_tags("_household", ["family-shared"])
    assert tags_service.get_tags(USER) == ["solo"]
    assert tags_service.get_tags("_household") == ["family-shared"]


def test_empty_input_is_a_noop(brain):
    tags_service.register_tags(USER, [])
    assert tags_service.get_tags(USER) == []


def test_get_tags_empty_by_default(brain):
    assert tags_service.get_tags("NoOneYet") == []
