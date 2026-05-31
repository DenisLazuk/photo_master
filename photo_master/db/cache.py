"""SQLite cache for asset metadata, computed metrics and desired tags.

The cache makes every pipeline step idempotent: re-running a command only
recomputes what is missing and never re-pushes the same work blindly.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Any, Iterable, Iterator

_SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id                  TEXT PRIMARY KEY,
    original_file_name  TEXT,
    date_time_original  TEXT,
    file_created_at     TEXT,
    width               INTEGER,
    height              INTEGER,
    file_size           INTEGER,
    make                TEXT,
    model               TEXT,
    latitude            REAL,
    longitude           REAL,
    city                TEXT,
    state               TEXT,
    country             TEXT,
    exif_json           TEXT,
    thumb_path          TEXT,

    -- analyzer metrics (NULL = not computed yet)
    blur_var            REAL,
    mean_luma           REAL,
    phash               TEXT,
    aesthetic           REAL,
    ocr_text_len        INTEGER,
    is_screenshot       INTEGER,
    is_document         INTEGER,
    is_meme             INTEGER,

    -- grouping
    dup_group           INTEGER,
    dup_is_best         INTEGER,
    trip_id             INTEGER
);

CREATE TABLE IF NOT EXISTS labels (
    asset_id  TEXT NOT NULL,
    label     TEXT NOT NULL,
    synced    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (asset_id, label)
);

CREATE TABLE IF NOT EXISTS trips (
    trip_id    INTEGER PRIMARY KEY,
    name       TEXT,
    album_id   TEXT,
    synced     INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_labels_unsynced ON labels(synced);
"""

# Columns that scan() writes from Immich metadata.
_META_COLUMNS = (
    "id",
    "original_file_name",
    "date_time_original",
    "file_created_at",
    "width",
    "height",
    "file_size",
    "make",
    "model",
    "latitude",
    "longitude",
    "city",
    "state",
    "country",
    "exif_json",
    "thumb_path",
)


class Cache:
    def __init__(self, path: str) -> None:
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Cache":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- writing metadata --------------------------------------------------

    def upsert_asset_meta(self, row: dict[str, Any]) -> None:
        cols = [c for c in _META_COLUMNS if c in row]
        placeholders = ", ".join("?" for _ in cols)
        col_list = ", ".join(cols)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "id")
        sql = (
            f"INSERT INTO assets ({col_list}) VALUES ({placeholders}) "
            f"ON CONFLICT(id) DO UPDATE SET {updates}"
        )
        self._conn.execute(sql, [row[c] for c in cols])
        self._conn.commit()

    def has_asset(self, asset_id: str) -> bool:
        cur = self._conn.execute("SELECT 1 FROM assets WHERE id = ?", (asset_id,))
        return cur.fetchone() is not None

    def set_metrics(self, asset_id: str, **metrics: Any) -> None:
        if not metrics:
            return
        cols = list(metrics)
        assignments = ", ".join(f"{c}=?" for c in cols)
        sql = f"UPDATE assets SET {assignments} WHERE id = ?"
        self._conn.execute(sql, [metrics[c] for c in cols] + [asset_id])
        self._conn.commit()

    # -- reading -----------------------------------------------------------

    def count_assets(self) -> int:
        cur = self._conn.execute("SELECT COUNT(*) AS n FROM assets")
        return int(cur.fetchone()["n"])

    def iter_assets(
        self, where: str = "", params: Iterable[Any] = ()
    ) -> Iterator[sqlite3.Row]:
        sql = "SELECT * FROM assets"
        if where:
            sql += f" WHERE {where}"
        cur = self._conn.execute(sql, tuple(params))
        yield from cur

    def get_asset(self, asset_id: str) -> sqlite3.Row | None:
        cur = self._conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,))
        return cur.fetchone()

    # -- labels ------------------------------------------------------------

    def add_label(self, asset_id: str, label: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO labels (asset_id, label, synced) VALUES (?, ?, 0)",
            (asset_id, label),
        )
        self._conn.commit()

    def labels_by_tag(self, synced: bool | None = None) -> dict[str, list[str]]:
        """Return {label: [asset_id, ...]} optionally filtered by synced state."""
        sql = "SELECT label, asset_id FROM labels"
        params: tuple[Any, ...] = ()
        if synced is not None:
            sql += " WHERE synced = ?"
            params = (1 if synced else 0,)
        out: dict[str, list[str]] = {}
        for row in self._conn.execute(sql, params):
            out.setdefault(row["label"], []).append(row["asset_id"])
        return out

    def mark_labels_synced(self, label: str, asset_ids: list[str]) -> None:
        with closing(self._conn.cursor()) as cur:
            cur.executemany(
                "UPDATE labels SET synced = 1 WHERE label = ? AND asset_id = ?",
                [(label, aid) for aid in asset_ids],
            )
        self._conn.commit()

    # -- trips -------------------------------------------------------------

    def reset_trips(self) -> None:
        self._conn.execute("UPDATE assets SET trip_id = NULL")
        self._conn.execute("DELETE FROM trips")
        self._conn.commit()

    def upsert_trip(self, trip_id: int, name: str) -> None:
        self._conn.execute(
            "INSERT INTO trips (trip_id, name, synced) VALUES (?, ?, 0) "
            "ON CONFLICT(trip_id) DO UPDATE SET name=excluded.name",
            (trip_id, name),
        )
        self._conn.commit()

    def set_album_id(self, trip_id: int, album_id: str) -> None:
        self._conn.execute(
            "UPDATE trips SET album_id = ?, synced = 1 WHERE trip_id = ?",
            (album_id, trip_id),
        )
        self._conn.commit()

    def iter_trips(self) -> Iterator[sqlite3.Row]:
        yield from self._conn.execute("SELECT * FROM trips ORDER BY trip_id")
