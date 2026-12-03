"""Canonical 29-tag classifier for OSM sights and Google Maps places (VOY-64).

Reads valid tag ids from backend/app/data/tags/place_tags_v1.json and assignment rules
from backend/app/data/tags/place_tag_rules_v1.json. Rejects any unknown tag id.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from data.importers.destination_bounds import DESTINATIONS_BY_SLUG
from data.importers.google_maps_importer import GOOGLE_MAPS_SOURCE, GoogleMapsCandidate
from data.importers.wikidata_enricher import SightCandidate
from data.normalization.poi_normalizer import NormalizedPOI

REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL_TAGS_PATH = REPO_ROOT / "backend" / "app" / "data" / "tags" / "place_tags_v1.json"
DEFAULT_RULES_PATH = REPO_ROOT / "backend" / "app" / "data" / "tags" / "place_tag_rules_v1.json"
MAX_FALLBACK_TAGS = 2


@dataclass(frozen=True, slots=True)
class PlaceTagRules:
    """Validated tag assignment rules bound to the canonical 29-tag set."""

    canonical_order: tuple[str, ...]
    valid_tag_ids: frozenset[str]
    local_cuisine_words_by_country: dict[str, tuple[str, ...]]
    search_phrase_fallback_tags: dict[str, str]
    rules: dict[str, dict[str, Any]]


@dataclass(frozen=True, slots=True)
class TaggingResult:
    """Canonical tags assigned to one candidate, plus any search-phrase fallback tags."""

    tags: list[str]
    fallback_tags: list[str]


def _compile_word_pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(term.strip())}(?!\w)", re.I)


def _matches_any_term(texts: list[str], terms: list[str] | tuple[str, ...]) -> bool:
    if not texts or not terms:
        return False
    patterns = [_compile_word_pattern(term) for term in terms if term.strip()]
    return any(pattern.search(text) for text in texts for pattern in patterns)


def _osm_tag_tokens(osm_tags: dict[str, Any], key: str) -> set[str]:
    raw = osm_tags.get(key)
    if not isinstance(raw, str) or not raw.strip():
        return set()
    return {part.strip().lower() for part in raw.split(";") if part.strip()}


def _matches_osm_any(osm_tags: dict[str, Any], mapping: dict[str, list[str]]) -> bool:
    for key, allowed in mapping.items():
        tokens = _osm_tag_tokens(osm_tags, key)
        allowed_lower = {val.strip().lower() for val in allowed}
        if tokens & allowed_lower:
            return True
    return False


def _matches_osm_all(osm_tags: dict[str, Any], groups: list[dict[str, list[str]]]) -> bool:
    for group in groups:
        if all(
            bool(_osm_tag_tokens(osm_tags, key) & {val.strip().lower() for val in allowed})
            for key, allowed in group.items()
        ):
            return True
    return False


def load_canonical_tag_ids(tags_path: Path = CANONICAL_TAGS_PATH) -> tuple[str, ...]:
    """Read the canonical tag ids in file order from place_tags_v1.json."""
    raw = json.loads(tags_path.read_text(encoding="utf-8"))
    tags = raw.get("tags")
    if not isinstance(tags, list) or not tags:
        raise ValueError(f"Canonical tag file has no tags: {tags_path}")
    ids: list[str] = []
    for item in tags:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError(f"Invalid tag entry in {tags_path}")
        ids.append(item["id"])
    return tuple(ids)


def parse_tag_rules(
    raw_rules: dict[str, Any],
    *,
    canonical_order: tuple[str, ...],
) -> PlaceTagRules:
    """Validate a raw rules dict against the canonical tag set."""
    valid_ids = frozenset(canonical_order)

    rules = raw_rules.get("rules")
    if not isinstance(rules, dict) or not rules:
        raise ValueError("Tag rules file must define a non-empty 'rules' object.")

    unknown_rule_ids = sorted(set(rules) - valid_ids)
    if unknown_rule_ids:
        raise ValueError(f"Unknown tag id(s) in rules file: {', '.join(unknown_rule_ids)}")

    for tag_id, spec in rules.items():
        if not isinstance(spec, dict):
            raise ValueError(f"Rule for '{tag_id}' must be an object.")
        for ref_key in ("implies", "exclude_if_tagged"):
            refs = spec.get(ref_key, [])
            if not isinstance(refs, list):
                raise ValueError(f"Rule '{tag_id}.{ref_key}' must be a list.")
            bad_refs = [ref for ref in refs if ref not in valid_ids]
            if bad_refs:
                raise ValueError(
                    f"Unknown tag id(s) in '{tag_id}.{ref_key}': {', '.join(bad_refs)}"
                )

    raw_fallback = raw_rules.get("search_phrase_fallback_tags", {})
    if not isinstance(raw_fallback, dict):
        raise ValueError("search_phrase_fallback_tags must be an object.")
    fallback_map: dict[str, str] = {}
    for phrase_key, target_tag in raw_fallback.items():
        if target_tag not in valid_ids:
            raise ValueError(
                f"Unknown tag id '{target_tag}' in search_phrase_fallback_tags['{phrase_key}']"
            )
        fallback_map[str(phrase_key)] = str(target_tag)

    raw_cuisine = raw_rules.get("local_cuisine_words_by_country", {})
    if not isinstance(raw_cuisine, dict):
        raise ValueError("local_cuisine_words_by_country must be an object.")
    cuisine_map: dict[str, tuple[str, ...]] = {
        str(country): tuple(str(word) for word in words)
        for country, words in raw_cuisine.items()
        if isinstance(words, list)
    }

    return PlaceTagRules(
        canonical_order=canonical_order,
        valid_tag_ids=valid_ids,
        local_cuisine_words_by_country=cuisine_map,
        search_phrase_fallback_tags=fallback_map,
        rules=rules,
    )


@lru_cache(maxsize=4)
def load_tag_rules(
    rules_path: Path = DEFAULT_RULES_PATH,
    tags_path: Path = CANONICAL_TAGS_PATH,
) -> PlaceTagRules:
    """Load and validate place tag rules against place_tags_v1.json."""
    canonical_order = load_canonical_tag_ids(tags_path)
    raw_rules = json.loads(rules_path.read_text(encoding="utf-8"))
    return parse_tag_rules(raw_rules, canonical_order=canonical_order)


def _evaluate_google_rule(
    spec: dict[str, Any],
    *,
    categories: list[str],
    text_fields: list[str],
    bucket: str,
    price_level: int | None,
    country: str | None,
    cuisine_map: dict[str, tuple[str, ...]],
    matched_so_far: set[str],
) -> bool:
    for excluded in spec.get("exclude_if_tagged", []):
        if excluded in matched_so_far:
            return False

    required_cats = spec.get("google_category_require_any")
    if required_cats is not None:
        if not _matches_any_term(categories, required_cats):
            return False
        text_terms = spec.get("google_text_any")
        if text_terms is not None:
            return _matches_any_term(text_fields, text_terms)
        return True

    if spec.get("use_country_cuisine_words"):
        cuisine_words = cuisine_map.get(country or "", ())
        if _matches_any_term(categories, cuisine_words):
            return True

    cat_terms = spec.get("google_category_any")
    if cat_terms and _matches_any_term(categories, cat_terms):
        return True

    text_terms = spec.get("google_text_any")
    if text_terms and _matches_any_term(text_fields, text_terms):
        return True

    price_min = spec.get("restaurant_price_level_min")
    if (
        isinstance(price_min, int)
        and bucket == "restaurant"
        and price_level is not None
        and price_level >= price_min
    ):
        return True

    return False


def _evaluate_osm_rule(
    spec: dict[str, Any],
    *,
    osm_tags: dict[str, Any],
    wikidata_types: list[str],
) -> bool:
    osm_any = spec.get("osm_tags_any")
    if isinstance(osm_any, dict) and _matches_osm_any(osm_tags, osm_any):
        return True

    osm_all = spec.get("osm_tags_all")
    if isinstance(osm_all, list) and _matches_osm_all(osm_tags, osm_all):
        return True

    wd_terms = spec.get("wikidata_type_any")
    if isinstance(wd_terms, list) and _matches_any_term(wikidata_types, wd_terms):
        return True

    return False


def _extract_poi_and_signals(
    candidate: SightCandidate | GoogleMapsCandidate | NormalizedPOI,
) -> tuple[
    NormalizedPOI,
    dict[str, Any],
    list[str],
    list[str],
    list[str],
    list[str],
]:
    if isinstance(candidate, SightCandidate):
        return (
            candidate.poi,
            candidate.raw_osm_tags,
            candidate.wikidata_type_labels,
            [],
            [],
            [],
        )
    if isinstance(candidate, GoogleMapsCandidate):
        return (
            candidate.poi,
            {},
            [],
            candidate.google_categories,
            candidate.attributes,
            candidate.search_phrases,
        )

    poi = candidate
    st = poi.source_tags if isinstance(poi.source_tags, dict) else {}
    wd_types = [str(v) for v in st.get("wikidata_type_labels", [])] if isinstance(
        st.get("wikidata_type_labels"), list
    ) else []
    google_cats = [str(v) for v in st.get("google_categories", [])] if isinstance(
        st.get("google_categories"), list
    ) else []
    attrs = [str(v) for v in st.get("attributes", [])] if isinstance(
        st.get("attributes"), list
    ) else []
    phrases = [str(v) for v in st.get("search_phrases", [])] if isinstance(
        st.get("search_phrases"), list
    ) else []
    return poi, st, wd_types, google_cats, attrs, phrases


def tag_place(
    candidate: SightCandidate | GoogleMapsCandidate | NormalizedPOI,
    *,
    country: str | None = None,
    rules: PlaceTagRules | None = None,
) -> TaggingResult:
    """Assign canonical 29-set tags to a sight or Google Maps candidate."""
    active_rules = rules or load_tag_rules()
    poi, osm_tags, wikidata_types, google_cats, attributes, search_phrases = (
        _extract_poi_and_signals(candidate)
    )

    resolved_country = country
    if resolved_country is None:
        bounds = DESTINATIONS_BY_SLUG.get(poi.destination_slug)
        if bounds is not None:
            resolved_country = bounds.country

    matched: set[str] = set()
    fallback_tags: list[str] = []

    if poi.source == GOOGLE_MAPS_SOURCE:
        text_fields = [
            value
            for value in (poi.name, poi.description, *attributes)
            if isinstance(value, str) and value.strip()
        ]
        # Evaluate rules without exclude_if_tagged before rules that depend on exclusions.
        ordered_google_tags = sorted(
            (
                tag_id
                for tag_id in active_rules.canonical_order
                if tag_id in active_rules.rules
                and active_rules.rules[tag_id].get("lane") == "google"
            ),
            key=lambda tid: (1 if active_rules.rules[tid].get("exclude_if_tagged") else 0),
        )
        for tag_id in ordered_google_tags:
            spec = active_rules.rules[tag_id]
            if _evaluate_google_rule(
                spec,
                categories=google_cats,
                text_fields=text_fields,
                bucket=poi.category,
                price_level=poi.price_level,
                country=resolved_country,
                cuisine_map=active_rules.local_cuisine_words_by_country,
                matched_so_far=matched,
            ):
                matched.add(tag_id)

        # Search-phrase fallback only when no own-category/text tag matched.
        if not matched:
            for phrase_key in search_phrases:
                fallback_id = active_rules.search_phrase_fallback_tags.get(phrase_key)
                if fallback_id and fallback_id not in matched:
                    matched.add(fallback_id)
                    fallback_tags.append(fallback_id)
                    if len(fallback_tags) >= MAX_FALLBACK_TAGS:
                        break
    else:
        for tag_id in active_rules.canonical_order:
            spec = active_rules.rules.get(tag_id)
            if not spec or spec.get("lane") != "osm":
                continue
            if _evaluate_osm_rule(spec, osm_tags=osm_tags, wikidata_types=wikidata_types):
                matched.add(tag_id)

    # Apply tag implications (e.g. modern_art adds art_galleries).
    implied: set[str] = set()
    for tag_id in matched:
        spec = active_rules.rules.get(tag_id, {})
        for implied_id in spec.get("implies", []):
            implied.add(implied_id)
    matched.update(implied)

    unknown = matched - active_rules.valid_tag_ids
    if unknown:
        raise ValueError(f"Attempted to emit non-canonical tag(s): {', '.join(sorted(unknown))}")

    ordered_tags = [tag_id for tag_id in active_rules.canonical_order if tag_id in matched]
    ordered_fallbacks = [
        tag_id for tag_id in active_rules.canonical_order if tag_id in set(fallback_tags)
    ]
    return TaggingResult(tags=ordered_tags, fallback_tags=ordered_fallbacks)


def apply_tags_to_candidate(
    candidate: SightCandidate | GoogleMapsCandidate | NormalizedPOI,
    *,
    country: str | None = None,
    rules: PlaceTagRules | None = None,
) -> TaggingResult:
    """Tag a candidate and write interest_tags (and fallback metadata for Google rows)."""
    result = tag_place(candidate, country=country, rules=rules)
    poi = candidate if isinstance(candidate, NormalizedPOI) else candidate.poi
    poi.interest_tags = list(result.tags)
    if poi.source == GOOGLE_MAPS_SOURCE:
        poi.source_tags["fallback_tags"] = list(result.fallback_tags)
        poi.source_tags["tagged_by_fallback_only"] = bool(result.fallback_tags)
    return result
