"""Read the locked mannequin and derive placement bands.

Bands are geometric fractions of the foreground box. They are not pose keypoints.
"""

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.domain.categories import Classification
from app.domain.errors import IngestionError
from app.pipeline.bounds import BoundingBox, foreground_bounds

MANNEQUIN_WIDTH = 1122
MANNEQUIN_HEIGHT = 1402

_BANDS: tuple[tuple[str, float, float], ...] = (
    ("head", 0.00, 0.16),
    ("torso", 0.16, 0.46),
    ("hips", 0.46, 0.62),
    ("legs", 0.62, 0.92),
    ("feet", 0.92, 1.00),
)


class PlacementRegion(BaseModel):
    """A garment placement area on the original mannequin canvas."""

    model_config = ConfigDict(frozen=True)

    name: str
    box: BoundingBox
    method: Literal["geometric_bands"] = "geometric_bands"
    confidence: Literal["low"] = "low"


class MannequinAnalysis(BaseModel):
    """Dimensions and placement regions for one registered mannequin."""

    model_config = ConfigDict(frozen=True)

    mannequin_id: str
    width: int
    height: int
    mode: str
    sha256: str
    body_box: BoundingBox
    regions: tuple[PlacementRegion, ...]
    framing_preserved: bool = True


def analyze_mannequin(settings: Settings, mannequin_id: str = "men") -> MannequinAnalysis:
    """Load the supplied mannequin without resizing it."""
    if mannequin_id != "men":
        raise IngestionError("unknown_mannequin", "The requested mannequin is not registered.")
    path = settings.mannequin_path
    if not path.is_file():
        raise IngestionError("missing_mannequin", "The locked mannequin file is missing.")

    content = path.read_bytes()
    from app.pipeline.validation import validate_image

    validated = validate_image(path.name, content, "image/png", settings)
    if validated.width != MANNEQUIN_WIDTH or validated.height != MANNEQUIN_HEIGHT:
        raise IngestionError(
            "mannequin_dimensions",
            "The mannequin dimensions do not match the locked 1122 by 1402 canvas.",
        )
    if validated.mode != "RGB":
        raise IngestionError("mannequin_mode", "The locked mannequin must stay an RGB PNG.")

    body = foreground_bounds(validated.normalized_png)
    if body is None:
        raise IngestionError("mannequin_bounds", "The mannequin foreground could not be located.")

    return MannequinAnalysis(
        mannequin_id=mannequin_id,
        width=validated.width,
        height=validated.height,
        mode=validated.mode,
        sha256=hashlib.sha256(content).hexdigest(),
        body_box=body,
        regions=_regions(body),
    )


def select_placement(analysis: MannequinAnalysis, classification: Classification) -> PlacementRegion:
    """Pick a geometric band. The band is an estimate, so its confidence stays low."""
    by_name = {region.name: region for region in analysis.regions}
    category = classification.category_id
    if category in {"polo", "half_zip", "hoodie"}:
        return by_name["torso"]
    if category in {"shorts", "belt"}:
        return by_name["hips"]
    if category in {"trousers", "cargo", "jogger"}:
        return _span("lower_body", (by_name["hips"], by_name["legs"], by_name["feet"]))
    if category == "socks":
        return by_name["feet"]
    if category in {"cap", "beanie"}:
        return by_name["head"]
    if classification.family == "tops":
        return by_name["torso"]
    if classification.family == "bottoms":
        return _span("lower_body", (by_name["hips"], by_name["legs"], by_name["feet"]))
    return PlacementRegion(name="full_body", box=analysis.body_box)


def _regions(body: BoundingBox) -> tuple[PlacementRegion, ...]:
    regions: list[PlacementRegion] = []
    for name, start, end in _BANDS:
        y = body.y + int(body.height * start)
        bottom = body.y + int(body.height * end)
        regions.append(
            PlacementRegion(
                name=name,
                box=BoundingBox(x=body.x, y=y, width=body.width, height=max(bottom - y, 1)),
            )
        )
    return tuple(regions)


def _span(name: str, regions: tuple[PlacementRegion, ...]) -> PlacementRegion:
    left = min(region.box.x for region in regions)
    top = min(region.box.y for region in regions)
    right = max(region.box.x + region.box.width for region in regions)
    bottom = max(region.box.y + region.box.height for region in regions)
    return PlacementRegion(
        name=name,
        box=BoundingBox(x=left, y=top, width=right - left, height=bottom - top),
    )
