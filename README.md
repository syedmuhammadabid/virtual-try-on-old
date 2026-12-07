# AI Virtual Try-On Image Automation

The application turns a flat-lay garment and the supplied male mannequin into two aligned outputs: a mannequin PNG and a transparent garment PNG on the same 1122×1402 canvas.

Phase 9 runs the API and web app with Docker Compose. The four priority garments still have no try-on image, because no provider is loaded. Machine checks and visual review are reported separately. See [docs/image-quality.md](docs/image-quality.md).

## Current decisions

- Mannequin: `assets/00_mannequin/men_mannequin.png` (PNG, RGB, 1122×1402).
- Paid APIs are disabled. FASHN Try-On Max will not be called.
- Real inference needs a free local model on a CUDA GPU. This machine does not have one, so a job cannot yet produce a try-on image.
- Supplied files in `assets/` are immutable.

## Requirements

- Python 3.12 for the backend.
- Node.js 20 or newer for the frontend shell.
- Docker with Compose, for the API and web services.
- A CUDA GPU with at least 8 GB VRAM is required before FASHN VTON v1.5 can run. It is not required to install or test the skeleton.

## Installation

From the repository root:

```text
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -e backend[dev]
```

On macOS or Linux, use `python3.12 -m venv backend/.venv` and `backend/bin/python`.

The frontend shell:

```text
cd frontend
npm install
```

## Environment variables

Copy `.env.example` to `.env`. Leave secrets empty.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ALLOW_PAID_INFERENCE` | `false` | Must stay false. Paid calls are disabled. |
| `TRYON_BUDGET_USD` | `0` | Spend ceiling. Unused while paid inference is off. |
| `TRYON_PROVIDER` | `none` | Selected provider name. `none` means no model is loaded. |
| `FASHN_API_KEY` | empty | Not read for calls while paid inference is off. |
| `MAX_UPLOAD_BYTES` | `15728640` | Upload limit, 15 MiB. |
| `MIN_IMAGE_EDGE` | `15` | Minimum width and height in pixels. |
| `MAX_IMAGE_EDGE` | `8192` | Maximum width and height in pixels. |
| `MAX_DETAIL_IMAGES` | `8` | Optional detail images per run. |
| `STORAGE_DIR` | `storage` | Generated files. |
| `ASSETS_DIR` | `assets` | Read-only supplied images. |
| `LOG_LEVEL` | `INFO` | Process log level. |

## Local development

Health check, from `backend` using the virtualenv Python:

```text
python -m app.cli health
```

Frontend shell:

```text
cd frontend
npm run dev
```

The page at `http://127.0.0.1:3460` proxies `/api` to the API on port 8765. Start the API first:

```text
backend\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

## Docker

From the repository root:

```text
docker compose up --build
```

The API listens on `http://127.0.0.1:8765`. Health is `GET /api/v1/health`. OpenAPI is `http://127.0.0.1:8765/docs`.

The web app listens on `http://127.0.0.1:3460` and proxies `/api` to the `api` service. Paid inference stays off. Supplied images are mounted read-only from `assets/`. Generated files stay in the `tryon-storage` volume.

There is no Redis service. Jobs run in the API process.

Stop the stack with `docker compose down`. The storage volume remains until `docker compose down -v`.

## CLI

From `backend`, using the virtualenv Python:

```text
python -m app.cli health

python -m app.cli generate ^
  --garment ..\assets\products\01_men_polo\midnight_pique.png ^
  --mannequin ..\assets\00_mannequin\men_mannequin.png ^
  --category polo ^
  --provider none ^
  --output ..\storage\outputs
```

`generate` calls the same job service as the API. With the default provider it exits with status 1 and does not write a mannequin PNG. The mannequin path must be the locked reference file.

```text
python -m app.cli benchmark --provider none --output ..\storage\benchmarks
```

The benchmark command writes a quality report for the polo, half-zip, shorts, and trousers. It exits with status 1 when those runs do not produce an image.

## API

Start the API from `backend`:

```text
python -m uvicorn app.main:app --reload
```

OpenAPI is at `http://127.0.0.1:8000/docs`.

```text
GET /api/v1/health
GET /api/v1/mannequins
POST /api/v1/jobs
GET /api/v1/jobs/{job_id}
GET /api/v1/jobs/{job_id}/results
GET /api/v1/jobs/{job_id}/quality-report
POST /api/v1/jobs/{job_id}/review
```

`POST /api/v1/jobs` accepts a garment file and the form fields `mannequin_id`, `category`, and `provider`. Responses use `code`, `message`, and `details`. They do not include host paths. A provider that cannot run returns a failed job and an empty artifact list.

## Testing

From `backend` with the project installed:

```text
python -m pytest
```

Tests must not call a paid API. A future `real_inference` marker will mark optional live GPU tests and is excluded by default.

## Model configuration

No model weights are downloaded. Provider selection defaults to `none`. `fashn_tryon_max` refuses to call the network while `ALLOW_PAID_INFERENCE` is false. `fashn_vton_15` and `leffa` report unavailable and do not return an image. See [docs/model-evaluation.md](docs/model-evaluation.md).

## Known limitations

- No try-on image can be generated on this machine.
- FASHN VTON v1.5 outputs 576×864, which is a different aspect ratio from the mannequin.
- The default FASHN human parser is non-commercial and is not a project dependency.
- Leffa weights are tied to non-commercial training datasets and stay research-only.
- The web UI can upload a garment and show a failed job. It cannot show a try-on image until a local model runs.

## Design records

- [Architecture](docs/architecture.md)
- [Model evaluation](docs/model-evaluation.md)
- [Implementation plan](docs/implementation-plan.md)
