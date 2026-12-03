"""Offline unit tests for the VOY-63 OSM + Wikidata sights lane."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.importers.destination_bounds import ALL_DESTINATIONS, get_destination_bounds  # noqa: E402
from data.importers.overpass_importer import build_overpass_query  # noqa: E402
from data.importers.wikidata_enricher import (  # noqa: E402
    build_sight_candidates,
    count_wikipedia_editions,
    filter_wiki_linked_elements,
    load_or_fetch_wikidata,
)
from data.normalization.poi_normalizer import map_osm_tags  # noqa: E402


def _sample_overpass_payload() -> dict:
    return {
        "destination_slug": "bucharest",
        "source": "openstreetmap_overpass",
        "source_attribution": "Data © OpenStreetMap contributors (ODbL)",
        "fetched_at": "2026-12-03T12:00:00+00:00",
        "elements": [
            {
                "type": "way",
                "id": 1001,
                "center": {"lat": 44.4396, "lon": 26.0963},
                "tags": {
                    "name:en": "National Museum of Art of Romania",
                    "tourism": "museum",
                    "museum": "art",
                    "wikidata": "Q1260679",
                },
            },
            {
                "type": "relation",
                "id": 2230391,
                "center": {"lat": 44.4275, "lon": 26.0875},
                "tags": {
                    "name": "Palace of the Parliament",
                    "historic": "palace",
                    "wikipedia": "en:Palace of the Parliament",
                },
            },
            {
                "type": "way",
                "id": 3003,
                "center": {"lat": 44.4317, "lon": 26.0992},
                "tags": {
                    "name": "Stavropoleos Monastery",
                    "amenity": "place_of_worship",
                    "wikidata": "Q914184",
                },
            },
            {
                "type": "node",
                "id": 4004,
                "lat": 44.4350,
                "lon": 26.1000,
                "tags": {
                    "name": "Untitled Sculpture",
                    "tourism": "artwork",
                },
            },
            {
                "type": "node",
                "id": 5005,
                "lat": 44.4321,
                "lon": 26.0981,
                "tags": {
                    "name": "Caru cu Bere",
                    "amenity": "restaurant",
                    "wikidata": "Q2940651",
                },
            },
        ],
    }


def test_overpass_query_excludes_food_night_and_includes_place_of_worship() -> None:
    for bounds in ALL_DESTINATIONS:
        query = build_overpass_query(bounds)
        assert "place_of_worship" in query
        for excluded in ("restaurant", "cafe", "bar", "pub", "nightclub"):
            assert excluded not in query


def test_place_of_worship_maps_to_landmark() -> None:
    category, _ = map_osm_tags({"amenity": "place_of_worship"})
    assert category == "landmark"


def test_count_wikipedia_editions_excludes_project_and_sister_wikis() -> None:
    sitelinks = {
        "enwiki": {"title": "Louvre"},
        "frwiki": {"title": "Musée du Louvre"},
        "rowiki": {"title": "Muzeul Luvru"},
        "zh_min_nanwiki": {"title": "Louvre"},
        "commonswiki": {"title": "Category:Louvre"},
        "wikidatawiki": {"title": "Q19675"},
        "specieswiki": {"title": "Louvre"},
        "metawiki": {"title": "Louvre"},
        "testwiki": {"title": "Louvre"},
        "wikimania2024wiki": {"title": "Louvre"},
        "enwikivoyage": {"title": "Paris"},
        "enwiktionary": {"title": "Louvre"},
    }
    assert count_wikipedia_editions(sitelinks) == 4


def test_filter_wiki_linked_elements_drops_unlinked_and_food_night() -> None:
    payload = _sample_overpass_payload()
    kept, dropped = filter_wiki_linked_elements(payload["elements"])

    assert len(kept) == 3
    assert dropped["no_wiki_link"] == 1
    assert dropped["excluded_food_night_amenity"] == 1


def test_wikidata_enrichment_fetches_once_caches_and_builds_sight_candidates(
    tmp_path: Path,
) -> None:
    payload = _sample_overpass_payload()
    requests_made: list[tuple[str, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "VoyageTravelPlanner-WikidataEnricher" in request.headers.get("user-agent", "")
        params = dict(request.url.params)
        requests_made.append((request.url.host, params))

        if request.url.host == "en.wikipedia.org":
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "1": {
                                "title": "Palace of the Parliament",
                                "pageprops": {"wikibase_item": "Q190373"},
                            }
                        }
                    }
                },
            )

        if params.get("props") == "sitelinks|claims":
            return httpx.Response(
                200,
                json={
                    "entities": {
                        "Q1260679": {
                            "id": "Q1260679",
                            "sitelinks": {
                                "enwiki": {"title": "National Museum of Art of Romania"},
                                "rowiki": {"title": "Muzeul Național de Artă al României"},
                                "commonswiki": {"title": "Category:MNAR"},
                            },
                            "claims": {
                                "P31": [
                                    {
                                        "mainsnak": {
                                            "datavalue": {"value": {"id": "Q207694"}},
                                        }
                                    }
                                ],
                                "P18": [
                                    {
                                        "mainsnak": {
                                            "datavalue": {"value": "Royal_Palace_Bucharest.jpg"},
                                        }
                                    }
                                ],
                            },
                        },
                        "Q190373": {
                            "id": "Q190373",
                            "sitelinks": {
                                "enwiki": {"title": "Palace of the Parliament"},
                                "frwiki": {"title": "Palais du Parlement"},
                                "dewiki": {"title": "Parlamentspalast"},
                                "rowiki": {"title": "Palatul Parlamentului"},
                                "commonswiki": {"title": "Category:Palace"},
                            },
                            "claims": {
                                "P31": [
                                    {
                                        "mainsnak": {
                                            "datavalue": {"value": {"id": "Q16560"}},
                                        }
                                    }
                                ],
                                "P18": [
                                    {
                                        "mainsnak": {
                                            "datavalue": {"value": "Palace_of_Parliament.jpg"},
                                        }
                                    }
                                ],
                            },
                        },
                        "Q914184": {
                            "id": "Q914184",
                            "sitelinks": {
                                "enwiki": {"title": "Stavropoleos Monastery"},
                                "rowiki": {"title": "Biserica Stavropoleos"},
                            },
                            "claims": {
                                "P31": [
                                    {
                                        "mainsnak": {
                                            "datavalue": {"value": {"id": "Q44613"}},
                                        }
                                    }
                                ],
                            },
                        },
                    }
                },
            )

        if params.get("props") == "labels":
            return httpx.Response(
                200,
                json={
                    "entities": {
                        "Q207694": {"id": "Q207694", "labels": {"en": {"value": "art museum"}}},
                        "Q16560": {"id": "Q16560", "labels": {"en": {"value": "palace"}}},
                        "Q44613": {"id": "Q44613", "labels": {"en": {"value": "monastery"}}},
                    }
                },
            )

        raise AssertionError(f"Unexpected request: {request.url}")

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        wikidata_payload = load_or_fetch_wikidata(
            "bucharest",
            payload["elements"],
            cache_dir=tmp_path,
            client=client,
            delay_seconds=0.0,
        )

    assert len(requests_made) == 3
    assert (tmp_path / "bucharest.json").exists()

    # Second run must read from cache and make zero network calls.
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Network should not be called on cache hit: {request.url}")

    with httpx.Client(transport=httpx.MockTransport(fail_if_called)) as no_net_client:
        cached = load_or_fetch_wikidata(
            "bucharest",
            payload["elements"],
            cache_dir=tmp_path,
            client=no_net_client,
            delay_seconds=0.0,
        )
    assert cached == wikidata_payload

    bounds = get_destination_bounds("bucharest")
    result = build_sight_candidates(bounds, payload, cached)

    assert result.raw_element_count == 5
    assert result.wiki_linked_count == 3
    assert len(result.candidates) == 3
    # Sorted by edition_count descending (Palace has 4, Museum and Monastery have 2).
    assert result.candidates[0].poi.name == "Palace of the Parliament"
    assert result.candidates[0].edition_count == 4
    assert result.candidates[0].poi.wikidata_id == "Q190373"
    assert result.candidates[0].wikidata_type_labels == ["palace"]
    assert result.candidates[0].commons_image_filename == "Palace_of_Parliament.jpg"
    assert (
        result.candidates[0].poi.wikipedia_url
        == "https://en.wikipedia.org/wiki/Palace_of_the_Parliament"
    )

    by_name = {c.poi.name: c for c in result.candidates}
    assert by_name["National Museum of Art of Romania"].raw_osm_tags["museum"] == "art"
    assert by_name["National Museum of Art of Romania"].wikidata_type_labels == ["art museum"]
    assert by_name["Stavropoleos Monastery"].poi.category == "landmark"
    assert by_name["Stavropoleos Monastery"].wikidata_type_labels == ["monastery"]

    for candidate in result.candidates:
        assert candidate.poi.wikidata_id is not None or candidate.poi.wikipedia_url is not None
        assert candidate.poi.category not in {"restaurant", "cafe", "nightlife"}
        assert candidate.poi.source == "openstreetmap_overpass"
        assert candidate.poi.source_id == f"{candidate.poi.osm_type}/{candidate.poi.osm_id}"
        assert json.dumps(candidate.poi.source_tags)


def test_build_sight_candidates_drops_non_place_exhibits_and_dedupes_wikidata_id() -> None:
    bounds = get_destination_bounds("bucharest")
    overpass = {
        "destination_slug": "bucharest",
        "elements": [
            {
                "type": "node",
                "id": 10,
                "lat": 44.47,
                "lon": 26.10,
                "tags": {
                    "name": "MiG-29 SNIPER",
                    "tourism": "attraction",
                    "historic": "aircraft",
                    "wikidata": "Q167277",
                },
            },
            {
                "type": "node",
                "id": 11,
                "lat": 44.45,
                "lon": 26.10,
                "tags": {
                    "name": "Bust of Writer",
                    "tourism": "artwork",
                    "wikidata": "Q999",
                },
            },
            {
                "type": "way",
                "id": 20,
                "center": {"lat": 44.4317, "lon": 26.0992},
                "tags": {
                    "name": "Stavropoleos Monastery",
                    "tourism": "attraction",
                    "wikidata": "Q914184",
                },
            },
            {
                "type": "way",
                "id": 21,
                "center": {"lat": 44.4318, "lon": 26.0993},
                "tags": {
                    "name": "Biserica Stavropoleos",
                    "amenity": "place_of_worship",
                    "wikidata": "Q914184",
                },
            },
        ],
    }
    wikidata = {
        "resolved_wikipedia_qids": {},
        "entities": {
            "Q167277": {
                "sitelinks": {"enwiki": {"title": "MiG-29"}},
                "edition_count": 71,
                "p31_ids": ["Q15056993"],
            },
            "Q999": {
                "sitelinks": {"enwiki": {"title": "Writer"}},
                "edition_count": 50,
                "p31_ids": ["Q5"],
            },
            "Q914184": {
                "sitelinks": {"enwiki": {"title": "Stavropoleos Monastery"}},
                "edition_count": 16,
                "p31_ids": ["Q44613"],
            },
        },
        "p31_labels": {
            "Q15056993": "aircraft family",
            "Q5": "human",
            "Q44613": "monastery",
        },
    }

    res = build_sight_candidates(bounds, overpass, wikidata)
    assert len(res.candidates) == 1
    assert res.candidates[0].poi.wikidata_id == "Q914184"
    assert res.dropped_counts["excluded_non_place"] == 2
    assert res.dropped_counts["duplicate_wikidata_id"] == 1
