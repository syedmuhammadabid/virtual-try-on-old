# Implementation Plan

Status: Phase 9 gate met on 7 December 2026. Phase 10 is blocked until a real try-on image exists.

Phase 1 evidence: Python 3.12.10 virtualenv, health CLI, and a compiled Next.js shell.

Phase 2 evidence: ingestion tests cover signatures, corrupt files, size limits, EXIF, path traversal, one primary garment, the category map, and the locked mannequin.

Phase 3 evidence: mocked Try-On Max and unavailable local adapters. No benchmark image was generated. Blocker: paid inference is refused, and this machine has no CUDA GPU.

Phase 4 evidence: extraction fixture tests pass. There is no real try-on render, so masks are tested on drawn images. Machine checks can pass while edge inspection and visual status stay `REVIEW_REQUIRED`.

Phase 5 evidence: one garment layer is composited onto the real 1122×1402 mannequin. A mismatched layer is rejected instead of resized. Opaque RGB and overlay equality are tested, including a drifted pixel that fails. Visual status stays `REVIEW_REQUIRED`. The garment patch is synthetic, not a try-on render.

Phase 6 evidence: API and CLI tests pass. Paid inference disabled produces a failed job and no deliverable PNG. A test-only provider can complete the pipeline, and its quality report is marked synthetic.

Phase 7 evidence: Playwright 2 passed. The live page shows a failed job for provider `none`. A mocked completed job shows the gallery, checkerboard controls, quality report, and ZIP download.

Phase 8 evidence: `storage/benchmarks/` has quality reports for midnight pique, burgundy fleece, forest technical shorts, and charcoal trousers. Each generation failed with `unavailable`. Machine checks are FAIL because they were not measured. Visual status is `REVIEW_REQUIRED`. No try-on PNG was written.

Phase 9 evidence: `docker compose up --build` serves `GET /api/v1/health` on port 8765 with status `ok`, writable storage, and the locked mannequin present. The web service on port 3460 returns 200 and proxies `/api/v1/health` to the API. Paid inference stays off. No Redis service. `docs/image-quality.md` records the executed checks.

## Decisions recorded on 7 December 2026

1. Architecture and phase order accepted.
2. Paid inference is refused. There is no spend cap. FASHN Try-On Max will not be called. The free path is a local model on a machine with a CUDA GPU. This computer has no NVIDIA GPU, so real benchmark images stay blocked. The pipeline must fail closed and must not invent images.
3. Locked mannequin: `assets/00_mannequin/men_mannequin.png`.

## Phase 0 findings that shape the plan

- The repo contains Cursor rules and 23 supplied PNGs. There is no backend, frontend, test suite, Docker setup, or assessment PDF.
- The mannequin path is `assets/00_mannequin/men_mannequin.png`, 1122×1402 RGB. The prompt's `assets/mannequins/` path is wrong for this tree.
- Products are flat-lay RGB PNGs. Twenty are 627×627. Both beanies are 887×887.
- The mannequin is a faceless 3D figure already wearing a charcoal T-shirt and compression shorts. It is not a human photo and not an empty ghost mannequin.
- This computer has Python 3.14.7, Node 24.18.0, and Docker 29.8.0. It does not have `nvidia-smi` or PyTorch. Local FASHN VTON v1.5 and Leffa cannot be benchmarked here.
- Paid Try-On Max was proposed at a USD 2.00 cap and then rejected. No hosted credits will be spent.
- Python 3.14 is too new to assume OpenCV, PyTorch, and provider wheels exist. The backend image will pin Python 3.12.

## Risk register

