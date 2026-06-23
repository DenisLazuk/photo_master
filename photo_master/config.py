"""Application configuration loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the pipeline.

    Values come from environment variables or a local ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )

    immich_url: str = Field(
        default="http://localhost:2283/api",
        description="Base URL of the Immich server including the /api prefix.",
    )
    immich_api_key: str = Field(default="", description="Immich API key.")

    db_path: str = Field(
        default="photo_master_cache.sqlite",
        validation_alias="PHOTO_MASTER_DB",
    )

    # Immich exposes 'thumbnail' (small) and 'preview' (larger) sizes.
    thumbnail_size: str = Field(default="thumbnail", validation_alias="THUMBNAIL_SIZE")

    # OCR languages (Tesseract codes joined by '+') and an optional custom
    # tessdata directory. When empty, a local ./tessdata folder is used if
    # present, otherwise Tesseract's bundled data.
    ocr_lang: str = Field(default="eng+rus", validation_alias="OCR_LANG")
    tessdata_dir: str = Field(default="", validation_alias="TESSDATA_DIR")

    blur_threshold: float = Field(default=100.0, validation_alias="BLUR_THRESHOLD")
    dark_threshold: float = Field(default=40.0, validation_alias="DARK_THRESHOLD")

    dup_hash_distance: int = Field(default=5, validation_alias="DUP_HASH_DISTANCE")

    aesthetic_model_path: str = Field(
        default="", validation_alias="AESTHETIC_MODEL_PATH"
    )

    trip_time_gap_hours: float = Field(
        default=12.0, validation_alias="TRIP_TIME_GAP_HOURS"
    )
    trip_geo_gap_km: float = Field(default=100.0, validation_alias="TRIP_GEO_GAP_KM")
    trip_min_photos: int = Field(default=5, validation_alias="TRIP_MIN_PHOTOS")

    # Country albums: ignore countries with fewer than this many photos.
    country_min_photos: int = Field(
        default=1, validation_alias="COUNTRY_MIN_PHOTOS"
    )

    @property
    def api_base(self) -> str:
        """Immich API base without a trailing slash."""
        return self.immich_url.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
