"""Tests for following photo source chains."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from custom_components.smart_tag.photo_source import (
    ATTR_PHOTO_SOURCE,
    photo_sources_from_input,
    resolve_photo_source,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


def _getter(links: dict[str, str]) -> Callable[[str], Mapping[str, Any] | None]:
    """Return an attribute getter: entity -> its photo source, if any."""

    def _get(entity_id: str) -> Mapping[str, Any] | None:
        if entity_id in links:
            return {ATTR_PHOTO_SOURCE: links[entity_id]}
        return {}

    return _get


def test_no_source_attribute_returns_start() -> None:
    """A source without a photo_source attribute is used as it is."""
    assert resolve_photo_source("image.a", "image.own", _getter({})) == "image.a"


def test_chain_is_followed() -> None:
    """A chain a -> b -> c ends at c."""
    links = {"image.a": "image.b", "image.b": "image.c"}
    assert resolve_photo_source("image.a", "image.own", _getter(links)) == "image.c"


def test_loop_returns_none() -> None:
    """A chain a -> b -> a is a loop."""
    links = {"image.a": "image.b", "image.b": "image.a"}
    assert resolve_photo_source("image.a", "image.own", _getter(links)) is None


def test_chain_back_to_own_entity_returns_none() -> None:
    """A chain that comes back to the own entity is a loop."""
    links = {"image.a": "image.b", "image.b": "image.own"}
    assert resolve_photo_source("image.a", "image.own", _getter(links)) is None


def test_too_long_chain_returns_none() -> None:
    """A chain of six hops is too deep."""
    links = {f"image.e{i}": f"image.e{i + 1}" for i in range(6)}
    assert resolve_photo_source("image.e0", "image.own", _getter(links)) is None


def test_start_is_own_entity_returns_none() -> None:
    """Using the own entity as its source is a loop."""
    assert resolve_photo_source("image.own", "image.own", _getter({})) is None


FIELDS = [
    ("1", "Jane Doe", "image.jane_doe_photo"),
    ("2", "John Doe", None),
]


def test_form_sets_and_clears_sources() -> None:
    """A filled field sets the source; an empty field clears it."""
    stored = {"2": "image.john_doe_old"}
    result = photo_sources_from_input(
        FIELDS, stored, {"Jane Doe": "image.jane_doe_other"}
    )
    assert result == {"1": "image.jane_doe_other"}


def test_form_keeps_students_not_on_the_form() -> None:
    """A student without a field (disabled device) keeps the stored source."""
    stored = {"3": "image.hidden_student"}
    result = photo_sources_from_input(FIELDS, stored, {})
    assert result == {"3": "image.hidden_student"}
