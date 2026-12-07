# Architecture Proposal

Status: accepted on 7 December 2026. Paid providers are disabled. The locked mannequin is `assets/00_mannequin/men_mannequin.png`.

## Problem the architecture has to solve

The user supplies a flat-lay garment and the fixed mannequin `assets/00_mannequin/men_mannequin.png` (1122×1402, RGB). The system must produce two deliverables from one garment rendering:

- `{product-color}_mannequin.png`
- `{product-color}_transparent.png`

Those files share native canvas size, garment position, scale, and shape. Where the garment is fully opaque, RGB matches exactly. The transparent PNG overlays the mannequin PNG with no extra scale or translation.

None of the candidate generators emit 1122×1402 as a guaranteed canvas. FASHN VTON v1.5 emits 576×864. Leffa emits 768×1024. Try-On Max emits a resolution tier, not the mannequin's pixel grid. Generators are also person models. They may redraw the body.

The pipeline therefore treats provider output as an intermediate render. It does not publish that file as the mannequin deliverable.

## Compositing rule

Both public images are built from one RGBA garment layer on the original canvas.

1. Keep the original mannequin bitmap immutable.
2. Obtain one try-on render from the selected provider.
3. Extract the new garment from that render as an RGBA layer.
4. Place that layer on a 1122×1402 canvas in one coordinate system. If the render size differs, the warp is computed once and applied to the garment layer only.
5. Mannequin deliverable = original mannequin RGB with the opaque and partial garment pixels composited on top.
6. Transparent deliverable = the same RGBA layer on a cleared canvas. Alpha comes from the mask, not from a white or grey background.
7. Overlay preview = the transparent deliverable drawn over the mannequin deliverable at 1:1, then stored as `{product-color}_overlay.png`.

RGB equality for fully opaque garment pixels is a consequence of this construction. The validator still measures it and fails the job if a later step breaks it.

The original mannequin pixels outside the garment stay the reference pixels. That is how framing and canvas size survive a generator that outputs a different resolution. It only works when the generated garment can be aligned to the reference pose. If the generator moves the body, alignment fails and the job stops with the raw render saved for review. The system does not invent a new pose or a synthetic garment to hide that failure.

## Repository layout

```text
virtual-try-on/
  assets/                  # immutable supplied images
  backend/
    app/
      api/                 # FastAPI routes and schemas only
      cli.py
      core/                # config, errors, logging
      domain/              # job, garment, mannequin, quality models
      pipeline/            # stage functions, no vendor HTTP
      providers/           # try-on adapters
      quality/             # validation, independent of the UI
      storage/             # local now, S3-compatible interface
    tests/
    pyproject.toml
  frontend/                # Next.js, TypeScript, Tailwind, shadcn/ui
  docs/
  storage/                 # gitignored generated data
  docker-compose.yml
```

`assets/` is mounted read-only in Docker. Outputs go to `storage/`. API responses expose artifact ids and download URLs, not host paths.

## Pipeline stages

Each stage is a pure function or a small service with an explicit input and output model. The API and the CLI call the same orchestrator.

| Stage | Responsibility | Failure behaviour |
| --- | --- | --- |
| 1. Validate input | JPEG and PNG only, signature plus declared type, size and dimension limits, decodable image, one primary garment, optional detail images, safe filename. | 422 with a structured error. Originals untouched. |
| 2. Analyse garment | Map the selected category. Record bounds of the non-background product. Low-confidence category is a flag, not a silent rewrite. | Continue with `REVIEW_REQUIRED` on the classification. Hard-fail only when the file is empty or the provider cannot represent the category. |
| 3. Analyse mannequin | Load the chosen reference, lock width and height, record body regions for placement checks. | Fail if the reference is missing, has unexpected dimensions, or does not match the registered mannequin. |
| 4. Generate | Call the provider port. Poll. Store the raw image and the parameter record. | Provider errors stay provider errors. No placeholder image. No second model unless the job asked for it. |
| 5. Extract garment | Build an alpha mask, remove mannequin and background residue, keep real openings, refine edges. | If the mask eats the zipper, collar, or a limb, status becomes `REVIEW_REQUIRED` or `FAIL` according to the measured defect. |
| 6. Composite | Build both deliverables from that layer on the locked canvas. | Fail rather than publishing two independently drawn images. |
| 7. Validate | Run the machine checks and write the quality report. | A green dimension check does not set visual status to pass. |

## Provider port

