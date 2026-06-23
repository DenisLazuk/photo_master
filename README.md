# photo_master

Local, CPU-only photo analysis pipeline that works alongside
[Immich](https://immich.app/). Immich handles the UI, storage, indexing and
semantic search (CLIP). `photo_master` computes extra analysis and writes the
results back into Immich as **tags** and **albums**.

It is terminal-first: every feature is a subcommand of `python -m photo_master`.

## What it does

- Blurry / dark image detection
- Screenshot / document / meme classification (with optional OCR, incl. Russian)
- Near-duplicate detection (perceptual hashing) with best-copy scoring
- Trip clustering (by time + GPS) into albums
- Aesthetic scoring (optional NIMA ONNX model)
- Geo tags from EXIF city/country

Keyword search ("bicycle", "mountains", "Georgia") is handled by Immich's
built-in smart search and is intentionally not reimplemented here.

## Architecture

```
Immich API  --assets + EXIF + thumbnails-->  photo_master pipeline
photo_master pipeline  --results-->  SQLite cache (idempotent)
photo_master pipeline  --tags + albums-->  Immich
```

All analysis runs on small thumbnails downloaded from Immich, and every result
is cached in SQLite so each step is idempotent and resumable.

### Tags and albums it creates

| Result            | Immich tag / album                    |
| ----------------- | ------------------------------------- |
| Blurry            | `quality/blurry`                      |
| Dark              | `quality/dark`                        |
| Screenshot        | `type/screenshot`                     |
| Document          | `type/document`                       |
| Meme              | `type/meme`                           |
| Duplicate (copy)  | `duplicate` (kept copy is left clean) |
| Aesthetic score   | `aesthetic/high` (>=7), `aesthetic/low` (<=4) |
| Location          | `geo/<country>` and `geo/<country>/<city>` |
| Trip              | album `Trip: <place> (<start> - <end>)` |
| Country           | album per country (e.g. `Грузия`, `Беларусь`, `Россия`) |

---

## Quick start

The steps below assume Windows (the project's primary target) but map directly
to macOS/Linux.

**Recommended layout on Windows** — keep everything off cloud-synced folders
(Yandex.Disk, OneDrive, Dropbox). Sync clients corrupt Postgres WAL files and
slow down large photo libraries.

| What            | Suggested path                          |
| --------------- | --------------------------------------- |
| Project code    | `C:\Users\<you>\Software\photo master` |
| Immich photos   | `C:\immich\library`                     |
| Immich Postgres | `C:\immich\postgres`                    |

The bundled [`deploy/immich/.env`](deploy/immich/) is already configured for
`C:/immich/...` paths. Copy [`deploy/immich/example.env`](deploy/immich/example.env)
to `deploy/immich/.env` and set a random `DB_PASSWORD` if you start fresh.

### 1. Install prerequisites

- **Python 3.12+** (`winget install Python.Python.3.12`).
- **Docker Desktop** (Immich runs in Docker). On Windows this needs WSL2:

```powershell
wsl --install                 # run in an elevated PowerShell, then reboot
winget install -e --id Docker.DockerDesktop
```

Launch Docker Desktop once and wait until the engine shows "running".

### 2. Start Immich

Deployment files are provided in [`deploy/immich/`](deploy/immich/) (the
official compose file plus an `.env` with a generated DB password).

```powershell
cd deploy\immich
docker compose up -d
```

Open `http://localhost:2283`, create the admin account, then generate an API
key under **Account Settings -> API Keys**.

To stop / restart Immich later:

```powershell
docker compose stop      # stop
docker compose up -d     # start again
```

### 3. Set up photo_master

```powershell
cd "C:\Users\<you>\Software\photo master"
python -m venv .venv
.\.venv\Scripts\activate          # Windows (see note below if this fails)
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
pip install pytesseract           # optional, for OCR
```

On Windows, if `Activate.ps1` fails with *running scripts is disabled*, either
allow scripts for your user (`Set-ExecutionPolicy RemoteSigned -Scope CurrentUser`)
or skip activation and call the venv Python directly:

```powershell
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" -m photo_master check
```

Copy `.env.example` to `.env` and fill in your API key:

```ini
IMMICH_URL=http://localhost:2283/api
IMMICH_API_KEY=your-key-here
# Optional, see "Configuration" below:
AESTHETIC_MODEL_PATH=models/nima_aesthetic.onnx
OCR_LANG=eng+rus
```

Verify connectivity:

```powershell
& ".\.venv\Scripts\python.exe" -m photo_master check
# or, after activating the venv:  python -m photo_master check
```

### 4. Get photos into Immich

Use any of:

- **Web UI** — drag & drop at `http://localhost:2283`.
- **Mobile app** — point it at the server and enable backup.
- **Bulk-upload a local folder via the Immich CLI** (best for existing folders):

```powershell
docker run --rm `
  -e IMMICH_INSTANCE_URL="http://host.docker.internal:2283/api" `
  -e IMMICH_API_KEY="<your-key>" `
  -v "C:\path\to\photos:/import:ro" `
  ghcr.io/immich-app/immich-cli:latest upload --recursive /import
```

Add `--dry-run` first to preview. After uploading, let Immich finish its
background jobs (**Administration -> Jobs**) so thumbnails exist before scanning.

### 5. Run the pipeline

```powershell
& ".\.venv\Scripts\python.exe" -m photo_master run
```

That's the whole workflow. The first run on a large library can take a while
because OCR (`classify`) processes every image; see "Performance" below.

---

## Commands

```text
python -m photo_master check          # verify Immich connectivity + API key
python -m photo_master scan           # fetch assets + thumbnails into the local cache
python -m photo_master classify       # blurry / dark / screenshot / document / meme
python -m photo_master dedupe         # near-duplicate detection (perceptual hash)
python -m photo_master trips          # cluster photos into trips
python -m photo_master geo            # geo tags from EXIF city/country
python -m photo_master aesthetic      # NIMA aesthetic score (needs a model)
python -m photo_master sync           # push tags + trip albums + country albums
python -m photo_master sync-countries # (re)build one album per country only
python -m photo_master run            # scan -> classify -> dedupe -> trips ->
                                      # aesthetic -> geo -> sync
```

You can run steps individually and re-run them freely. Results live in the
SQLite cache, and only changes are pushed:

- `photo_master_cache.sqlite` — all metadata, metrics and computed labels
- `photo_master_thumbs/` — downloaded thumbnails used by the analyzers

Both are git-ignored. Delete them to force a full recompute.

`scan` only stores images that already have a thumbnail in Immich; run it again
after Immich finishes indexing to pick up any that were not ready yet.

---

## Configuration

All settings come from environment variables or the `.env` file
(see `.env.example`). Defaults are sensible; everything is optional except the
API key.

| Variable               | Default                       | Purpose                                              |
| ---------------------- | ----------------------------- | ---------------------------------------------------- |
| `IMMICH_URL`           | `http://localhost:2283/api`   | Immich API base URL (include `/api`)                 |
| `IMMICH_API_KEY`       | (required)                    | Immich API key                                       |
| `PHOTO_MASTER_DB`      | `photo_master_cache.sqlite`   | SQLite cache path                                    |
| `THUMBNAIL_SIZE`       | `thumbnail`                   | Immich thumbnail size (`thumbnail` or `preview`)     |
| `BLUR_THRESHOLD`       | `100.0`                       | Laplacian variance below this = blurry               |
| `DARK_THRESHOLD`       | `40.0`                        | Mean luminance (0-255) below this = dark             |
| `DUP_HASH_DISTANCE`    | `5`                           | Max Hamming distance for near-duplicates             |
| `OCR_LANG`             | `eng+rus`                     | Tesseract languages (needs matching traineddata)     |
| `TESSDATA_DIR`         | (auto `./tessdata`)           | Custom Tesseract language-data directory             |
| `AESTHETIC_MODEL_PATH` | (empty = skip)                | Path to a NIMA ONNX model                            |
| `TRIP_TIME_GAP_HOURS`  | `12`                          | New trip when the time gap exceeds this              |
| `TRIP_GEO_GAP_KM`      | `100.0`                       | New trip when consecutive photos jump this far       |
| `TRIP_MIN_PHOTOS`      | `5`                           | Ignore trips smaller than this                       |
| `COUNTRY_MIN_PHOTOS`   | `1`                           | Ignore countries with fewer photos than this for country albums |

---

## Optional features

### OCR (document / meme detection, incl. Russian)

OCR greatly improves document/meme detection. It needs the `pytesseract`
package and the external Tesseract binary.

```powershell
pip install pytesseract
winget install -e --id UB-Mannheim.TesseractOCR
```

Language data lives in a project-local `tessdata/` folder (git-ignored). To add
English + Russian:

```powershell
mkdir tessdata
curl -L -o tessdata\eng.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/eng.traineddata
curl -L -o tessdata\rus.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/rus.traineddata
```

`photo_master` auto-detects the Tesseract binary on Windows and points it at
`./tessdata` via `TESSDATA_PREFIX`. Set `OCR_LANG` (default `eng+rus`) to your
languages. Without OCR, document detection falls back to a brightness/color
heuristic and meme detection is effectively disabled.

### Aesthetic scoring (NIMA)

There is no official pre-built NIMA ONNX model, so build one from the public
MobileNet/AVA weights:

```powershell
# In a SEPARATE venv (heavy TF build deps, see the script header):
python -m venv .venv-convert
.\.venv-convert\Scripts\activate
pip install tensorflow-cpu tf-keras tf2onnx onnx "numpy<2" "protobuf<4"
$env:TF_USE_LEGACY_KERAS=1
python scripts\convert_nima_to_onnx.py
```

This writes `models/nima_aesthetic.onnx`. Then set
`AESTHETIC_MODEL_PATH=models/nima_aesthetic.onnx`. The scorer auto-detects
NCHW/NHWC input layout and feeds pixels normalised to `[0,1]`.

### Offline reverse geocoding

Immich already reverse-geocodes on import, so most assets have a city/country.
To fill gaps for assets that have GPS but no resolved place:

```powershell
pip install reverse_geocoder
```

---

## Performance

- Everything runs on CPU against thumbnails.
- `classify` is the slowest step because OCR runs per image (~1-2 s/image).
  Disable OCR (uninstall `pytesseract` or it auto-skips when absent) for a fast
  heuristic-only classification.
- `aesthetic` (ONNX) is fast on thumbnails (tens of images/second).
- Only `IMAGE` assets are processed; videos in Immich are ignored.

---

## Troubleshooting

- **Immich login: "Incorrect email or password"** — reset the admin password
  inside the running container (does not wipe photos or the database):

  ```powershell
  docker exec -it immich_server immich-admin reset-admin-password
  ```

- **`check` fails with `401 Invalid API key`** — create a fresh key in Immich
  (**Account Settings → API Keys**), paste it into `.env`, then re-run `check`.
  Old keys stop working after an Immich reinstall or database reset.

- **`check` fails with "IMMICH_API_KEY is empty"** — fill `IMMICH_API_KEY` in
  `.env`, or confirm `IMMICH_URL` ends with `/api`.

- **`scan` fetched fewer than expected** — Immich had not generated all
  thumbnails yet (common right after a big upload). Re-run `scan`; it is
  idempotent.

- **Immich Postgres won't start / corrupt database** — make sure
  `DB_DATA_LOCATION` in `deploy/immich/.env` points outside any cloud-sync
  folder (use `C:/immich/postgres`, not a path under Yandex.Disk).

- **Unicode errors in the terminal** — the CLI forces UTF-8 output, but if your
  console still mangles non-ASCII tag names, run `chcp 65001` first or use
  Windows Terminal.

---

## Development

```powershell
pip install -r requirements-dev.txt
pytest
```

Project layout:

```text
photo_master/
  __main__.py        # Typer CLI
  config.py          # settings (.env)
  immich/client.py   # Immich REST wrapper
  db/cache.py        # SQLite cache
  imaging.py         # image loading helpers
  analyzers/         # blurry, dark, screenshot, document, meme, duplicates,
                     # aesthetic, ocr
  cluster/trips.py   # trip segmentation
  geo/enrich.py      # geo tags
  sync/              # push tags + albums to Immich
  pipeline.py        # orchestration
deploy/immich/       # Immich docker-compose + env
scripts/             # NIMA -> ONNX conversion
```
