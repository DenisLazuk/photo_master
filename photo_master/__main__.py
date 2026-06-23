"""photo_master command-line interface.

Terminal-first workflow:

    photo_master check       # verify Immich connectivity
    photo_master scan        # fetch assets + thumbnails into the local cache
    photo_master classify    # blurry / dark / screenshot / document / meme
    photo_master dedupe      # perceptual-hash duplicate detection
    photo_master trips       # cluster photos into trips
    photo_master aesthetic   # NIMA aesthetic score (needs an ONNX model)
    photo_master geo         # geo tags from EXIF city/country
    photo_master sync        # push tags + trip albums + country albums to Immich
    photo_master sync-countries  # (re)build one album per country
    photo_master run         # scan -> classify -> dedupe -> trips -> geo -> sync
"""

from __future__ import annotations

import sys

import typer

from . import pipeline
from .config import get_settings
from .db import Cache
from .immich import ImmichClient, ImmichError

app = typer.Typer(
    add_completion=False,
    help="Local photo analysis pipeline that feeds results back into Immich.",
)


def _cache() -> Cache:
    return Cache(get_settings().db_path)


def _client() -> ImmichClient:
    s = get_settings()
    return ImmichClient(s.api_base, s.immich_api_key)


@app.command()
def check() -> None:
    """Verify Immich connectivity and the API key."""
    try:
        with _client() as client:
            user = client.ping()
    except ImmichError as exc:
        typer.secho(f"Connection failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    email = user.get("email", "<unknown>")
    typer.secho(f"OK - connected to Immich as {email}", fg=typer.colors.GREEN)


@app.command()
def scan(force: bool = typer.Option(False, help="Re-download even if cached.")) -> None:
    """Fetch asset metadata and thumbnails into the local cache."""
    s = get_settings()
    with _cache() as cache, _client() as client:
        result = pipeline.run_scan(s, cache, client, force=force)
    typer.echo(f"scan: fetched={result['fetched']} skipped={result['skipped']}")


@app.command()
def classify() -> None:
    """Detect blurry / dark / screenshot / document / meme images."""
    s = get_settings()
    with _cache() as cache:
        result = pipeline.run_classify(s, cache)
    if not result.get("ocr"):
        typer.secho(
            "note: OCR unavailable (install pytesseract + Tesseract) - "
            "document/meme detection uses heuristics only.",
            fg=typer.colors.YELLOW,
        )
    typer.echo(f"classify: {result}")


@app.command()
def dedupe() -> None:
    """Find near-duplicates via perceptual hashing."""
    s = get_settings()
    with _cache() as cache:
        result = pipeline.run_dedupe(s, cache)
    typer.echo(f"dedupe: {result}")


@app.command()
def trips() -> None:
    """Cluster photos into trips by time and location."""
    s = get_settings()
    with _cache() as cache:
        result = pipeline.run_trips(s, cache)
    typer.echo(f"trips: {result}")


@app.command()
def aesthetic() -> None:
    """Score images with a NIMA ONNX model (configure AESTHETIC_MODEL_PATH)."""
    s = get_settings()
    with _cache() as cache:
        result = pipeline.run_aesthetic(s, cache)
    if result.get("skipped"):
        typer.secho(
            "aesthetic: skipped (set AESTHETIC_MODEL_PATH to an ONNX model).",
            fg=typer.colors.YELLOW,
        )
        return
    typer.echo(f"aesthetic: {result}")


@app.command()
def geo() -> None:
    """Build geo tags from EXIF city/country."""
    s = get_settings()
    with _cache() as cache:
        result = pipeline.run_geo(s, cache)
    typer.echo(f"geo: {result}")


@app.command()
def sync() -> None:
    """Push computed tags, trip albums and country albums to Immich."""
    s = get_settings()
    with _cache() as cache, _client() as client:
        result = pipeline.run_sync(s, cache, client)
    typer.echo(f"sync: {result}")


@app.command(name="sync-countries")
def sync_countries() -> None:
    """Create/update one album per country from EXIF country data."""
    s = get_settings()
    with _cache() as cache, _client() as client:
        result = pipeline.run_sync_countries(s, cache, client)
    typer.echo(f"sync-countries: {result}")


@app.command()
def run() -> None:
    """Run the full pipeline end to end."""
    s = get_settings()
    with _cache() as cache, _client() as client:
        typer.echo("scan...")
        typer.echo(pipeline.run_scan(s, cache, client))
        typer.echo("classify...")
        typer.echo(pipeline.run_classify(s, cache))
        typer.echo("dedupe...")
        typer.echo(pipeline.run_dedupe(s, cache))
        typer.echo("trips...")
        typer.echo(pipeline.run_trips(s, cache))
        typer.echo("aesthetic...")
        typer.echo(pipeline.run_aesthetic(s, cache))
        typer.echo("geo...")
        typer.echo(pipeline.run_geo(s, cache))
        typer.echo("sync...")
        typer.echo(pipeline.run_sync(s, cache, client))
    typer.secho("done.", fg=typer.colors.GREEN)


def _force_utf8_output() -> None:
    """Avoid UnicodeEncodeError when printing tag/album names on consoles
    using a legacy code page (e.g. Windows cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def main() -> None:
    _force_utf8_output()
    app()


if __name__ == "__main__":
    main()
