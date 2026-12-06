"""Offline unit tests for VOY-139 image resizing, attribution, and idempotent upload."""

from __future__ import annotations

import io
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data.images.image_store import (  # noqa: E402
    GOOGLE_IMAGE_ATTRIBUTION,
    build_storage_object_path,
    populate_picked_poi_images,
    process_image_to_webp,
)
from data.importers.google_maps_importer import GOOGLE_MAPS_SOURCE  # noqa: E402
from data.normalization.poi_normalizer import NormalizedPOI  # noqa: E402


def _make_sample_jpeg(width: int, height: int) -> bytes:
    img = Image.new("RGB", (width, height), color=(23, 79, 89))
    exif = Image.Exif()
    exif[0x010F] = "VoyageTestCamera"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    return buf.getvalue()


@dataclass
class _FakeBucketMeta:
    name: str
    public: bool = True


class _FakeStorageBucket:
    def __init__(self, store: dict[str, bytes], bucket: str) -> None:
        self._store = store
        self._bucket = bucket

    def upload(self, *, path: str, file: bytes, file_options: dict[str, Any]) -> dict[str, str]:
        assert file_options["content-type"] == "image/webp"
        assert file_options["upsert"] == "true"
        self._store[path] = file
        return {"path": path}

    def get_public_url(self, path: str) -> str:
        return f"https://example.supabase.co/storage/v1/object/public/{self._bucket}/{path}"

    def list(self, prefix: str, _options: dict[str, Any] | None = None) -> list[dict[str, str]]:
        prefix_slash = f"{prefix}/"
        return [
            {"name": key[len(prefix_slash) :]}
            for key in self._store
            if key.startswith(prefix_slash)
        ]


class _FakeSupabaseStorage:
    def __init__(self) -> None:
        self.buckets: dict[str, dict[str, bytes]] = {}
        self.create_calls: int = 0

    def list_buckets(self) -> list[_FakeBucketMeta]:
        return [_FakeBucketMeta(name=name) for name in self.buckets]

    def create_bucket(self, name: str, *, options: dict[str, Any]) -> None:
        assert options["public"] is True
        self.buckets[name] = {}
        self.create_calls += 1

    def from_(self, name: str) -> _FakeStorageBucket:
        return _FakeStorageBucket(self.buckets[name], name)


class _FakeSupabaseClient:
    def __init__(self) -> None:
        self.storage = _FakeSupabaseStorage()


def _make_poi(
    *,
    source: str,
    source_id: str,
    osm_type: str | None = None,
    osm_id: int | None = None,
    source_tags: dict[str, Any] | None = None,
) -> NormalizedPOI:
    return NormalizedPOI(
        destination_slug="bucharest",
        osm_type=osm_type,
        osm_id=osm_id,
        source_id=source_id,
        name="Test Place",
        category="landmark" if source == "openstreetmap_overpass" else "restaurant",
        interest_tags=[],
        latitude=44.43,
        longitude=26.10,
        description=None,
        admission_cost_eur=None,
        admission_fee_status="unknown",
        opening_hours=None,
        website=None,
        visit_duration_minutes=60,
        indoor_outdoor="outdoor",
        source=source,
        source_attribution="Attribution",
        source_imported_at="2026-12-03T12:00:00+00:00",
        source_tags=source_tags or {},
        curated_estimates={},
    )


def test_build_storage_object_path_replaces_slashes_with_dashes() -> None:
    assert (
        build_storage_object_path("paris", "openstreetmap_overpass", "way/5013364")
        == "paris/openstreetmap_overpass-way-5013364.webp"
    )
    assert (
        build_storage_object_path("bucharest", "google_maps", "ChIJcarucubere1")
        == "bucharest/google_maps-ChIJcarucubere1.webp"
    )


