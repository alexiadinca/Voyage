"""Wikidata enrichment and sight candidate builder for the OSM sights lane (VOY-63).

Filters Overpass elements to wiki-linked sights, resolves Wikipedia-only links to
Wikidata IDs, fetches sitelinks, P31 English type labels, and P18 Commons image names
in batches of up to 50, caches responses per destination, and builds sight candidates.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

import httpx

from data.importers.destination_bounds import (
    ALL_DESTINATIONS,
    DestinationBounds,
    get_destination_bounds,
)
from data.importers.overpass_importer import DEFAULT_RAW_DIR as DEFAULT_OSM_RAW_DIR
from data.importers.overpass_importer import OSM_ATTRIBUTION
from data.normalization.poi_normalizer import NormalizedPOI, normalize_elements

LOGGER = logging.getLogger(__name__)

DEFAULT_WIKIDATA_RAW_DIR = Path(__file__).resolve().parent / "raw" / "wikidata"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_API_TEMPLATE = "https://{lang}.wikipedia.org/w/api.php"
USER_AGENT = (
    "VoyageTravelPlanner-WikidataEnricher/1.0 "
    "(https://github.com/alexiadinca/Voyage; adrian_gecala@yahoo.com; educational project)"
)
WIKIDATA_BATCH_SIZE = 50

EXCLUDED_OSM_FOOD_NIGHT_AMENITIES: frozenset[str] = frozenset(
    {"restaurant", "cafe", "bar", "pub", "nightclub"}
)
EXCLUDED_OSM_HISTORIC_VALUES: frozenset[str] = frozenset({"aircraft", "locomotive", "tank"})
NON_PLACE_WIKIDATA_TYPES: frozenset[str] = frozenset(
    {
        "aircraft family",
        "aircraft model",
        "armored fighting vehicle",
        "combat vehicle",
        "fighter aircraft",
        "helicopter",
        "human",
        "locomotive",
        "military aircraft",
        "steam locomotive",
        "tank",
        "trainer aircraft",
    }
)
SIGHT_CATEGORIES: frozenset[str] = frozenset(
    {"museum", "landmark", "park", "nature", "adventure", "entertainment"}
)

# Wikimedia project wikis whose sitelink key ends in "wiki" but are not Wikipedia editions.
EXCLUDED_PROJECT_WIKIS: frozenset[str] = frozenset(
    {
        "advisorywiki",
        "boardwiki",
        "commonswiki",
        "donatewiki",
        "foundationwiki",
        "incubatorwiki",
        "labswiki",
        "loginwiki",
        "mediawikiwiki",
        "metawiki",
        "nostalgiawiki",
        "officewiki",
        "outreachwiki",
        "qualitywiki",
        "sourceswiki",
        "specieswiki",
        "strategywiki",
        "tenwiki",
        "test2wiki",
        "testwiki",
        "testwikidatawiki",
        "usabilitywiki",
        "votewiki",
        "wikidatawiki",
        "wikimaniawiki",
    }
)

_QID_RE = re.compile(r"^Q\d+$")
_WIKI_LANG_RE = re.compile(r"^[a-z]{2,12}(?:-[a-z0-9]{2,12})*$")
_NON_EDITION_WIKI_PREFIXES = ("test", "wikimania", "betawiki")


@dataclass(slots=True)
class SightCandidate:
    """Normalized OSM sight enriched with Wikidata metrics, ready for tagging and selection."""

    poi: NormalizedPOI
    edition_count: int
    wikidata_type_labels: list[str]
    commons_image_filename: str | None
    raw_osm_tags: dict[str, str]


@dataclass(slots=True)
class SightBuildResult:
    """Result of building sight candidates for a single destination."""

    destination_slug: str
    raw_element_count: int
    wiki_linked_count: int
    candidates: list[SightCandidate] = field(default_factory=list)
    dropped_counts: dict[str, int] = field(default_factory=dict)


def parse_wikidata_id(raw: Any) -> str | None:
    """Extract the first valid Wikidata entity id (e.g. Q190373) from an OSM tag."""
    if not isinstance(raw, str):
        return None
    for part in raw.split(";"):
        candidate = part.strip().upper()
        if _QID_RE.match(candidate):
            return candidate
    return None


def parse_wikipedia_tag(raw: Any) -> tuple[str, str] | None:
    """Parse an OSM wikipedia tag ('en:Louvre' or full URL) into (lang, title)."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None

    if cleaned.startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        host_parts = (parsed.hostname or "").lower().split(".")
        if len(host_parts) >= 3 and host_parts[1] == "wikipedia":
            lang = host_parts[0]
            path = parsed.path
            if path.startswith("/wiki/"):
                title = unquote(path[len("/wiki/") :]).replace("_", " ").strip()
                if _WIKI_LANG_RE.match(lang) and title:
                    return lang, title
        return None

    if ":" not in cleaned:
        return None
    lang_part, title_part = cleaned.split(":", 1)
    lang = lang_part.strip().lower()
    title = title_part.strip().replace("_", " ")
    if _WIKI_LANG_RE.match(lang) and title:
        return lang, title
    return None


