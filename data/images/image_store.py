"""Download, resize to 640 px WebP, and upload picked POI images to Supabase Storage (VOY-139).

Only picked places receive an image; candidates do not. Missing or broken images leave
image_url empty and never block a place from being stored.
"""

from __future__ import annotations

import html
import io
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from dotenv import dotenv_values
from PIL import Image, ImageOps, UnidentifiedImageError

from data.importers.google_maps_importer import GOOGLE_MAPS_SOURCE
from data.normalization.poi_normalizer import NormalizedPOI

LOGGER = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BACKEND_ENV_PATH = REPO_ROOT / "backend" / ".env"

DEFAULT_BUCKET = "poi-images"
MAX_WIDTH_PX = 640
TARGET_MAX_BYTES = 60 * 1024
WEBP_QUALITY_STEPS: tuple[int, ...] = (82, 74, 66, 58, 50, 42)

COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
COMMONS_FILEPATH_TEMPLATE = "https://commons.wikimedia.org/wiki/Special:FilePath/{filename}?width=640"
GOOGLE_IMAGE_ATTRIBUTION = "Photo via Google Maps"
USER_AGENT = "VoyageTravelPlanner-ImageStore/1.0 (educational project; OpenStreetMap ODbL)"

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_UNSAFE_PATH_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(slots=True)
class ImageSyncStats:
    """Counters summarizing image processing for a batch of picked POIs."""

    uploaded: int = 0
    skipped_no_source: int = 0
    failed: int = 0


def build_storage_object_path(destination_slug: str, source: str, source_id: str) -> str:
    """Build deterministic storage path '{slug}/{source}-{source_id}.webp' with '/' -> '-'."""
    safe_slug = _UNSAFE_PATH_RE.sub("-", destination_slug.strip().lower()).strip("-")
    safe_source = _UNSAFE_PATH_RE.sub("-", source.strip()).strip("-")
    safe_id = source_id.strip().replace("/", "-")
    safe_id = _UNSAFE_PATH_RE.sub("-", safe_id).strip("-")
    if not safe_slug or not safe_source or not safe_id:
        raise ValueError("destination_slug, source, and source_id must be non-empty.")
    return f"{safe_slug}/{safe_source}-{safe_id}.webp"


def strip_html_text(raw: Any) -> str | None:
    """Strip HTML markup and collapse whitespace from Wikimedia metadata strings."""
    if not isinstance(raw, str):
        return None
    without_tags = _HTML_TAG_RE.sub(" ", raw)
    unescaped = html.unescape(without_tags)
    cleaned = " ".join(unescaped.split()).strip()
    return cleaned or None


def format_commons_attribution(artist: str | None, license_short: str | None) -> str:
    """Format Wikimedia Commons attribution string naming author and licence."""
    parts = [part for part in (artist, license_short) if part]
    if parts:
        return f"{', '.join(parts)} (Wikimedia Commons)"
    return "Wikimedia Commons"