def test_process_image_to_webp_resizes_strips_exif_and_rejects_corrupt_bytes() -> None:
    raw_large = _make_sample_jpeg(1280, 960)
    webp_bytes = process_image_to_webp(raw_large)

    with Image.open(io.BytesIO(webp_bytes)) as out:
        assert out.format == "WEBP"
        assert out.width == 640
        assert out.height == 480
        assert not out.getexif()

    # Small image is converted to WebP without upscaling.
    raw_small = _make_sample_jpeg(320, 200)
    small_webp = process_image_to_webp(raw_small)
    with Image.open(io.BytesIO(small_webp)) as out:
        assert out.format == "WEBP"
        assert out.width == 320
        assert out.height == 200

    with pytest.raises(ValueError, match="not a valid image"):
        process_image_to_webp(b"<html><body>Not an image</body></html>")


def test_populate_picked_poi_images_handles_commons_google_failures_and_idempotency() -> None:
    sample_jpg = _make_sample_jpeg(900, 600)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "commons.wikimedia.org" and request.url.path == "/w/api.php":
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "42": {
                                "title": "File:Palace.jpg",
                                "imageinfo": [
                                    {
                                        "thumburl": "https://upload.wikimedia.org/thumb/Palace.jpg",
                                        "extmetadata": {
                                            "Artist": {
                                                "value": (
                                                    '<a href="https://example.org">'
                                                    "Jane Doe</a>"
                                                )
                                            },
                                            "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                        },
                                    }
                                ],
                            }
                        }
                    }
                },
            )
        if request.url.host == "upload.wikimedia.org":
            return httpx.Response(200, content=sample_jpg)
        if request.url.host == "lh5.googleusercontent.com":
            return httpx.Response(200, content=sample_jpg)
        if request.url.host == "broken.example.com":
            return httpx.Response(404)
        raise AssertionError(f"Unexpected URL: {request.url}")

    sight = _make_poi(
        source="openstreetmap_overpass",
        source_id="way/5013364",
        osm_type="way",
        osm_id=5013364,
        source_tags={"commons_image_filename": "Palace.jpg"},
    )
    google_ok = _make_poi(
        source=GOOGLE_MAPS_SOURCE,
        source_id="ChIJgood",
        source_tags={"thumbnail": "https://lh5.googleusercontent.com/p/photo1"},
    )
    google_broken = _make_poi(
        source=GOOGLE_MAPS_SOURCE,
        source_id="ChIJbroken",
        source_tags={"thumbnail": "https://broken.example.com/missing.jpg"},
    )
    no_image = _make_poi(
        source=GOOGLE_MAPS_SOURCE,
        source_id="ChIJnone",
        source_tags={},
    )

    fake_sb = _FakeSupabaseClient()
    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        stats1 = populate_picked_poi_images(
            [sight, google_ok, google_broken, no_image],
            http_client=http_client,
            supabase_client=fake_sb,
            delay_seconds=0.0,
        )
        # Running a second time must not create duplicate bucket or duplicate files.
        stats2 = populate_picked_poi_images(
            [sight, google_ok, google_broken, no_image],
            http_client=http_client,
            supabase_client=fake_sb,
            delay_seconds=0.0,
        )

    assert stats1.uploaded == 2
    assert stats1.failed == 1
    assert stats1.skipped_no_source == 1
    assert stats2.uploaded == 0
    assert stats2.reused_existing == 2
    assert fake_sb.storage.create_calls == 1
    assert sorted(fake_sb.storage.buckets["poi-images"]) == [
        "bucharest/google_maps-ChIJgood.webp",
        "bucharest/openstreetmap_overpass-way-5013364.webp",
    ]

    assert (
        sight.image_url
        == "https://example.supabase.co/storage/v1/object/public/poi-images/"
        "bucharest/openstreetmap_overpass-way-5013364.webp"
    )
    assert sight.image_attribution == "Jane Doe, CC BY-SA 4.0 (Wikimedia Commons)"
    assert google_ok.image_url is not None
    assert google_ok.image_attribution == GOOGLE_IMAGE_ATTRIBUTION
    assert google_broken.image_url is None
    assert google_broken.image_attribution is None
    assert no_image.image_url is None
