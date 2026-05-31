"""Geo enrichment.

Immich already reverse-geocodes assets on import, so the city/country usually
come straight from the asset EXIF. For assets that have GPS but no resolved
place, an optional offline reverse-geocoder (``reverse_geocoder``) fills the
gap when installed.
"""

from __future__ import annotations


def _slug(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    return value or None


def geo_labels(country: str | None, city: str | None) -> list[str]:
    """Build hierarchical geo tags from a country/city pair."""
    labels: list[str] = []
    country = _slug(country)
    city = _slug(city)
    if country:
        labels.append(f"geo/{country}")
        if city:
            labels.append(f"geo/{country}/{city}")
    elif city:
        labels.append(f"geo/{city}")
    return labels


def reverse_geocode(
    latitude: float | None, longitude: float | None
) -> tuple[str | None, str | None]:
    """Offline reverse geocode -> (country, city). Empty if dep is missing."""
    if latitude is None or longitude is None:
        return None, None
    try:
        import reverse_geocoder as rg
    except ImportError:
        return None, None
    try:
        result = rg.search((latitude, longitude), verbose=False)
    except Exception:  # noqa: BLE001
        return None, None
    if not result:
        return None, None
    hit = result[0]
    return hit.get("cc"), hit.get("name")
