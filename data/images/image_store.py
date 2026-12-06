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
COMMONS_BATCH_SIZE = 50

COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
COMMONS_FILEPATH_TEMPLATE = "https://commons.wikimedia.org/wiki/Special:FilePath/{filename}?width=640"
GOOGLE_IMAGE_ATTRIBUTION = "Photo via Google Maps"
USER_AGENT = (
    "VoyageTravelPlanner-ImageStore/1.0 "
    "(https://github.com/alexiadinca/Voyage; adrian_gecala@yahoo.com; educational project)"
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_UNSAFE_PATH_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(slots=True)
class ImageSyncStats:
    """Counters summarizing image processing for a batch of picked POIs."""

    uploaded: int = 0
    reused_existing: int = 0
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


def _http_get_with_retry(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, str] | None = None,
    max_retries: int = 4,
    base_delay: float = 1.0,
) -> httpx.Response:
    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=True,
            )
            if response.status_code in {429, 502, 503, 504}:
                retry_after = response.headers.get("retry-after")
                if retry_after and retry_after.isdigit():
                    wait = min(30.0, float(retry_after))
                else:
                    wait = min(20.0, base_delay * (2 ** (attempt - 1)))
                LOGGER.warning(
                    "HTTP %s for %s (attempt %s/%s). Retrying in %.1fs.",
                    response.status_code,
                    url,
                    attempt,
                    max_retries,
                    wait,
                )
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError:
            raise
        except httpx.TransportError as exc:
            last_error = exc
            if attempt < max_retries:
                time.sleep(min(20.0, base_delay * (2 ** (attempt - 1))))
    if last_error is not None:
        raise last_error
    raise httpx.HTTPStatusError(
        f"Repeated rate-limit or server errors for {url}",
        request=httpx.Request("GET", url),
        response=httpx.Response(429),
    )


def _extract_page_image_info(page: dict[str, Any]) -> tuple[str | None, str]:
    infos = page.get("imageinfo")
    if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
        return None, format_commons_attribution(None, None)
    info = infos[0]
    download_url = info.get("thumburl") or info.get("url")
    ext = info.get("extmetadata", {}) if isinstance(info.get("extmetadata"), dict) else {}
    artist = strip_html_text(
        ext.get("Artist", {}).get("value") if isinstance(ext.get("Artist"), dict) else None
    )
    license_short = strip_html_text(
        ext.get("LicenseShortName", {}).get("value")
        if isinstance(ext.get("LicenseShortName"), dict)
        else None
    )
    return (str(download_url) if download_url else None), format_commons_attribution(
        artist, license_short
    )


def fetch_commons_image_info_batch(
    filenames: list[str],
    *,
    client: httpx.Client,
    delay_seconds: float = 0.5,
) -> dict[str, tuple[str | None, str]]:
    """Fetch 640px download URLs and credits for up to 50 Commons files per API request."""
    unique_names: list[str] = []
    seen: set[str] = set()
    for name in filenames:
        cleaned = name.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            unique_names.append(cleaned)

    results: dict[str, tuple[str | None, str]] = {}
    batches = [
        unique_names[idx : idx + COMMONS_BATCH_SIZE]
        for idx in range(0, len(unique_names), COMMONS_BATCH_SIZE)
    ]

    for batch_idx, batch in enumerate(batches):
        title_to_originals: dict[str, list[str]] = {}
        query_titles: list[str] = []
        for orig in batch:
            req_title = f"File:{orig.replace(' ', '_')}"
            query_titles.append(req_title)
            title_to_originals.setdefault(req_title, []).append(orig)
            title_to_originals.setdefault(f"File:{orig.replace('_', ' ')}", []).append(orig)

        response = _http_get_with_retry(
            client,
            COMMONS_API_URL,
            params={
                "action": "query",
                "titles": "|".join(query_titles),
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": str(MAX_WIDTH_PX),
                "redirects": "1",
                "format": "json",
            },
            base_delay=max(1.0, delay_seconds * 2),
        )
        payload = response.json()
        query = payload.get("query", {})
        if not isinstance(query, dict):
            continue

        normalized_map = {
            str(item["from"]): str(item["to"])
            for item in query.get("normalized", [])
            if isinstance(item, dict) and "from" in item and "to" in item
        }
        redirect_map = {
            str(item["from"]): str(item["to"])
            for item in query.get("redirects", [])
            if isinstance(item, dict) and "from" in item and "to" in item
        }

        by_resolved_title: dict[str, tuple[str | None, str]] = {}
        pages = query.get("pages", {})
        if isinstance(pages, dict):
            for page in pages.values():
                if not isinstance(page, dict) or "missing" in page:
                    continue
                title = page.get("title")
                info_tuple = _extract_page_image_info(page)
                if isinstance(title, str):
                    by_resolved_title[title] = info_tuple
                elif len(batch) == 1:
                    by_resolved_title[query_titles[0]] = info_tuple

        for orig in batch:
            req_title = f"File:{orig.replace(' ', '_')}"
            step1 = normalized_map.get(req_title, req_title)
            step2 = redirect_map.get(step1, step1)
            matched = (
                by_resolved_title.get(step2)
                or by_resolved_title.get(step1)
                or by_resolved_title.get(req_title)
                or by_resolved_title.get(f"File:{orig.replace('_', ' ')}")
            )
            if matched is not None:
                url, attribution = matched
                if url is None:
                    url = COMMONS_FILEPATH_TEMPLATE.format(filename=quote(orig.replace(" ", "_")))
                results[orig] = (url, attribution)
            else:
                results[orig] = (None, format_commons_attribution(None, None))

        if batch_idx + 1 < len(batches) and delay_seconds > 0:
            time.sleep(delay_seconds)

    return results


