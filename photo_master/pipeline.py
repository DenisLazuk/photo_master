"""Pipeline orchestration: scan, analyze, cluster, enrich and sync.

Every step reads/writes the SQLite cache and is idempotent. Analyzers run on
locally cached thumbnails downloaded from Immich.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from tqdm import tqdm

from .analyzers import blurry, dark, document, meme, screenshot
from .analyzers.aesthetic import AestheticScorer
from .analyzers.duplicates import DupCandidate, best_copy, group_duplicates, phash
from .analyzers.ocr import extract_text, ocr_available
from .cluster.trips import TripPhoto, segment_trips
from .config import Settings
from .db import Cache
from .geo.enrich import geo_labels, reverse_geocode
from .imaging import load_bgr, load_gray, load_pil, save_bytes
from .immich import ImmichClient
from .sync import sync_albums, sync_country_albums, sync_tags

THUMBS_DIR = Path("photo_master_thumbs")


# -- helpers ---------------------------------------------------------------


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _asset_to_meta(asset: dict[str, Any], thumb_path: str) -> dict[str, Any]:
    exif = asset.get("exifInfo") or {}
    return {
        "id": asset["id"],
        "original_file_name": asset.get("originalFileName"),
        "date_time_original": exif.get("dateTimeOriginal") or asset.get("fileCreatedAt"),
        "file_created_at": asset.get("fileCreatedAt"),
        "width": exif.get("exifImageWidth"),
        "height": exif.get("exifImageHeight"),
        "file_size": exif.get("fileSizeInByte"),
        "make": exif.get("make"),
        "model": exif.get("model"),
        "latitude": exif.get("latitude"),
        "longitude": exif.get("longitude"),
        "city": exif.get("city"),
        "state": exif.get("state"),
        "country": exif.get("country"),
        "exif_json": None,
        "thumb_path": thumb_path,
    }


# -- steps -----------------------------------------------------------------


def run_scan(
    settings: Settings, cache: Cache, client: ImmichClient, *, force: bool = False
) -> dict[str, int]:
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    fetched = 0
    skipped = 0
    for asset in tqdm(client.iter_assets(), desc="scan", unit="asset"):
        if asset.get("type") != "IMAGE":
            continue
        asset_id = asset["id"]
        thumb_path = THUMBS_DIR / f"{asset_id}.jpg"
        if not force and cache.has_asset(asset_id) and thumb_path.is_file():
            skipped += 1
            continue
        try:
            data = client.get_thumbnail(asset_id, size=settings.thumbnail_size)
            save_bytes(data, thumb_path)
        except Exception:  # noqa: BLE001 - keep scanning other assets
            continue
        cache.upsert_asset_meta(_asset_to_meta(asset, str(thumb_path)))
        fetched += 1
    return {"fetched": fetched, "skipped": skipped}


def run_classify(settings: Settings, cache: Cache) -> dict[str, int]:
    counts: Counter[str] = Counter()
    has_ocr = ocr_available()
    rows = list(cache.iter_assets("blur_var IS NULL OR is_screenshot IS NULL"))
    for row in tqdm(rows, desc="classify", unit="img"):
        thumb = row["thumb_path"]
        if not thumb or not Path(thumb).is_file():
            continue
        gray = load_gray(thumb)
        if gray is None:
            continue

        blur_var = blurry.blur_variance(gray)
        mean_luma = dark.mean_luminance(gray)

        bgr = load_bgr(thumb)
        ocr_len = 0
        if has_ocr:
            pil = load_pil(thumb)
            if pil is not None:
                ocr_len = len(extract_text(pil).strip())

        is_shot = screenshot.is_screenshot(
            file_name=row["original_file_name"],
            make=row["make"],
            model=row["model"],
            width=row["width"] or 0,
            height=row["height"] or 0,
        )
        is_doc = document.is_document(bgr, ocr_len)
        has_camera = bool((row["make"] or "").strip() or (row["model"] or "").strip())
        is_meme = meme.is_meme(
            ocr_text_len=ocr_len, has_camera=has_camera, is_document=is_doc
        )

        cache.set_metrics(
            row["id"],
            blur_var=blur_var,
            mean_luma=mean_luma,
            ocr_text_len=ocr_len,
            is_screenshot=int(is_shot),
            is_document=int(is_doc),
            is_meme=int(is_meme),
        )

        if blurry.is_blurry(blur_var, settings.blur_threshold):
            cache.add_label(row["id"], "quality/blurry")
            counts["quality/blurry"] += 1
        if dark.is_dark(mean_luma, settings.dark_threshold):
            cache.add_label(row["id"], "quality/dark")
            counts["quality/dark"] += 1
        if is_shot:
            cache.add_label(row["id"], "type/screenshot")
            counts["type/screenshot"] += 1
        if is_doc:
            cache.add_label(row["id"], "type/document")
            counts["type/document"] += 1
        if is_meme:
            cache.add_label(row["id"], "type/meme")
            counts["type/meme"] += 1

    counts["ocr"] = 1 if has_ocr else 0
    return dict(counts)


def run_dedupe(settings: Settings, cache: Cache) -> dict[str, int]:
    # Ensure every asset has a perceptual hash.
    for row in tqdm(
        list(cache.iter_assets("phash IS NULL")), desc="phash", unit="img"
    ):
        thumb = row["thumb_path"]
        if not thumb or not Path(thumb).is_file():
            continue
        pil = load_pil(thumb)
        if pil is None:
            continue
        cache.set_metrics(row["id"], phash=phash(pil))

    candidates = [
        DupCandidate(
            asset_id=row["id"],
            phash=row["phash"],
            width=row["width"] or 0,
            height=row["height"] or 0,
            file_size=row["file_size"] or 0,
            blur_var=row["blur_var"] or 0.0,
        )
        for row in cache.iter_assets("phash IS NOT NULL")
    ]

    groups = group_duplicates(candidates, settings.dup_hash_distance)
    dup_count = 0
    for gid, group in enumerate(groups, start=1):
        keep = best_copy(group)
        for cand in group:
            is_best = cand.asset_id == keep.asset_id
            cache.set_metrics(
                cand.asset_id, dup_group=gid, dup_is_best=int(is_best)
            )
            if not is_best:
                cache.add_label(cand.asset_id, "duplicate")
                dup_count += 1
    return {"groups": len(groups), "duplicates": dup_count}


def run_trips(settings: Settings, cache: Cache) -> dict[str, int]:
    photos: list[TripPhoto] = []
    for row in cache.iter_assets("date_time_original IS NOT NULL"):
        taken = _parse_dt(row["date_time_original"])
        if taken is None:
            continue
        photos.append(
            TripPhoto(
                asset_id=row["id"],
                taken_at=taken,
                latitude=row["latitude"],
                longitude=row["longitude"],
            )
        )

    trips = segment_trips(
        photos,
        time_gap_hours=settings.trip_time_gap_hours,
        geo_gap_km=settings.trip_geo_gap_km,
        min_photos=settings.trip_min_photos,
    )

    cache.reset_trips()
    for trip_id, trip in enumerate(trips, start=1):
        places = Counter()
        for p in trip.photos:
            row = cache.get_asset(p.asset_id)
            if row is None:
                continue
            place = ", ".join(
                x for x in (row["city"], row["country"]) if x
            )
            if place:
                places[place] += 1
        where = places.most_common(1)[0][0] if places else "Unknown location"
        span = f"{trip.start.date()} - {trip.end.date()}"
        name = f"Trip: {where} ({span})"
        cache.upsert_trip(trip_id, name)
        for p in trip.photos:
            cache.set_metrics(p.asset_id, trip_id=trip_id)

    return {"trips": len(trips)}


def run_aesthetic(settings: Settings, cache: Cache) -> dict[str, int]:
    scorer = AestheticScorer.maybe_create(settings.aesthetic_model_path)
    if scorer is None:
        return {"skipped": 1}
    scored = 0
    for row in tqdm(
        list(cache.iter_assets("aesthetic IS NULL")), desc="aesthetic", unit="img"
    ):
        thumb = row["thumb_path"]
        if not thumb or not Path(thumb).is_file():
            continue
        pil = load_pil(thumb)
        if pil is None:
            continue
        score = scorer.score(pil)
        cache.set_metrics(row["id"], aesthetic=score)
        if score >= 7.0:
            cache.add_label(row["id"], "aesthetic/high")
        elif score <= 4.0:
            cache.add_label(row["id"], "aesthetic/low")
        scored += 1
    return {"scored": scored}


def run_geo(settings: Settings, cache: Cache) -> dict[str, int]:
    tagged = 0
    for row in cache.iter_assets():
        country, city = row["country"], row["city"]
        if not country and not city:
            country, city = reverse_geocode(row["latitude"], row["longitude"])
        labels = geo_labels(country, city)
        for label in labels:
            cache.add_label(row["id"], label)
        if labels:
            tagged += 1
    return {"tagged": tagged}


def run_sync_countries(
    settings: Settings, cache: Cache, client: ImmichClient
) -> dict[str, int]:
    return sync_country_albums(
        client, cache, min_photos=settings.country_min_photos
    )


def run_sync(
    settings: Settings, cache: Cache, client: ImmichClient
) -> dict[str, Any]:
    tags = sync_tags(client, cache)
    albums = sync_albums(client, cache)
    countries = run_sync_countries(settings, cache, client)
    return {"tags": tags, "albums": albums, "countries": countries}
