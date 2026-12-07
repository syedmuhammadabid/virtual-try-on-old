# Model Evaluation

Status: research complete. No inference has been run. No quality scores in this document are measured results.

## Operator decision, 7 December 2026

Paid inference is refused. FASHN Try-On Max is documented below and will not be called. The free candidates are FASHN VTON v1.5 and, for research only, Leffa. Both need a CUDA GPU. This computer has no NVIDIA GPU, so the four-image benchmark has no legal free runner yet. Unavailable providers must fail the job. They must not return a stand-in image.

## Benchmark execution

The four priority garments were sent through the shared job service with provider `none` on 7 December 2026. Each job failed with `unavailable` before a provider image existed. Extraction and composite were not run. No mannequin, transparent, or overlay PNG was written. The original product files were not modified.

Reports are in `storage/benchmarks/`:

| Sample | Product | Machine status | Visual status |
| --- | --- | --- | --- |
| B1 | midnight_pique | FAIL | REVIEW_REQUIRED |
| B2 | burgundy_fleece | FAIL | REVIEW_REQUIRED |
| B3 | forest_technical | FAIL | REVIEW_REQUIRED |
| B4 | charcoal_flat_front | FAIL | REVIEW_REQUIRED |

Machine checks say they were not measured. Edge inspection and visual review stay `REVIEW_REQUIRED`. These reports are not quality scores for a generated try-on.

Named blocker:

- Paid calls are disabled, so Try-On Max cannot be used.
- FASHN VTON v1.5 and Leffa are not loaded, and this machine has no CUDA GPU.

Research date: 7 December 2026.

Sources are official documentation, model cards, and repository licenses unless a secondary source is named. License notes are engineering records, not legal advice.

## Decision required before any benchmark image is generated

Paid FASHN calls are blocked until both of these exist:

1. `FASHN_API_KEY` is configured in the environment.
2. An explicit spend cap is approved.

Proposed cap for the first benchmark: **USD 2.00**, after purchasing the vendor minimum of **USD 7.50** (100 credits). The four-image plan below is estimated at **USD 0.90** if every call succeeds on the first attempt. One retry per image raises the estimate to **USD 1.80**. Failed predictions do not consume FASHN credits.

FASHN VTON v1.5 and Leffa were not run. This machine has no `nvidia-smi` binary and no installed PyTorch. Their rows below are documentation facts, not benchmark outcomes.

## Candidate register

### 1. FASHN Try-On Max (hosted benchmark candidate)

| Item | Finding |
| --- | --- |
| Role in this project | Initial hosted candidate. Not yet accepted as the production provider. |
| Official documentation | https://docs.fashn.ai/api-reference/tryon-max |
| API fundamentals | https://docs.fashn.ai/api-overview/api-fundamentals |
| Pricing | https://help.fashn.ai/plans-and-pricing/api-pricing |
| Repository | None. Hosted only. Lifecycle: Preview. Released 26 January 2026. |
| Model-weight license | Weights are not published. |
| Code license | Not applicable. Calls go through `POST https://api.fashn.ai/v1/run`. |
| Commercial use | FASHN states API outputs may be used commercially under its terms, including product pages and marketing. On-demand price is USD 0.075 per credit. Minimum purchase is 100 credits (USD 7.50). Credits expire 12 months after purchase. |
| Endpoint | `model_name` must be `tryon-max`. Inputs live inside `inputs`, not at the top level. |
| Required inputs | `product_image` and `model_image`, each a URL or data URI. |
| Optional inputs | `prompt`, `resolution` (`1k`, `2k`, `4k`), `generation_mode` (`fast`, `balanced`, `quality`), `seed` (default 42, range 0 to 2^32-1), `num_images` (1-4), `output_format` (`png` or `jpeg`, default `png`), `return_base64`. |
| Documented garment support | Clothing, shoes, hats, jewelry, bags, and other wearable items. No category enum on this endpoint. |
| Input limits | 30 MiB per image. Minimum 15×15. Aspect ratio between 1:16 and 16:1. |
| Output resolution | Tier is approximate: `1k` ~1 megapixel, `2k` ~4 megapixels, `4k` ~16 megapixels. Exact pixels depend on the tier and aspect ratio. The API does not promise the supplied 1122×1402 canvas. |
| Documented latency | About 10 s for `fast` + `1k`, about 25 s for `balanced` + `2k`, about 55 s for `quality` + `4k`. Varies with load. |
| Credit cost | `fast`/`balanced`/`quality` at 1k = 1/2/3 credits. At 2k = 2/3/4. At 4k = 3/4/5. Omitted `generation_mode` is billed as `balanced`. `num_images` multiplies the cost. |
| Estimated benchmark cost | Four images at `balanced` + `2k` = 12 credits = USD 0.90. |
| Async contract | `POST /v1/run` returns `{id, error}`. Poll `GET /v1/status/{id}`. States: `starting`, `in_queue`, `processing`, `completed`, `failed`. Completed payload contains `output` URLs. Header `x-fashn-credits-used` reports credits. CDN outputs expire after three days. `return_base64: true` keeps the result for 60 minutes. |
| Rate limits | `/v1/run`: 100 requests per the documented window in API Fundamentals. `/v1/status`: 50 requests per 10 seconds. |
| Mannequin reference | **Not verified.** The `model_image` field is documented as an image of a person. The text says the process preserves identity, pose, and styling. Nothing in the Try-On Max reference says a faceless 3D mannequin is a supported model image. Marketing pages describe flat-lay and ghost-mannequin support for **product** photos, which this dataset already is. That does not prove the person slot accepts this mannequin. |
| Detail preservation | Claimed strength is higher fidelity and prompt control, up to 4K. Unmeasured on this dataset. |
| Fit for this assessment | Best first hosted probe because it accepts hats and other wearables, returns PNG, exposes a seed, and can target a resolution closer to the 1.57-megapixel mannequin. Output still has to be composited back onto the original canvas. |

