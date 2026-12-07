# Image Quality

Machine checks and visual review are separate. A passing dimension or pixel check does not mean the garment looks correct. Visual status stays `REVIEW_REQUIRED` until a person inspects a real render.

The locked canvas is 1122×1402. Both public PNGs come from one garment layer. The mannequin file is not resized on its own.

## Checks

| Check | Pass condition | What it does not prove |
| --- | --- | --- |
| `canvas_dimensions` | Mannequin, transparent, and overlay PNGs match the reference size. | The garment fits the body. |
| `alpha_channel` | The transparent file is RGBA. | Edges are clean. |
| `transparent_background` | At least one pixel has alpha 0. | Openings and gaps are the right ones. |
| `bounding_box` | Fully opaque garment pixels match the pixels changed on the mannequin. | Pattern or colour fidelity. |
| `opaque_rgb` | Opaque garment RGB equals the mannequin output at the same coordinates, and the overlay equals that mannequin output. | Partial-alpha blending looks natural. |
| `clipping` | Garment alpha does not touch the canvas border. | Sleeves or hems are complete. |
| `placement` | Opaque bounds sit inside the recorded placement region. | Shoulder, collar, and waist alignment. |
| `file_integrity` | The three PNGs reopen at the reference size, with RGBA only on the transparent file. | The picture is the requested garment. |
| `alpha_edge` | Always `REVIEW_REQUIRED`. The report counts partial-alpha pixels. | A machine pass. This check never passes. |
| `review_status` | `REVIEW_REQUIRED` when every machine check passed, otherwise `FAIL`. | Human approval. |

`machine_status` is `PASS` only when every check except `alpha_edge` and `review_status` is `PASS`. `visual_status` is always `REVIEW_REQUIRED`.

## Executed results

### Synthetic layer on the real mannequin

`test_real_mannequin_canvas_keeps_one_layer_alignment` composites a drawn patch onto `assets/00_mannequin/men_mannequin.png`.

| Check | Result |
| --- | --- |
| Canvas 1122×1402 | PASS |
| Alpha channel | PASS |
| Transparent background | PASS |
| Bounding box | PASS |
| Opaque RGB and overlay equality | PASS |
| Clipping | PASS |
| Placement inside the torso region | PASS |
| File integrity | PASS |
| Alpha edge | REVIEW_REQUIRED |
| Machine status | PASS |
| Visual status | REVIEW_REQUIRED |

The report is marked `synthetic_fixture`. The source mannequin bytes are unchanged. A later test moves one opaque pixel and records `opaque_rgb` FAIL, machine FAIL, and review FAIL. Visual status remains `REVIEW_REQUIRED`.

Extraction fixture tests also pass for RGBA output, preserved opaque RGB, an interior opening that stays transparent, and residue removal. Edge inspection stays `REVIEW_REQUIRED`.

### Phase 8 priority garments

Command:

```text
python -m app.cli benchmark --provider none --output ..\storage\benchmarks
```

The four runs are midnight pique, burgundy fleece, forest technical shorts, and charcoal trousers. Provider `none` returned `unavailable`. No mannequin, transparent, or overlay PNG was written.

| Sample | Generation | Machine | Visual | Deliverables |
| --- | --- | --- | --- | --- |
| midnight_pique | failed, `unavailable` | FAIL | REVIEW_REQUIRED | 0 |
| burgundy_fleece | failed, `unavailable` | FAIL | REVIEW_REQUIRED | 0 |
| forest_technical | failed, `unavailable` | FAIL | REVIEW_REQUIRED | 0 |
| charcoal_flat_front | failed, `unavailable` | FAIL | REVIEW_REQUIRED | 0 |

Image checks are FAIL with the detail `Not measured: the provider did not return an image.` `alpha_edge` and `review_status` are `REVIEW_REQUIRED`. Reports are in `storage/benchmarks/`.

There is no real try-on render to inspect. Colour, texture, logos, seams, and fit are not validated.
