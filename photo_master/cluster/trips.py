"""Trip segmentation by time gaps and geographic jumps.

Photos are sorted chronologically and split into a new trip whenever the time
gap to the previous photo exceeds ``time_gap_hours`` or the distance exceeds
``geo_gap_km``. Simple and robust for a personal library, and it does not need
a heavy clustering model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class TripPhoto:
    asset_id: str
    taken_at: datetime
    latitude: float | None = None
    longitude: float | None = None


@dataclass
class Trip:
    photos: list[TripPhoto] = field(default_factory=list)

    @property
    def asset_ids(self) -> list[str]:
        return [p.asset_id for p in self.photos]

    @property
    def start(self) -> datetime:
        return self.photos[0].taken_at

    @property
    def end(self) -> datetime:
        return self.photos[-1].taken_at


def haversine_km(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Great-circle distance between two points in kilometres."""
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(a))


def segment_trips(
    photos: list[TripPhoto],
    *,
    time_gap_hours: float,
    geo_gap_km: float,
    min_photos: int,
) -> list[Trip]:
    """Split chronologically ordered photos into trips."""
    if not photos:
        return []

    ordered = sorted(photos, key=lambda p: p.taken_at)
    trips: list[Trip] = []
    current = Trip(photos=[ordered[0]])

    for prev, cur in zip(ordered, ordered[1:]):
        gap_hours = (cur.taken_at - prev.taken_at).total_seconds() / 3600.0
        split = gap_hours > time_gap_hours

        if (
            not split
            and None not in (prev.latitude, prev.longitude, cur.latitude, cur.longitude)
        ):
            dist = haversine_km(
                prev.latitude, prev.longitude, cur.latitude, cur.longitude  # type: ignore[arg-type]
            )
            if dist > geo_gap_km:
                split = True

        if split:
            trips.append(current)
            current = Trip(photos=[cur])
        else:
            current.photos.append(cur)

    trips.append(current)
    return [t for t in trips if len(t.photos) >= min_photos]