### 2. FASHN VTON v1.5 (self-hosted candidate)

| Item | Finding |
| --- | --- |
| Official repository | https://github.com/fashn-AI/fashn-vton-1.5 |
| Model card | https://huggingface.co/fashn-ai/fashn-vton-1.5 |
| Code license | Apache-2.0. Copyright 2025 FASHN AI. |
| Weight license | Apache-2.0 on the model card. |
| Commercial restriction that still applies | The default pipeline downloads `fashn-human-parser`. That package's LICENSE says the weights are a SegFormer fine-tune and inherit the NVIDIA Source Code License for SegFormer. Section 3.3 limits the work and derivative works to non-commercial research or evaluation. A commercial deployment cannot ship the default parser unchanged. DWPose and YOLOX are Apache-2.0. |
| GPU | About 8 GB VRAM for the published 576×864 output. bfloat16 on Ampere and newer (RTX 30/40, A100, H100). Older GPUs and CPU fall back to float32. Official timing is about 5 seconds on an H100. |
| Weights | `model.safetensors` ~2 GB plus DWPose ONNX files. Human parser ~244 MB on first use. Total about 2.5 GB. |
| Categories | `tops`, `bottoms`, `one-pieces` only. Examples include jackets and shorts. Belts, socks, caps, and beanies are outside the category set. |
| Inputs | Person RGB image, garment RGB image (worn or flat-lay via `garment_photo_type`), category, automatic DWPose keypoints. Defaults: `segmentation_free=True`, `num_timesteps=30`, `guidance_scale=1.5`, `seed=42`. |
| Output | Fixed **576×864** RGB. Aspect ratio 2:3 (0.667). The supplied mannequin is **1122×1402**, aspect ratio about 0.800. A direct resize cannot preserve framing. |
| Inference cost | No API fee. Local GPU time only. |
| Mannequin reference | **Not verified.** The card says "person image". Pose comes from DWPose. A faceless mannequin may produce bad or empty keypoints. Maskless mode can also leave traces of the base charcoal shirt and shorts when the new garment is a different length or volume. The card lists that failure mode explicitly. |
| Detail preservation | Pixel-space MMDiT, 972M parameters, 12×12 patches, intended to avoid VAE blur. Output is only 576×864, so fine pique, zipper teeth, and belt hardware will be resolution-limited even if identity is preserved. |
| Current machine | Cannot run. No NVIDIA driver tool and no PyTorch. |

### 3. Leffa (additional candidate)

| Item | Finding |
| --- | --- |
| Official repository | https://github.com/franciszzj/Leffa |
| Paper | CVPR 2025. arXiv:2412.08486. https://arxiv.org/abs/2412.08486 |
| Demo | https://huggingface.co/spaces/franciszzj/Leffa |
| Code license | MIT. |
| Weight license | Repository is MIT. Released try-on checkpoints are trained on VITON-HD and DressCode. VITON-HD is distributed for non-commercial research (CC BY-NC). DressCode's dataset terms restrict company redistribution. A permissive code license does not clear those dataset terms. Treat Leffa as research-only until a licensing review says otherwise. The project README also states the demo models were trained solely on academic datasets. |
| GPU | Official demo text: float16 inference, about 6 seconds per image on an A100. Practical reports recommend 12 GB or more. CUDA is part of the demo path. Preprocess stack includes a human parser, OpenPose keypoints, and DensePose. |
| Categories | `upper_body`, `lower_body`, `dresses` for the VITON-HD checkpoint. DressCode checkpoint is a second experimental set. No belts, socks, caps, or beanies. |
| Inputs | Person image and garment image. Both are resized and centered to **768×1024** before inference. Optional garment preprocessing is PNG-only. |
| Output | 768×1024 RGB. Aspect ratio 0.75, still different from 1122×1402 (0.800). |
| Inference cost | No API fee. Local GPU time, plus the weight download. Stable Diffusion inpainting base weights are a dependency of the published app. |
| Mannequin reference | **Not verified.** Parsing, OpenPose, and DensePose are trained on human photographs. A smooth featureless head and mannequin feet are outside that distribution. Failure would show up as a bad agnostic mask, a shifted torso, or a regenerated body. |
| Detail preservation | The paper's claim is better logo and texture alignment through attention flow fields. Unmeasured here. The 768×1024 working resolution is the ceiling before any warp back to the mannequin canvas. |
| Current machine | Cannot run. |

