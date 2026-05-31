# photo_master

Local, CPU-only photo analysis pipeline that works alongside
[Immich](https://immich.app/). Immich handles the UI, storage, indexing and
semantic search (CLIP). `photo_master` computes extra analysis and writes the
results back into Immich as **tags** and **albums**.

## What it does

- Blurry / dark image detection
- Screenshot / document / meme classification
- Near-duplicate detection (perceptual hashing) with best-copy scoring
- Trip clustering (by time + GPS) into albums
- Aesthetic scoring (optional NIMA ONNX model)
- Geo tags from EXIF city/country

Keyword search ("bicycle", "mountains", "Georgia") is handled by Immich's
built-in smart search and is not reimplemented here.

## Architecture

```
Immich API  --assets + EXIF + thumbnails-->  photo_master pipeline
photo_master pipeline  --results-->  SQLite cache (idempotent)
photo_master pipeline  --tags + albums-->  Immich
```

Tags use a hierarchy: `quality/blurry`, `quality/dark`, `type/screenshot`,
`type/document`, `type/meme`, `duplicate`, `aesthetic/high`, `geo/<country>/<city>`.
Trips become albums named `Trip: <place> (<dates>)`.

## Prerequisite: Immich

`photo_master` talks to a running Immich server. Deployment files are provided
in [`deploy/immich/`](deploy/immich/) (the official compose file plus a ready
`.env` with a generated DB password).

Immich requires Docker. On Windows that means installing WSL2 and Docker
Desktop first. Once Docker is available:

```bash
cd deploy/immich
docker compose up -d
```

Then open `http://localhost:2283`, create the admin account, and generate an
API key under Account Settings -> API Keys.

## Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your Immich URL and API key
(Immich -> Account Settings -> API Keys):

```
IMMICH_URL=http://localhost:2283/api
IMMICH_API_KEY=your-key-here
```

## Usage

```bash
python -m photo_master check      # verify connectivity
python -m photo_master scan       # fetch assets + thumbnails to local cache
python -m photo_master classify   # blurry / dark / screenshot / document / meme
python -m photo_master dedupe     # near-duplicate detection
python -m photo_master trips      # cluster into trips
python -m photo_master geo        # geo tags from EXIF
python -m photo_master aesthetic  # optional, needs an ONNX model
python -m photo_master sync       # push tags + albums to Immich

python -m photo_master run        # everything end to end
```

All steps are idempotent: results are cached in `photo_master_cache.sqlite`,
thumbnails in `photo_master_thumbs/`, and only unsynced tags/albums are pushed.

## Optional features

- **OCR** (improves document/meme detection): `pip install pytesseract` and
  install the Tesseract binary. Without it, document/meme detection uses
  brightness/color heuristics and meme detection is effectively disabled.
- **Aesthetic scoring**: generate a NIMA model with
  `python scripts/convert_nima_to_onnx.py` (see the script header for the
  one-off build dependencies), then set
  `AESTHETIC_MODEL_PATH=models/nima_aesthetic.onnx`. The scorer auto-detects
  NCHW/NHWC input layout and feeds pixels normalised to `[0,1]`.
- **Offline reverse geocoding** (fills missing places when GPS exists):
  `pip install reverse_geocoder`.

## Development

```bash
pip install -r requirements-dev.txt
pytest
```