def fetch_commons_image_info(
    filename: str,
    *,
    client: httpx.Client,
) -> tuple[str | None, str]:
    """Fetch 640px download URL, author, and licence for a single Wikimedia Commons file."""
    batch = fetch_commons_image_info_batch([filename], client=client, delay_seconds=0.0)
    return batch.get(filename.strip(), (None, format_commons_attribution(None, None)))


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


def _list_existing_objects(
    supabase_client: Any,
    destination_slug: str,
    *,
    bucket: str = DEFAULT_BUCKET,
) -> set[str]:
    storage_bucket = supabase_client.storage.from_(bucket)
    list_fn = getattr(storage_bucket, "list", None)
    if not callable(list_fn):
        return set()
    try:
        items = list_fn(destination_slug, {"limit": 500})
    except Exception:
        return set()
    existing: set[str] = set()
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"]:
                existing.add(f"{destination_slug}/{item['name']}")
    return existing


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


def _get_public_url(
    supabase_client: Any,
    object_path: str,
    *,
    bucket: str = DEFAULT_BUCKET,
) -> str:
    return str(supabase_client.storage.from_(bucket).get_public_url(object_path)).rstrip("?")


def fetch_and_store_poi_image(
    poi: NormalizedPOI,
    *,
    http_client: httpx.Client,
    supabase_client: Any,
    bucket: str = DEFAULT_BUCKET,
    commons_info_cache: dict[str, tuple[str | None, str]] | None = None,
) -> tuple[str | None, str | None]:
    """Fetch, resize to 640px WebP, and upload one image for a picked POI.

    Never raises on download/decode/upload failures; returns (None, None) instead.
    """
    try:
        source_tags = poi.source_tags if isinstance(poi.source_tags, dict) else {}
        if poi.source == GOOGLE_MAPS_SOURCE:
            thumb = source_tags.get("thumbnail")
            if not isinstance(thumb, str) or not thumb.startswith(("http://", "https://")):
                return None, None
            download_url = thumb.strip()
            attribution = GOOGLE_IMAGE_ATTRIBUTION
        else:
            commons_filename = source_tags.get("commons_image_filename")
            if not isinstance(commons_filename, str) or not commons_filename.strip():
                return None, None
            cleaned_name = commons_filename.strip()
            if commons_info_cache is not None and cleaned_name in commons_info_cache:
                download_url, attribution = commons_info_cache[cleaned_name]
            else:
                download_url, attribution = fetch_commons_image_info(
                    cleaned_name,
                    client=http_client,
                )
            if not download_url:
                return None, None

        response = _http_get_with_retry(http_client, download_url, max_retries=4, base_delay=1.0)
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
    delay_seconds: float = 0.5,
    skip_existing: bool = True,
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

    existing_objects: set[str] = set()
    if skip_existing:
        for slug in sorted({poi.destination_slug for poi in pois}):
            existing_objects.update(_list_existing_objects(active_supabase, slug, bucket=bucket))

    commons_filenames = [
        str(poi.source_tags["commons_image_filename"]).strip()
        for poi in pois
        if poi.source != GOOGLE_MAPS_SOURCE
        and isinstance(poi.source_tags, dict)
        and isinstance(poi.source_tags.get("commons_image_filename"), str)
        and poi.source_tags["commons_image_filename"].strip()
    ]

    owns_http = http_client is None
    active_http = http_client or httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT})
    try:
        commons_info_cache: dict[str, tuple[str | None, str]] = {}
        if commons_filenames:
            try:
                commons_info_cache = fetch_commons_image_info_batch(
                    commons_filenames,
                    client=active_http,
                    delay_seconds=delay_seconds,
                )
            except Exception as exc:
                LOGGER.warning("Batched Commons lookup failed: %s", exc.__class__.__name__)

        for idx, poi in enumerate(pois):
            source_tags = poi.source_tags if isinstance(poi.source_tags, dict) else {}
            is_google = poi.source == GOOGLE_MAPS_SOURCE
            has_source = (
                bool(source_tags.get("thumbnail"))
                if is_google
                else bool(source_tags.get("commons_image_filename"))
            )
            if not has_source:
                stats.skipped_no_source += 1
                continue

            object_path = build_storage_object_path(poi.destination_slug, poi.source, poi.source_id)
            if skip_existing and object_path in existing_objects:
                poi.image_url = _get_public_url(active_supabase, object_path, bucket=bucket)
                if is_google:
                    poi.image_attribution = GOOGLE_IMAGE_ATTRIBUTION
                else:
                    fname = str(source_tags["commons_image_filename"]).strip()
                    poi.image_attribution = commons_info_cache.get(
                        fname, (None, format_commons_attribution(None, None))
                    )[1]
                stats.reused_existing += 1
                continue

            public_url, attribution = fetch_and_store_poi_image(
                poi,
                http_client=active_http,
                supabase_client=active_supabase,
                bucket=bucket,
                commons_info_cache=commons_info_cache,
            )
            if public_url:
                poi.image_url = public_url
                poi.image_attribution = attribution
                existing_objects.add(object_path)
                stats.uploaded += 1
            else:
                stats.failed += 1

            if idx + 1 < len(pois) and delay_seconds > 0:
                time.sleep(delay_seconds if not is_google else min(0.1, delay_seconds))
    finally:
        if owns_http:
            active_http.close()

    return stats
