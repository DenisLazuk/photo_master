"""Push computed labels to Immich as tags."""

from __future__ import annotations

from ..db import Cache
from ..immich import ImmichClient


def sync_tags(client: ImmichClient, cache: Cache) -> dict[str, int]:
    """Create missing tags and assign unsynced labels.

    Returns {label: assets_assigned}. Idempotent: only labels not yet marked
    synced in the cache are pushed, and Immich tagging itself is idempotent.
    """
    pending = cache.labels_by_tag(synced=False)
    if not pending:
        return {}

    tag_ids = client.upsert_tags(list(pending))

    summary: dict[str, int] = {}
    for label, asset_ids in pending.items():
        tag_id = tag_ids.get(label)
        if not tag_id:
            continue
        client.tag_assets(tag_id, asset_ids)
        cache.mark_labels_synced(label, asset_ids)
        summary[label] = len(asset_ids)
    return summary