| ID | Risk | Evidence | Mitigation | Owner phase |
| --- | --- | --- | --- | --- |
| R1 | The person-image model redraws the mannequin, so the garment cannot be placed on the original canvas. | Try-On Max, v1.5, and Leffa all document a person image. No vendor page confirms this faceless mannequin. | Four-image benchmark before any product pipeline is called complete. Fail the provider on pose drift. Do not paint a fake result. | 3 |
| R2 | Fixed local resolutions (576×864 and 768×1024) differ in aspect ratio from 1122×1402. | Model cards and Leffa demo code. | Warp the garment layer once onto the locked canvas. Never scale the published mannequin file on its own. | 5 |
| R3 | The base charcoal shirt and shorts remain inside the new garment, or the mask deletes them incorrectly. | v1.5 documents leftover garments on length changes. The trousers are a similar grey to the base shorts. | Extraction uses the generated garment, not a global colour threshold. Trousers are a required benchmark case. | 4 |
| R4 | A paid call is made, or a missing free model is papered over with a stub image. | The operator cannot spend. Try-On Max has no usable free tier in the pricing page (minimum purchase USD 7.50). | `allow_paid_inference` defaults off. Jobs fail closed. Tests use recorded HTTP fixtures and must not call the network. | 3 |
| R5 | `fashn-human-parser` or Leffa weights are used as if they were commercially clear. | SegFormer section 3.3 is non-commercial. Leffa checkpoints are trained on VITON-HD (CC BY-NC) and DressCode. | Parser is not a default dependency. Leffa stays a research adapter. License register lives in `docs/model-evaluation.md`. | 3 and 4 |
| R6 | Fine structure (pique, zipper teeth, pocket zips) disappears at low generation resolution. | v1.5 is 576×864. Leffa works at 768×1024. Hosted 2k output is unavailable because paid inference was rejected. | Record the real output size in the quality report. Visual review stays `REVIEW_REQUIRED` until a person looks. | 3 and 7 |
| R7 | Python 3.14 cannot install the image stack. | Host Python is 3.14.7. | Docker and local venv use 3.12. | 1 |
| R8 | Long sleeves, collars, and hems get clipped by the mask. | Fleece sleeves extend past the base shirt. Polo collar is open. | Edge inspection is its own check with `REVIEW_REQUIRED`, not a silent pass. | 4 and 5 |
| R9 | Accessory categories have no honest provider. | v1.5 and Leffa have no belt, sock, cap, or beanie class. Try-On Max claims hats but this dataset is untested. | Category capability matrix. Unsupported pairs fail with a clear error. | 2 and 3 |
| R10 | API responses leak filesystem paths or the FASHN key. | Easy to do if vendor bodies are returned raw. | Path-free artifact URLs. Log redaction. Tests for both. | 6 |

## Phase gates

A phase starts only after the previous gate is met. Tests are run in the phase that introduces them.

### Phase 0 — Research (this document set)

Delivered:

- `docs/model-evaluation.md`
- `docs/architecture.md`
- `docs/implementation-plan.md`
- `README.md` status page

Gate: met. Architecture accepted, paid spend rejected, mannequin path confirmed. Real benchmark images remain blocked until a free local GPU model can run.

### Phase 1 — Skeleton and environment

- Backend package on Python 3.12, FastAPI, Pydantic, Pillow, OpenCV, NumPy.
- Frontend shell, Next.js and TypeScript strict. UI components wait until Phase 7.
- `.env.example`, `.gitignore` for `storage/` and secrets.
- Settings object. No global vendor client.
- Pytest collects. One health-unit test.

Gate: clean install in a 3.12 venv, `pytest` green, app imports.

### Phase 2 — Ingestion

- Signature checks for JPEG and PNG, corrupt-file rejection, size and dimension limits, EXIF orientation, one primary garment, optional details.
- Mannequin registry for the supplied file, dimensions asserted.
- Category map for the 11 folders. Low confidence is data, not an exception.
- Filename sanitizer and path-traversal tests.
- Original bytes stored once under the job, never written back to `assets/`.

Gate: met. See the Phase 2 evidence at the top of this file.

### Phase 3 — Providers and the first real benchmark

- Provider protocol, Try-On Max adapter, retries, timeout, rate-limit handling, cost estimate, usage log.
- Recorded HTTP fixtures for success, validation error, and poll failure.
- Budget guard.
- Stub adapters for v1.5 and Leffa that report `unavailable` with a reason. They do not return images.
- If the spend cap is approved: run B1–B4 from `docs/model-evaluation.md`, save raw outputs, fill the benchmark section with measured duration, credits, dimensions, and the human review sheet.

Gate: met on the blocker path. Fixture tests pass. Real benchmark images were not created because paid inference is refused and no CUDA GPU is available. No substitute image was written.

### Phase 4 — Extraction

- Work from a real raw render if Phase 3 produced one. Otherwise build the mask functions against synthetic fixtures that have a known alpha, and keep visual claims at `REVIEW_REQUIRED`.
- Separate functions: mask, refine, alpha, edge cleanup.
- Tests: RGBA, transparent pixels exist, known openings stay open, opaque RGB preserved through the mask.