## Supplied dataset

The assessment zip is already extracted. Originals were not modified. No assessment PDF was present in the workspace; the master prompt is the functional spec used for this research.

Mannequin: `assets/00_mannequin/men_mannequin.png`. The prompt's example path `assets/mannequins/men_mannequin.png` does not exist. The CLI plan will use the real path.

| Asset | Format | Mode | Size | Notes |
| --- | --- | --- | --- | --- |
| `00_mannequin/men_mannequin.png` | PNG | RGB | 1122×1402 | 1,221,227 bytes. Faceless male 3D mannequin, front view, arms slightly away from the body, bare feet. Wearing a charcoal crew-neck short-sleeve base shirt and charcoal compression shorts. Warm off-white studio background and a soft floor shadow. Not a ghost mannequin and not a photograph of a person. |
| 20 product images in folders `01` through `10` | PNG | RGB | 627×627 | Flat-lay product shots on a light grey background. |
| Both beanies | PNG | RGB | 887×887 | Larger than the other products. |

Product inventory, two images per category:

| Folder | Category | Files |
| --- | --- | --- |
| `01_men_polo` | Polo | `midnight_pique.png`, `terracotta_johnny_collar.png` |
| `02_men_half_zip_midlayer` | Half-zip midlayer | `burgundy_fleece.png`, `sage_stand_collar.png` |
| `03_men_hoodie` | Hoodie | `oatmeal_kangaroo.png`, `slate_split_pouch.png` |
| `04_men_pants` | Cargo pants | `olive_cargo.png`, `slate_utility.png` |
| `05_men_jogger_pants` | Joggers | `black_tapered.png`, `sand_drawcord.png` |
| `06_men_trousers` | Trousers | `charcoal_flat_front.png`, `navy_pleated.png` |
| `07_men_shorts` | Shorts | `forest_technical.png`, `stone_chino.png` |
| `08_men_belts` | Belt | `black_leather.png`, `tan_woven.png` |
| `09_men_socks` | Socks | `burgundy_ankle.png`, `heather_crew.png` |
| `10_men_caps` | Cap | `ivory_five_panel.png`, `navy_six_panel.png` |
| `11_men_beanies` | Beanie | `charcoal_ribbed.png`, `moss_waffle.png` |

Priority garments inspected visually:

- `midnight_pique.png`: navy pique polo, pointed collar, two-button placket, sleeve cuffs, side vents. Texture is the fidelity risk.
- `burgundy_fleece.png`: burgundy half-zip fleece, stand collar, silver zipper with pull, dark inner placket. Zipper geometry is the fidelity risk. Long sleeves must replace the mannequin's short base sleeves.
- `forest_technical.png`: forest shorts, belt loops, button, two zip pockets, articulated seams. Must replace the compression shorts without swallowing the knees.
- `charcoal_flat_front.png`: charcoal flat-front trousers, belt loops, crease, side pockets. Legs must follow the mannequin stance down to the ankles. Colour is close to the base shorts, so a naive colour-difference mask will fail.

## Why a person-image model cannot be assumed to accept this mannequin

All three candidates describe the destination image as a person. This reference has:

- no face, hair, or ears
- a plastic surface instead of skin texture
- a base layer of clothing that try-on models are trained to replace, not preserve
- a full-body framing with feet and floor shadow
- an aspect ratio that matches none of the fixed local outputs

A successful marketing demo on a human model is not evidence for this input. The benchmark exists to test that claim.

## Benchmark design

### Sample

Run these four files first. They cover the scoring priorities and the hardest visual cases.