def process_image_to_webp(
    raw_bytes: bytes,
    *,
    max_width: int = MAX_WIDTH_PX,
    target_bytes: int = TARGET_MAX_BYTES,
) -> bytes:
    """Validate, resize to at most max_width px wide, strip metadata, and encode as WebP."""
    if not raw_bytes:
        raise ValueError("Empty image payload.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            img = ImageOps.exif_transpose(opened)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                background = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                background.paste(rgba, mask=rgba.split()[-1])
                rgb = background
            else:
                rgb = img.convert("RGB")

            if rgb.width > max_width:
                new_height = max(1, round(rgb.height * (max_width / rgb.width)))
                rgb = rgb.resize((max_width, new_height), Image.Resampling.LANCZOS)

            # Copy pixels into a fresh Image so EXIF and other metadata are stripped cleanly.
            clean = Image.new("RGB", rgb.size)
            clean.paste(rgb)

            best_bytes: bytes | None = None
            for quality in WEBP_QUALITY_STEPS:
                buf = io.BytesIO()
                clean.save(buf, format="WEBP", quality=quality, method=6)
                encoded = buf.getvalue()
                best_bytes = encoded
                if len(encoded) <= target_bytes:
                    return encoded
            assert best_bytes is not None
            return best_bytes
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Downloaded payload is not a valid image.") from exc


def fetch_commons_image_info(
    filename: str,
    *,
    client: httpx.Client,
) -> tuple[str | None, str]:
    """Fetch 640px download URL, author, and licence from Wikimedia Commons."""
    normalized_name = filename.strip().replace(" ", "_")
    fallback_url = COMMONS_FILEPATH_TEMPLATE.format(filename=quote(normalized_name))
    response = client.get(
        COMMONS_API_URL,
        params={
            "action": "query",
            "titles": f"File:{normalized_name}",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": str(MAX_WIDTH_PX),
            "format": "json",
        },
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    payload = response.json()
    pages = payload.get("query", {}).get("pages", {})
    if not isinstance(pages, dict):
        return fallback_url, format_commons_attribution(None, None)

    for page in pages.values():
        if not isinstance(page, dict) or "missing" in page:
            continue
        infos = page.get("imageinfo")
        if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
            continue
        info = infos[0]
        download_url = info.get("thumburl") or info.get("url") or fallback_url
        ext = info.get("extmetadata", {}) if isinstance(info.get("extmetadata"), dict) else {}
        artist = strip_html_text(
            ext.get("Artist", {}).get("value") if isinstance(ext.get("Artist"), dict) else None
        )
        license_short = strip_html_text(
            ext.get("LicenseShortName", {}).get("value")
            if isinstance(ext.get("LicenseShortName"), dict)
            else None
        )
        return str(download_url), format_commons_attribution(artist, license_short)

    return None, format_commons_attribution(None, None)


def resolve_supabase_credentials(
    *,
    supabase_url: str | None = None,
    service_role_key: str | None = None,
    env_path: Path = DEFAULT_BACKEND_ENV_PATH,
) -> tuple[str, str]:
    """Read SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from args, env, or backend/.env."""
    env_values = dotenv_values(env_path) if env_path.exists() else {}
    url = supabase_url or os.environ.get("SUPABASE_URL") or env_values.get("SUPABASE_URL")
    key = (
        service_role_key
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or env_values.get("SUPABASE_SERVICE_ROLE_KEY")
    )
    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required to upload POI images."
        )
    return str(url), str(key)


def ensure_bucket_exists(
    supabase_client: Any,
    *,
    bucket: str = DEFAULT_BUCKET,
) -> None:
    """Create the public poi-images storage bucket if it does not already exist."""
    existing = {getattr(b, "name", None) for b in supabase_client.storage.list_buckets()}
    if bucket not in existing:
        supabase_client.storage.create_bucket(
            bucket,
            options={
                "public": True,
                "allowed_mime_types": ["image/webp"],
                "file_size_limit": 2_000_000,
            },
        )
        LOGGER.info("Created public Supabase Storage bucket '%s'.", bucket)


def upload_webp_idempotent(
    supabase_client: Any,
    object_path: str,
    webp_bytes: bytes,
    *,
    bucket: str = DEFAULT_BUCKET,
) -> str:
    """Upload WebP bytes with upsert=true and return the public URL."""
    storage_bucket = supabase_client.storage.from_(bucket)
    storage_bucket.upload(
        path=object_path,
        file=webp_bytes,
        file_options={"content-type": "image/webp", "upsert": "true"},
    )
    public_url = str(storage_bucket.get_public_url(object_path))
    return public_url.rstrip("?")


def _source_image_for_poi(
    poi: NormalizedPOI,
    *,
    http_client: httpx.Client,
) -> tuple[str | None, str | None]:
    source_tags = poi.source_tags if isinstance(poi.source_tags, dict) else {}
    if poi.source == GOOGLE_MAPS_SOURCE:
        thumb = source_tags.get("thumbnail")
        if isinstance(thumb, str) and thumb.startswith(("http://", "https://")):
            return thumb.strip(), GOOGLE_IMAGE_ATTRIBUTION
        return None, None

    commons_filename = source_tags.get("commons_image_filename")
    if isinstance(commons_filename, str) and commons_filename.strip():
        download_url, attribution = fetch_commons_image_info(
            commons_filename,
            client=http_client,
        )
        return download_url, attribution
    return None, None


def fetch_and_store_poi_image(
    poi: NormalizedPOI,
    *,
    http_client: httpx.Client,
    supabase_client: Any,
    bucket: str = DEFAULT_BUCKET,
) -> tuple[str | None, str | None]:
    """Fetch, resize to 640px WebP, and upload one image for a picked POI.

    Never raises on download/decode/upload failures; returns (None, None) instead.
    """
    try:
        download_url, attribution = _source_image_for_poi(poi, http_client=http_client)
        if not download_url:
            return None, None

        response = http_client.get(
            download_url,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )
        response.raise_for_status()
        webp_bytes = process_image_to_webp(response.content)
        object_path = build_storage_object_path(poi.destination_slug, poi.source, poi.source_id)
        public_url = upload_webp_idempotent(
            supabase_client,
            object_path,
            webp_bytes,
            bucket=bucket,
        )
        return public_url, attribution
    except Exception as exc:
        LOGGER.warning(
            "Image fetch/upload failed for %s (%s/%s): %s",
            poi.destination_slug,
            poi.source,
            poi.source_id,
            exc.__class__.__name__,
        )
        return None, None


def populate_picked_poi_images(
    pois: list[NormalizedPOI],
    *,
    http_client: httpx.Client | None = None,
    supabase_client: Any | None = None,
    bucket: str = DEFAULT_BUCKET,
    delay_seconds: float = 0.1,
) -> ImageSyncStats:
    """Download, resize, and upload images for picked POIs, updating them in place."""
    stats = ImageSyncStats()
    if not pois:
        return stats

    active_supabase = supabase_client
    if active_supabase is None:
        from supabase import create_client

        url, key = resolve_supabase_credentials()
        active_supabase = create_client(url, key)

    ensure_bucket_exists(active_supabase, bucket=bucket)

    owns_http = http_client is None
    active_http = http_client or httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT})
    try:
        for idx, poi in enumerate(pois):
            source_tags = poi.source_tags if isinstance(poi.source_tags, dict) else {}
            has_source = (
                bool(source_tags.get("thumbnail"))
                if poi.source == GOOGLE_MAPS_SOURCE
                else bool(source_tags.get("commons_image_filename"))
            )
            if not has_source:
                stats.skipped_no_source += 1
                continue

            public_url, attribution = fetch_and_store_poi_image(
                poi,
                http_client=active_http,
                supabase_client=active_supabase,
                bucket=bucket,
            )
            if public_url:
                poi.image_url = public_url
                poi.image_attribution = attribution
                stats.uploaded += 1
            else:
                stats.failed += 1

            if idx + 1 < len(pois) and delay_seconds > 0:
                time.sleep(delay_seconds)
    finally:
        if owns_http:
            active_http.close()

    return stats