Gate: met for fixtures. `pytest` is 35 passed, 1 deselected. No real render is available, so every extraction report keeps edge inspection and visual status at `REVIEW_REQUIRED`.

### Phase 5 — Composite and quality

- One placement operation produces the mannequin PNG, transparent PNG, and overlay PNG.
- Validator covers the ten required checks and writes `{name}_quality_report.json` with `PASS`, `FAIL`, and `REVIEW_REQUIRED`.
- Pixel test: opaque garment RGB equals the mannequin output at the same coordinates.
- Canvas test: both files are 1122×1402 when the supplied mannequin is selected.

Gate: met. `pytest` covers the locked 1122×1402 canvas, rejection of a different layer size, and failure when an opaque pixel drifts. Visual status stays `REVIEW_REQUIRED`.

### Phase 6 — API and CLI

- The seven endpoints, OpenAPI, structured errors.
- CLI `generate` through the same orchestrator.
- HTTPX tests with a mocked provider.
- CLI test on a fixture pipeline that does not call the network.

Gate: met. `pytest` is 47 passed, 1 deselected. With paid inference disabled, the job fails and no mannequin, transparent, or overlay PNG is written. A fixture provider can publish files only inside tests, and the quality report marks that fixture as synthetic.

### Phase 7 — Web UI

- Dashboard, upload, detail images, mannequin and category and provider selection, job status, gallery, side-by-side, checkerboard, light and dark preview, overlay, zoom, single and zip download, quality report, history.
- Playwright covers upload, status, result, download, and error state against the mocked or local API.

Gate: met. Playwright ran 2 tests, both passed: a live upload ends in a failed job when the provider is `none`, and a mocked completed job shows previews, the quality report, and a ZIP download. Visual review stays `REVIEW_REQUIRED`.

### Phase 8 — Hardening

- Repeat extraction and composite on the real benchmark outputs.
- Fix measured defects only. Re-run the affected tests.
- Leave visual status at `REVIEW_REQUIRED` where a person still needs to look.

Gate: met as far as the missing renders allow. The four priority garments have quality reports. Machine status is FAIL because no provider image existed. Visual status stays `REVIEW_REQUIRED`. No try-on PNG was written, and no extraction defect was available to fix.

### Phase 9 — Docker and docs

- Compose services for the API and the web app. Redis only if Phase 6 proved the in-process queue is insufficient.
- README sections required by the brief: overview, requirements, install, environment, Docker, local dev, CLI, API, tests, model configuration, limitations.
- `docs/image-quality.md` updated with the executed checks.

Gate: met. `docker compose up --build` serves health on port 8765, and the web app on port 3460 proxies that health check. README Docker commands match those ports. Redis was not added.

### Phase 10 — Demonstration

- Three completed examples: one polo, one zippered midlayer, and one of shorts or trousers. The fourth benchmark image stays in the set.
- A short demonstration path in the README: CLI command, API sequence, where to look in the UI.
- Only images that were actually generated.

Gate: the definition of done in the master prompt, with every visual claim backed by a file under `storage/`.

## Dependency plan

Add a dependency only when that phase starts.

| Need | Choice | Phase | Reason |
| --- | --- | --- | --- |
| API | FastAPI, Pydantic, Uvicorn | 1 | Approved stack. |
| HTTP client | HTTPX | 3 | Used for the provider and for API tests. Avoids a second client. |
| Images | Pillow, opencv-python, NumPy | 1 and 2 | Approved stack. |
| Tests | Pytest | 1 | Approved stack. |
| Browser tests | Playwright | 7 | Approved stack. |
| UI | Next.js, Tailwind, shadcn/ui | 1 shell, 7 features | Approved stack. |
| Queue | None in the first job runner | 6 | Spec says Redis and Celery only when required. |
| Segmentation model | Decide after the first real render | 4 | Do not add a non-commercial parser by default. |

## Approval outcome

1. Architecture and phase order accepted.
2. Paid benchmark rejected. Try-On Max will not be called.
3. Mannequin confirmed: `assets/00_mannequin/men_mannequin.png`.

Phase 9 is complete. Phase 10 cannot start: the demonstration requires generated try-on images, and this machine still has no CUDA GPU and no paid inference. Real inference waits for a free local model on a CUDA GPU.