| ID | File | Category sent to the provider | Why this file |
| --- | --- | --- | --- |
| B1 | `assets/products/01_men_polo/midnight_pique.png` | tops / upper_body | Short-sleeve polo. Collar, placket, pique texture. |
| B2 | `assets/products/02_men_half_zip_midlayer/burgundy_fleece.png` | tops / upper_body | Zipper, collar, long sleeves over a short-sleeve base layer. |
| B3 | `assets/products/07_men_shorts/forest_technical.png` | bottoms / lower_body | Shorts over compression shorts. Pocket zippers and hem length. |
| B4 | `assets/products/06_men_trousers/charcoal_flat_front.png` | bottoms / lower_body | Full-length trousers. Crease, pockets, similar colour to the base layer. |

The other 18 products stay untouched until a provider passes this set.

### Hosted configuration, if the spend cap is approved

| Setting | Value | Reason |
| --- | --- | --- |
| Provider | Try-On Max | Only candidate that can run on this machine. |
| `resolution` | `2k` | Mannequin canvas is 1.57 MP. A 1k output would be upscaled before compositing. 2k gives about 4 MP and can be scaled down. |
| `generation_mode` | `balanced` | Documented middle setting. 3 credits per image at 2k. |
| `output_format` | `png` | Lossless intermediate. |
| `num_images` | `1` | Cost control. |
| `seed` | `42` | Vendor default. Recorded for replay. |
| `return_base64` | `true` | Avoids depending on a CDN URL that expires in three days. |
| Prompt | Empty on the first call | Measures the model's own mannequin behaviour before prompt tuning. |

A second call is allowed only when the first result is a documented failure (error, wrong garment, or a changed pose). The second call may add a short prompt that asks to keep the mannequin, pose, background, and framing unchanged. That prompt is recorded. It is not used silently on the first call.

Do not send v1.6, Product-to-Model, or another hosted model and label the result Try-On Max.

### Local configuration, when a CUDA GPU exists

| Model | Settings |
| --- | --- |
| FASHN VTON v1.5 | `garment_photo_type=flat-lay`, `segmentation_free=true`, `num_timesteps=30`, `guidance_scale=1.5`, `seed=42`, category from the table above. |
| Leffa | VITON-HD checkpoint, 50 steps, guidance 2.5, seed 42, garment type from the table. Research evaluation only. |

If the GPU has under 8 GB, skip v1.5. If it has under 12 GB, skip Leffa. CPU runs are not a substitute and will not be reported as a quality benchmark.

### What is stored per run

Under `storage/benchmarks/{model}/{sample_id}/`, never inside `assets/`:

- copy of the inputs used (the originals stay in `assets/`)
- raw provider output
- request parameters, model name, version if returned, seed
- prediction id, start and end timestamps, duration
- credits used and estimated USD, or GPU name and VRAM for local runs
- error payload on failure
- later, the composited mannequin PNG, transparent PNG, overlay PNG, and quality report

### Machine checks after a real image exists

These checks do not prove visual quality. They decide whether compositing is even possible.

1. Output file opens as an image.
2. Width, height, and aspect ratio versus 1122×1402.
3. Pose landmarks on the original mannequin versus the generated image, if a pose model returns any.
4. Bounding box of the changed region versus the expected body region (torso, legs, or head).
5. A difference overlay so a reviewer can see whether the head, hands, feet, or background moved.

### Human review sheet

Each image is scored only by looking at it. Status is `PASS`, `FAIL`, or `REVIEW_REQUIRED`.

| Criterion | Fail condition |
| --- | --- |
| Identity and framing | Head, hands, feet, stance, crop, or background differ from the reference in a way that breaks the original canvas. |
| Category placement | Polo lands on the legs, shorts land on the torso, or the base garment is only partly covered. |
| Product fidelity | Colour shift, lost collar, lost zipper, melted pockets, invented logos, or plastic texture. |
| Natural fit | Floating garment, fused sleeves, shorts that ignore the crotch, trousers that ignore the ankle. |
| Base-layer cleanup | Charcoal shirt or compression shorts remain visible inside the new garment. |
| Edge case for alpha | Long sleeves, open collar, shorts hem, or trouser cuffs that a later mask would clip. |

An image can pass the file checks and still be `FAIL` on this sheet.

### Acceptance rule for choosing a provider

A provider is eligible for the pipeline only when all four samples:

- return a real image, not an error and not a placeholder
- keep the mannequin pose and framing close enough that the garment can be extracted and placed on the original 1122×1402 canvas
- keep colour and the defining hardware of that garment recognizable
- do not require a manual per-image reposition

If Try-On Max fails the pose test, do not continue to the other 18 products on that model. Stop and report the images. Local models stay blocked until a GPU is available. No fallback model is substituted without a written decision.

### Explicit non-results

- No try-on image has been generated.
- No latency number in this file was measured on this project.
- No claim is made that any candidate supports `men_mannequin.png`.