def is_wikipedia_edition_key(sitelink_key: str) -> bool:
    """Return True if a Wikidata sitelink key represents a Wikipedia language edition."""
    key = sitelink_key.strip().lower()
    if not key.endswith("wiki"):
        return False
    if key in EXCLUDED_PROJECT_WIKIS:
        return False
    return not any(key.startswith(prefix) for prefix in _NON_EDITION_WIKI_PREFIXES)


def count_wikipedia_editions(sitelinks: dict[str, Any] | None) -> int:
    """Count Wikipedia language editions from a Wikidata entity's sitelinks dict."""
    if not isinstance(sitelinks, dict):
        return 0
    return sum(1 for key in sitelinks if is_wikipedia_edition_key(str(key)))


def build_wikipedia_url(
    sitelinks: dict[str, Any] | None,
    osm_wikipedia_tag: str | None = None,
) -> str | None:
    """Build a canonical Wikipedia URL, preferring English Wikipedia."""
    if isinstance(sitelinks, dict):
        en_entry = sitelinks.get("enwiki")
        if isinstance(en_entry, dict) and isinstance(en_entry.get("title"), str):
            title = en_entry["title"].strip()
            if title:
                return f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"

    parsed = parse_wikipedia_tag(osm_wikipedia_tag)
    if parsed is not None:
        lang, title = parsed
        return f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"

    if isinstance(sitelinks, dict):
        for key in sorted(sitelinks):
            if not is_wikipedia_edition_key(str(key)):
                continue
            entry = sitelinks[key]
            if isinstance(entry, dict) and isinstance(entry.get("title"), str):
                title = entry["title"].strip()
                lang = str(key)[:-4].replace("_", "-")
                if title and lang:
                    return f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
    return None


