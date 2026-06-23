"""Push trip clusters and per-country groupings to Immich as albums."""

from __future__ import annotations

from ..db import Cache
from ..immich import ImmichClient

# Friendlier (Russian) names for the countries that show up most in this
# library. Anything not listed falls back to the EXIF country string as-is.
_COUNTRY_NAMES = {
    "Russian Federation": "Россия",
    "Russia": "Россия",
    "Belarus": "Беларусь",
    "Georgia": "Грузия",
    "Lithuania": "Литва",
    "Türkiye": "Турция",
    "Turkey": "Турция",
}


def _country_album_name(country: str) -> str:
    country = country.strip()
    return _COUNTRY_NAMES.get(country, country)


def _upsert_album(
    client: ImmichClient,
    existing: dict[str, str],
    name: str,
    asset_ids: list[str],
) -> str:
    """Add assets to the album named ``name``, creating it if needed.

    ``existing`` maps album name -> id and is updated in place so repeated
    calls within one run reuse a freshly created album. Adding assets is
    idempotent on the Immich side, so re-runs never duplicate albums.
    """
    album_id = existing.get(name)
    if album_id is None:
        album_id = client.create_album(name, asset_ids)
        existing[name] = album_id
    else:
        client.add_to_album(album_id, asset_ids)
    return album_id


def sync_country_albums(
    client: ImmichClient, cache: Cache, *, min_photos: int = 1
) -> dict[str, int]:
    """Create/update one album per country and add that country's photos.

    Idempotent: albums are matched by name against Immich, so re-running adds
    only new assets to the existing album instead of creating duplicates.

    Returns {album_name: asset_count}.
    """
    by_country: dict[str, list[str]] = {}
    for row in cache.iter_assets("country IS NOT NULL AND TRIM(country) != ''"):
        name = _country_album_name(row["country"])
        by_country.setdefault(name, []).append(row["id"])

    existing = {a["albumName"]: a["id"] for a in client.list_albums()}

    summary: dict[str, int] = {}
    for name, asset_ids in by_country.items():
        if len(asset_ids) < min_photos:
            continue
        _upsert_album(client, existing, name, asset_ids)
        summary[name] = len(asset_ids)
    return summary


def sync_albums(client: ImmichClient, cache: Cache) -> dict[str, int]:
    """Create/update one album per trip and add its assets.

    Albums are matched by name against Immich, so re-running the pipeline
    reuses an existing trip album instead of creating a duplicate.

    Returns {album_name: asset_count}.
    """
    existing = {a["albumName"]: a["id"] for a in client.list_albums()}

    summary: dict[str, int] = {}
    for trip in cache.iter_trips():
        asset_ids = [
            row["id"]
            for row in cache.iter_assets("trip_id = ?", (trip["trip_id"],))
        ]
        if not asset_ids:
            continue
        album_id = _upsert_album(client, existing, trip["name"], asset_ids)
        cache.set_album_id(trip["trip_id"], album_id)
        summary[trip["name"]] = len(asset_ids)
    return summary
