"""Canonical place tag set loader and selection validator."""

import json
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas.common import ErrorDetail
from app.schemas.place_tags import (
    PlaceTag,
    PlaceTagGroup,
    PlaceTagLimits,
    PlaceTagsResponse,
)

CURRENT_PLACE_TAGS_VERSION = 1

PLACE_TAG_FILES: dict[int, Path] = {
    1: Path(__file__).resolve().parents[1] / "data" / "tags" / "place_tags_v1.json",
}


class PlaceTagsDefinitionError(RuntimeError):
    """Raised when the canonical place tag file fails structural validation."""


class PlaceTagsValidationError(ValueError):
    """Raised when a submitted tag selection breaks the rules of the tag set."""

    def __init__(self, message: str, details: list[ErrorDetail] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class PlaceTagsProfileIncompleteError(RuntimeError):
    """Raised when a user saves place tags before completing the questionnaire."""


@dataclass(frozen=True)
class CanonicalTag:
    id: str
    label: str
    group: str
    hint: str


@dataclass(frozen=True)
class CanonicalGroup:
    id: str
    label: str


@dataclass(frozen=True)
class PlaceTagsDefinition:
    version: int
    max_per_group: int
    max_total: int
    min_total: int
    groups: tuple[CanonicalGroup, ...]
    tags: tuple[CanonicalTag, ...]
    tags_by_id: dict[str, CanonicalTag]


def _require_text(item: Any, key: str, context: str) -> str:
    value = item.get(key) if isinstance(item, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise PlaceTagsDefinitionError(f"{context} must have a non-empty {key}.")
    return value


def _require_positive_int(item: dict[str, Any], key: str) -> int:
    value = item.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PlaceTagsDefinitionError(f"Invalid {key}.")
    return value


def parse_place_tags_definition(raw: dict[str, Any]) -> PlaceTagsDefinition:
    """Validate the raw tag file and build its typed definition. Unrelated keys are ignored."""
    _require_positive_int(raw, "schema_version")
    version = _require_positive_int(raw, "place_tags_version")

    limits = raw.get("limits")
    if not isinstance(limits, dict):
        raise PlaceTagsDefinitionError("limits must be an object.")
    max_per_group = _require_positive_int(limits, "max_per_group")
    max_total = _require_positive_int(limits, "max_total")
    min_total = _require_positive_int(limits, "min_total")
    if min_total > max_total:
        raise PlaceTagsDefinitionError("min_total cannot exceed max_total.")

    raw_groups = raw.get("groups")
    if not isinstance(raw_groups, list) or not raw_groups:
        raise PlaceTagsDefinitionError("groups must be a non-empty list.")
    groups: list[CanonicalGroup] = []
    group_ids: set[str] = set()
    for item in raw_groups:
        group_id = _require_text(item, "id", "Group")
        if group_id in group_ids:
            raise PlaceTagsDefinitionError(f"Duplicate group id: {group_id}")
        group_ids.add(group_id)
        groups.append(
            CanonicalGroup(id=group_id, label=_require_text(item, "label", f"Group {group_id}")),
        )

    raw_tags = raw.get("tags")
    if not isinstance(raw_tags, list) or not raw_tags:
        raise PlaceTagsDefinitionError("tags must be a non-empty list.")
    tags_by_id: dict[str, CanonicalTag] = {}
    for item in raw_tags:
        tag_id = _require_text(item, "id", "Tag")
        if tag_id in tags_by_id:
            raise PlaceTagsDefinitionError(f"Duplicate tag id: {tag_id}")
        context = f"Tag {tag_id}"
        group_id = _require_text(item, "group", context)
        if group_id not in group_ids:
            raise PlaceTagsDefinitionError(f"{context} references unknown group: {group_id}")
        tags_by_id[tag_id] = CanonicalTag(
            id=tag_id,
            label=_require_text(item, "label", context),
            group=group_id,
            hint=_require_text(item, "hint", context),
        )

    empty_groups = group_ids - {tag.group for tag in tags_by_id.values()}
    if empty_groups:
        raise PlaceTagsDefinitionError(f"Groups without tags: {sorted(empty_groups)}")

    return PlaceTagsDefinition(
        version=version,
        max_per_group=max_per_group,
        max_total=max_total,
        min_total=min_total,
        groups=tuple(groups),
        tags=tuple(tags_by_id.values()),
        tags_by_id=tags_by_id,
    )


@lru_cache(maxsize=4)
def load_place_tags(version: int = CURRENT_PLACE_TAGS_VERSION) -> PlaceTagsDefinition:
    """Load and validate a versioned canonical tag set."""
    raw = json.loads(PLACE_TAG_FILES[version].read_text(encoding="utf-8"))
    definition = parse_place_tags_definition(raw)
    if definition.version != version:
        raise PlaceTagsDefinitionError(
            f"Place tag file version mismatch: expected {version}, found {definition.version}.",
        )
    return definition


def known_tags(tag_ids: list[str]) -> list[str]:
    """Return the ids that still exist in the tag file, in tag file order."""
    stored = set(tag_ids)
    return [tag.id for tag in load_place_tags().tags if tag.id in stored]


def validate_selection(version: int, tag_ids: list[str]) -> list[str]:
    """Check a submitted selection against the tag set and return it in tag file order."""
    definition = load_place_tags()
    if version != definition.version:
        raise PlaceTagsValidationError(
            "Your place tags are out of date. Reload the page and try again.",
            details=[
                ErrorDetail(
                    field="version",
                    message=f"Expected place tags version {definition.version}.",
                    type="unsupported_version",
                ),
            ],
        )

    details: list[ErrorDetail] = []

    def reject(message: str, error_type: str) -> None:
        details.append(ErrorDetail(field="tags", message=message, type=error_type))

    for tag_id, count in Counter(tag_ids).items():
        if tag_id not in definition.tags_by_id:
            reject(f"Unknown place tag: {tag_id}.", "unknown_tag")
        if count > 1:
            reject(f"Duplicate place tag: {tag_id}.", "duplicate_tag")

    total = len(tag_ids)
    if total > definition.max_total:
        reject(f"Pick at most {definition.max_total} tags in total.", "too_many_tags")
    elif 0 < total < definition.min_total:
        reject(f"Pick at least {definition.min_total} tags, or none.", "too_few_tags")

    per_group = Counter(
        definition.tags_by_id[tag_id].group
        for tag_id in set(tag_ids)
        if tag_id in definition.tags_by_id
    )
    for group in definition.groups:
        if per_group[group.id] > definition.max_per_group:
            reject(
                f"Pick at most {definition.max_per_group} tags in {group.label}.",
                "too_many_tags_in_group",
            )

    if details:
        raise PlaceTagsValidationError(
            " ".join(detail.message for detail in details[:3]),
            details=details,
        )
    return known_tags(tag_ids)


def build_place_tags_response(
    selected: list[str],
    *,
    onboarding_completed: bool,
) -> PlaceTagsResponse:
    """Combine the public tag set with the user's current selection."""
    definition = load_place_tags()
    return PlaceTagsResponse(
        version=definition.version,
        limits=PlaceTagLimits(
            max_per_group=definition.max_per_group,
            max_total=definition.max_total,
            min_total=definition.min_total,
        ),
        groups=[
            PlaceTagGroup(
                id=group.id,
                label=group.label,
                tags=[
                    PlaceTag(id=tag.id, label=tag.label, hint=tag.hint)
                    for tag in definition.tags
                    if tag.group == group.id
                ],
            )
            for group in definition.groups
        ],
        selected=selected,
        onboarding_completed=onboarding_completed,
    )