def filter_wiki_linked_elements(
    elements: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Keep only sight elements carrying a valid wikidata or wikipedia tag."""
    kept: list[dict[str, Any]] = []
    dropped: dict[str, int] = {}

    def record(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1

    for element in elements:
        tags = element.get("tags")
        if not isinstance(tags, dict):
            record("missing_tags")
            continue

        amenity = str(tags.get("amenity", "")).strip().lower()
        if amenity in EXCLUDED_OSM_FOOD_NIGHT_AMENITIES:
            record("excluded_food_night_amenity")
            continue

        historic = str(tags.get("historic", "")).strip().lower()
        if historic in EXCLUDED_OSM_HISTORIC_VALUES:
            record("excluded_non_place")
            continue

        qid = parse_wikidata_id(tags.get("wikidata"))
        wiki_ref = parse_wikipedia_tag(tags.get("wikipedia"))
        if qid is None and wiki_ref is None:
            record("no_wiki_link")
            continue

        kept.append(element)

    return kept, dropped


def _chunked(items: list[str], size: int = WIKIDATA_BATCH_SIZE) -> list[list[str]]:
    return [items[idx : idx + size] for idx in range(0, len(items), size)]


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    return max(0.0, min(120.0, parsed))


def _get_json_with_retry(
    client: httpx.Client,
    url: str,
    params: dict[str, str],
    *,
    max_retries: int = 6,
    delay_seconds: float = 1.2,
) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.get(url, params=params, headers={"User-Agent": USER_AGENT})
            if response.status_code in {429, 502, 503, 504}:
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                base_wait = (
                    min(60.0, 5.0 * (2 ** (attempt - 1)))
                    if response.status_code == 429
                    else min(30.0, max(2.0, delay_seconds * (2**attempt)))
                )
                wait = max(base_wait, retry_after or 0.0)
                LOGGER.warning(
                    "Wikimedia HTTP %s for %s (attempt %s/%s). Retrying in %.1fs.",
                    response.status_code,
                    url,
                    attempt,
                    max_retries,
                    wait,
                )
                if attempt < max_retries:
                    time.sleep(wait)
                continue
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, dict):
                return payload
            raise ValueError("Expected JSON object from Wikimedia API.")
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt < max_retries:
                time.sleep(min(30.0, max(1.0, delay_seconds * (2**attempt))))
    raise RuntimeError(f"Wikimedia request failed after {max_retries} attempts: {url}") from (
        last_error
    )


def resolve_wikipedia_to_wikidata(
    wiki_refs: list[tuple[str, str]],
    *,
    client: httpx.Client,
    delay_seconds: float = 0.5,
) -> dict[str, str]:
    """Resolve (lang, title) Wikipedia references to Wikidata Q-IDs via pageprops."""
    by_lang: dict[str, list[str]] = defaultdict(list)
    seen_per_lang: dict[str, set[str]] = defaultdict(set)
    for lang, title in wiki_refs:
        if title not in seen_per_lang[lang]:
            seen_per_lang[lang].add(title)
            by_lang[lang].append(title)

    resolved: dict[str, str] = {}
    for lang in sorted(by_lang):
        batches = _chunked(by_lang[lang], WIKIDATA_BATCH_SIZE)
        for batch_idx, batch in enumerate(batches):
            payload = _get_json_with_retry(
                client,
                WIKIPEDIA_API_TEMPLATE.format(lang=lang),
                {
                    "action": "query",
                    "prop": "pageprops",
                    "ppprop": "wikibase_item",
                    "redirects": "1",
                    "titles": "|".join(batch),
                    "format": "json",
                },
                delay_seconds=delay_seconds,
            )
            query = payload.get("query", {})
            if not isinstance(query, dict):
                continue

            normalized_map: dict[str, str] = {}
            for item in query.get("normalized", []):
                if isinstance(item, dict) and "from" in item and "to" in item:
                    normalized_map[str(item["from"])] = str(item["to"])

            redirect_map: dict[str, str] = {}
            for item in query.get("redirects", []):
                if isinstance(item, dict) and "from" in item and "to" in item:
                    redirect_map[str(item["from"])] = str(item["to"])

            title_to_qid: dict[str, str] = {}
            pages = query.get("pages", {})
            if isinstance(pages, dict):
                for page in pages.values():
                    if not isinstance(page, dict):
                        continue
                    title = page.get("title")
                    pageprops = page.get("pageprops")
                    if not isinstance(title, str) or not isinstance(pageprops, dict):
                        continue
                    qid = parse_wikidata_id(pageprops.get("wikibase_item"))
                    if qid is not None:
                        title_to_qid[title] = qid

            for orig_title in batch:
                current = normalized_map.get(orig_title, orig_title)
                current = redirect_map.get(current, current)
                qid = title_to_qid.get(current) or title_to_qid.get(orig_title)
                if qid is not None:
                    resolved[f"{lang}:{orig_title}"] = qid

            if batch_idx + 1 < len(batches) and delay_seconds > 0:
                time.sleep(delay_seconds)

    return resolved


def extract_entity_summary(entity: dict[str, Any]) -> dict[str, Any]:
    """Extract sitelink keys/titles, P31 entity ids, and P18 Commons filename from wbgetentities."""
    raw_sitelinks = entity.get("sitelinks")
    sitelinks: dict[str, dict[str, str]] = {}
    if isinstance(raw_sitelinks, dict):
        for key, value in raw_sitelinks.items():
            if isinstance(value, dict) and isinstance(value.get("title"), str):
                sitelinks[str(key)] = {"title": value["title"]}

    claims = entity.get("claims")
    p31_ids: list[str] = []
    image_filename: str | None = None
    if isinstance(claims, dict):
        for claim in claims.get("P31", []):
            if not isinstance(claim, dict):
                continue
            mainsnak = claim.get("mainsnak")
            if not isinstance(mainsnak, dict):
                continue
            datavalue = mainsnak.get("datavalue")
            if not isinstance(datavalue, dict):
                continue
            val = datavalue.get("value")
            if isinstance(val, dict):
                qid = parse_wikidata_id(val.get("id"))
                if qid and qid not in p31_ids:
                    p31_ids.append(qid)

        for claim in claims.get("P18", []):
            if not isinstance(claim, dict):
                continue
            mainsnak = claim.get("mainsnak")
            if not isinstance(mainsnak, dict):
                continue
            datavalue = mainsnak.get("datavalue")
            if not isinstance(datavalue, dict):
                continue
            val = datavalue.get("value")
            if isinstance(val, str) and val.strip():
                image_filename = val.strip()
                break

    return {
        "sitelinks": sitelinks,
        "edition_count": count_wikipedia_editions(sitelinks),
        "p31_ids": p31_ids,
        "image_filename": image_filename,
    }


def fetch_wikidata_entities(
    qids: list[str],
    *,
    client: httpx.Client,
    delay_seconds: float = 0.5,
) -> dict[str, dict[str, Any]]:
    """Fetch sitelinks, P31 claims, and P18 image claim for Q-IDs in batches of 50."""
    unique_qids = sorted({qid for qid in qids if _QID_RE.match(qid)})
    entities_out: dict[str, dict[str, Any]] = {}
    batches = _chunked(unique_qids, WIKIDATA_BATCH_SIZE)

    for idx, batch in enumerate(batches):
        payload = _get_json_with_retry(
            client,
            WIKIDATA_API_URL,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "sitelinks|claims",
                "format": "json",
            },
            delay_seconds=delay_seconds,
        )
        raw_entities = payload.get("entities", {})
        if isinstance(raw_entities, dict):
            for qid, entity in raw_entities.items():
                if not isinstance(entity, dict) or "missing" in entity:
                    continue
                canonical_qid = parse_wikidata_id(entity.get("id")) or parse_wikidata_id(qid)
                if canonical_qid is not None:
                    entities_out[canonical_qid] = extract_entity_summary(entity)
        if idx + 1 < len(batches) and delay_seconds > 0:
            time.sleep(delay_seconds)

    return entities_out


def fetch_p31_labels(
    p31_ids: list[str],
    *,
    client: httpx.Client,
    delay_seconds: float = 0.5,
) -> dict[str, str]:
    """Fetch English labels for distinct Wikidata P31 (instance of) entity IDs."""
    unique_ids = sorted({qid for qid in p31_ids if _QID_RE.match(qid)})
    labels_out: dict[str, str] = {}
    batches = _chunked(unique_ids, WIKIDATA_BATCH_SIZE)

    for idx, batch in enumerate(batches):
        payload = _get_json_with_retry(
            client,
            WIKIDATA_API_URL,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "labels",
                "languages": "en",
                "format": "json",
            },
            delay_seconds=delay_seconds,
        )
        raw_entities = payload.get("entities", {})
        if isinstance(raw_entities, dict):
            for qid, entity in raw_entities.items():
                if not isinstance(entity, dict) or "missing" in entity:
                    continue
                labels = entity.get("labels", {})
                en_label = labels.get("en", {}) if isinstance(labels, dict) else {}
                value = en_label.get("value") if isinstance(en_label, dict) else None
                if isinstance(value, str) and value.strip():
                    labels_out[str(qid)] = value.strip()
        if idx + 1 < len(batches) and delay_seconds > 0:
            time.sleep(delay_seconds)

    return labels_out


def fetch_destination_wikidata(
    destination_slug: str,
    overpass_elements: list[dict[str, Any]],
    *,
    client: httpx.Client | None = None,
    delay_seconds: float = 1.2,
) -> dict[str, Any]:
    """Resolve and fetch Wikidata metadata for all wiki-linked Overpass elements."""
    wiki_elements, _ = filter_wiki_linked_elements(overpass_elements)

    direct_qids: set[str] = set()
    wiki_only_refs: list[tuple[str, str]] = []
    for element in wiki_elements:
        tags = element.get("tags", {})
        qid = parse_wikidata_id(tags.get("wikidata"))
        if qid is not None:
            direct_qids.add(qid)
            continue
        wiki_ref = parse_wikipedia_tag(tags.get("wikipedia"))
        if wiki_ref is not None:
            wiki_only_refs.append(wiki_ref)

    owns_client = client is None
    active_client = client or httpx.Client(timeout=45.0, headers={"User-Agent": USER_AGENT})
    try:
        resolved_from_wikipedia = (
            resolve_wikipedia_to_wikidata(
                wiki_only_refs,
                client=active_client,
                delay_seconds=delay_seconds,
            )
            if wiki_only_refs
            else {}
        )
        all_qids = sorted(direct_qids | set(resolved_from_wikipedia.values()))
        entities = (
            fetch_wikidata_entities(all_qids, client=active_client, delay_seconds=delay_seconds)
            if all_qids
            else {}
        )
        distinct_p31 = sorted(
            {p31 for entity in entities.values() for p31 in entity.get("p31_ids", [])}
        )
        p31_labels = (
            fetch_p31_labels(distinct_p31, client=active_client, delay_seconds=delay_seconds)
            if distinct_p31
            else {}
        )
    finally:
        if owns_client:
            active_client.close()

    return {
        "destination_slug": destination_slug,
        "fetched_at": datetime.now(UTC).isoformat(),
        "resolved_wikipedia_qids": resolved_from_wikipedia,
        "entities": entities,
        "p31_labels": p31_labels,
    }


def load_or_fetch_wikidata(
    destination_slug: str,
    overpass_elements: list[dict[str, Any]],
    *,
    cache_dir: Path = DEFAULT_WIKIDATA_RAW_DIR,
    force: bool = False,
    client: httpx.Client | None = None,
    delay_seconds: float = 1.2,
) -> dict[str, Any]:
    """Load cached Wikidata payload for a destination, or fetch and save it once."""
    cache_path = cache_dir / f"{destination_slug}.json"
    if cache_path.exists() and not force:
        LOGGER.info("Using cached Wikidata payload for %s at %s", destination_slug, cache_path)
        return json.loads(cache_path.read_text(encoding="utf-8"))

    payload = fetch_destination_wikidata(
        destination_slug,
        overpass_elements,
        client=client,
        delay_seconds=delay_seconds,
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def _is_non_place_wikidata_types(type_labels: list[str]) -> bool:
    if not type_labels:
        return False
    lowered = [label.strip().lower() for label in type_labels if label.strip()]
    if not lowered:
        return False
    return all(
        label in NON_PLACE_WIKIDATA_TYPES or "aircraft" in label for label in lowered
    )


def _sight_candidate_priority(candidate: SightCandidate) -> tuple[int, int, int, str]:
    poi = candidate.poi
    richness = 0
    if poi.description:
        richness += 3
    if poi.opening_hours:
        richness += 2
    if poi.website:
        richness += 2
    if poi.admission_cost_eur is not None:
        richness += 2
    if poi.osm_type in {"way", "relation"}:
        richness += 1
    richness += len(candidate.raw_osm_tags)
    has_ascii_name = 1 if poi.name.isascii() else 0
    is_primary_cat = 1 if poi.category in {"museum", "park", "nature", "entertainment"} else 0
    return (is_primary_cat, richness, has_ascii_name, poi.source_id)


def build_sight_candidates(
    bounds: DestinationBounds,
    overpass_payload: dict[str, Any],
    wikidata_payload: dict[str, Any],
) -> SightBuildResult:
    """Turn cached Overpass and Wikidata payloads into enriched sight candidates."""
    raw_elements = overpass_payload.get("elements", [])
    wiki_elements, dropped = filter_wiki_linked_elements(raw_elements)

    norm_result = normalize_elements(
        bounds,
        wiki_elements,
        source=overpass_payload.get("source", "openstreetmap_overpass"),
        source_attribution=overpass_payload.get("source_attribution", OSM_ATTRIBUTION),
        imported_at=overpass_payload.get("fetched_at"),
    )
    for reason, count in norm_result.rejected_counts.items():
        dropped[reason] = dropped.get(reason, 0) + count

    resolved_map = wikidata_payload.get("resolved_wikipedia_qids", {})
    entities = wikidata_payload.get("entities", {})
    p31_labels_map = wikidata_payload.get("p31_labels", {})

    raw_candidates: list[SightCandidate] = []
    for poi in norm_result.usable_pois:
        if poi.category not in SIGHT_CATEGORIES:
            dropped["non_sight_category"] = dropped.get("non_sight_category", 0) + 1
            continue

        raw_osm_tags = {str(k): str(v) for k, v in poi.source_tags.items()}
        qid = parse_wikidata_id(raw_osm_tags.get("wikidata"))
        wiki_tag = raw_osm_tags.get("wikipedia")
        if qid is None:
            parsed_wiki = parse_wikipedia_tag(wiki_tag)
            if parsed_wiki is not None:
                qid = parse_wikidata_id(resolved_map.get(f"{parsed_wiki[0]}:{parsed_wiki[1]}"))

        entity = entities.get(qid, {}) if qid is not None else {}
        sitelinks = entity.get("sitelinks", {}) if isinstance(entity, dict) else {}
        edition_count = (
            int(entity["edition_count"])
            if isinstance(entity, dict) and "edition_count" in entity
            else count_wikipedia_editions(sitelinks)
        )
        p31_ids = entity.get("p31_ids", []) if isinstance(entity, dict) else []
        type_labels = [
            str(p31_labels_map[p31])
            for p31 in p31_ids
            if p31 in p31_labels_map and str(p31_labels_map[p31]).strip()
        ]
        if _is_non_place_wikidata_types(type_labels):
            dropped["excluded_non_place"] = dropped.get("excluded_non_place", 0) + 1
            continue

        commons_image = entity.get("image_filename") if isinstance(entity, dict) else None
        if not isinstance(commons_image, str) or not commons_image.strip():
            commons_image = None

        wikipedia_url = build_wikipedia_url(sitelinks, wiki_tag)
        if qid is None and wikipedia_url is None:
            dropped["no_wiki_link"] = dropped.get("no_wiki_link", 0) + 1
            continue

        poi.wikidata_id = qid
        poi.wikipedia_url = wikipedia_url
        poi.interest_tags = []
        poi.source_tags = {
            **raw_osm_tags,
            "wikidata_type_labels": type_labels,
            "wikipedia_edition_count": edition_count,
            "commons_image_filename": commons_image,
        }

        raw_candidates.append(
            SightCandidate(
                poi=poi,
                edition_count=edition_count,
                wikidata_type_labels=type_labels,
                commons_image_filename=commons_image,
                raw_osm_tags=raw_osm_tags,
            )
        )

    # Deduplicate OSM elements that resolve to the exact same Wikidata entity.
    by_qid: dict[str, SightCandidate] = {}
    candidates: list[SightCandidate] = []
    for candidate in raw_candidates:
        qid = candidate.poi.wikidata_id
        if qid is None:
            candidates.append(candidate)
            continue
        existing = by_qid.get(qid)
        if existing is None:
            by_qid[qid] = candidate
        else:
            dropped["duplicate_wikidata_id"] = dropped.get("duplicate_wikidata_id", 0) + 1
            if _sight_candidate_priority(candidate) > _sight_candidate_priority(existing):
                by_qid[qid] = candidate

    candidates.extend(by_qid.values())
    candidates.sort(key=lambda item: (-item.edition_count, item.poi.source_id))
    return SightBuildResult(
        destination_slug=bounds.slug,
        raw_element_count=len(raw_elements),
        wiki_linked_count=len(wiki_elements),
        candidates=candidates,
        dropped_counts=dropped,
    )


def main() -> None:
    """CLI entrypoint for fetching and caching Wikidata metadata from cached Overpass files."""
    parser = argparse.ArgumentParser(
        description="Enrich cached Overpass sights with Wikidata sitelinks, P31 types, and images."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", help="Single destination slug (e.g. bucharest).")
    group.add_argument("--all", action="store_true", help="Run for all 35 destinations.")
    parser.add_argument("--osm-dir", type=Path, default=DEFAULT_OSM_RAW_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_WIKIDATA_RAW_DIR)
    parser.add_argument("--force", action="store_true", help="Re-fetch even if cache exists.")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds between API batches.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    targets = list(ALL_DESTINATIONS) if args.all else [get_destination_bounds(args.destination)]

    with httpx.Client(timeout=45.0, headers={"User-Agent": USER_AGENT}) as client:
        for bounds in targets:
            osm_path = args.osm_dir / f"{bounds.slug}.json"
            if not osm_path.exists():
                LOGGER.warning("Missing raw Overpass file for %s at %s", bounds.slug, osm_path)
                continue
            overpass_payload = json.loads(osm_path.read_text(encoding="utf-8"))
            wikidata_payload = load_or_fetch_wikidata(
                bounds.slug,
                overpass_payload.get("elements", []),
                cache_dir=args.output_dir,
                force=args.force,
                client=client,
                delay_seconds=args.delay,
            )
            result = build_sight_candidates(bounds, overpass_payload, wikidata_payload)
            LOGGER.info(
                "Built %s sight candidates for %s (raw=%s, wiki_linked=%s)",
                len(result.candidates),
                bounds.slug,
                result.raw_element_count,
                result.wiki_linked_count,
            )


if __name__ == "__main__":
    main()