```text
generate_try_on(request) -> ProviderJob
check_status(job) -> ProviderStatus
get_result(job) -> ProviderImage
estimate_cost(request) -> CostEstimate
get_capabilities() -> ProviderCapabilities
health() -> ProviderHealth
```

Adapters own HTTP, auth, polling, retries, and vendor error parsing. The orchestrator sees timeouts, rate limits, and typed failures.

Planned adapters:

| Adapter | When it is real |
| --- | --- |
| `fashn_tryon_max` | First implementation, behind `FASHN_API_KEY`. |
| `fashn_vton_15` | Only after a CUDA machine can load the weights. Parser dependency stays isolated because of the SegFormer non-commercial license. |
| `leffa` | Research adapter only, same GPU gate, flagged non-commercial training data. |

`ProviderCapabilities` records categories, max input bytes, whether a mannequin reference is verified, output size behaviour, and whether a seed exists. Category support is not implied by a successful polo call. Belts, socks, caps, and beanies stay unsupported on v1.5 and Leffa until a real image proves otherwise. Try-On Max documents hats and other wearables, but this project's caps and beanies are still unverified.

Configuration selects the provider by name. A missing key produces a failed health check and a failed job. It does not fall through to another vendor.

## Jobs

Assessment volume is one operator and one image at a time, with provider latency of roughly 10 to 60 seconds. The first job runner is an in-process queue with durable job records on local disk. Redis and Celery are a storage and worker adapter behind the same interface, added only when a run needs a separate worker. They are not part of the first implementation.

Job states: `queued`, `running`, `succeeded`, `failed`, `review_required`.

A succeeded job has files and a quality report. Visual acceptance is a separate review field set by `POST /api/v1/jobs/{job_id}/review`. Machine success does not set that field.

## Storage

`ArtifactStore` saves and opens bytes by job id and role (`source`, `raw_generation`, `mannequin`, `transparent`, `overlay`, `report`). `LocalArtifactStore` is the first implementation. Keys are sanitized. The S3 implementation is a later class with the same methods. No business logic branches on the backend.

## API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health` | Process up, storage writable, selected provider health. |
| GET | `/api/v1/mannequins` | Registered references and dimensions. |
| POST | `/api/v1/jobs` | Multipart garment, optional details, mannequin id, category, provider. |
| GET | `/api/v1/jobs/{job_id}` | Status and stage. |
| GET | `/api/v1/jobs/{job_id}/results` | Artifact descriptors and download links. |
| GET | `/api/v1/jobs/{job_id}/quality-report` | The JSON report. |
| POST | `/api/v1/jobs/{job_id}/review` | Human `PASS`, `FAIL`, or `REVIEW_REQUIRED` plus a note. |

OpenAPI comes from FastAPI. Errors use a single schema: `code`, `message`, `details`. Internal paths and vendor response bodies that might contain credentials are not copied into `details`.

## CLI

`python -m app.cli generate` calls the orchestrator with filesystem inputs and writes the four output files. Flags match the prompt's example, with the real mannequin path:

```text
python -m app.cli generate ^
  --garment assets/products/01_men_polo/midnight_pique.png ^
  --mannequin assets/00_mannequin/men_mannequin.png ^
  --category tops ^
  --provider fashn_tryon_max ^
  --output storage/outputs/
```

## Frontend

Next.js App Router, TypeScript strict, Tailwind, shadcn/ui. The browser uploads files and renders status, gallery, checkerboard, light and dark preview, overlay, zoom, downloads, and the quality report. It does not segment, composite, or call FASHN.

## Image processing libraries

Pillow, OpenCV, and NumPy are the approved base. A segmentation model is a separate optional dependency, chosen in Phase 4 after the first real try-on image exists. The default extraction strategy is alignment plus a garment mask, not a second generative model.

`fashn-human-parser` is not the default masker. Its SegFormer license is non-commercial.

## Configuration

Environment variables, no secrets in the repo:

- `FASHN_API_KEY`
- `TRYON_PROVIDER` (default `fashn_tryon_max`)
- `TRYON_BUDGET_USD` (hard stop)
- `MAX_UPLOAD_BYTES`
- `STORAGE_DIR`
- `LOG_LEVEL`

Local model paths are optional and unused until a GPU exists.

## What this proposal refuses to do

- Publish a generated image that has not been through the shared compositor.
- Resize the mannequin reference independently of the garment layer.
- Simulate transparency with a white background.
- Mark a job visually correct because width, height, and alpha exist.
- Call a paid API without a key and an approved budget.
- Swap in a different model when the selected one fails.
