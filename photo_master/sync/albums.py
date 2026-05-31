"""Push trip clusters to Immich as albums."""

from __future__ import annotations

from ..db import Cache
from ..immich import ImmichClient


def sync_albums(client: ImmichClient, cache: Cache) -> dict[str, int]:
    """Create an album per unsynced trip and add its assets.

    Returns {album_name: asset_count}.
    """
    summary: dict[str, int] = {}
    for trip in cache.iter_trips():
        if trip["synced"]:
            continue
        asset_ids = [
            row["id"]
            for row in cache.iter_assets("trip_id = ?", (trip["trip_id"],))
        ]
        if not asset_ids:
            continue
        album_id = client.create_album(trip["name"], asset_ids)
        cache.set_album_id(trip["trip_id"], album_id)
        summary[trip["name"]] = len(asset_ids)
    return summary
