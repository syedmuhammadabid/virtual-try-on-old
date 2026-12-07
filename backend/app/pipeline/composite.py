"""Build the mannequin, transparent, and overlay outputs from one garment layer.

The mannequin image is never resized. A layer with a different canvas is rejected.
"""

import re
from pathlib import Path

import numpy as np
from PIL import Image

from app.domain.errors import IngestionError

_SLUG = re.compile(r"[^a-z0-9]+")


class CompositeImages:
    """Three views of one blend. The transparent array is the garment layer."""

    def __init__(self, mannequin: Image.Image, transparent: Image.Image, overlay: Image.Image, source: Image.Image) -> None:
        self.mannequin = mannequin
        self.transparent = transparent
        self.overlay = overlay
        self.source = source


def product_slug(name: str) -> str:
    """Turn a product label into a single filename stem."""
    slug = _SLUG.sub("_", name.strip().lower()).strip("_")
    if not slug or slug in {".", ".."}:
        raise IngestionError("invalid_name", "The product name is not usable as a filename.")
    return slug[:60]


def composite_layer(mannequin: Image.Image, garment_layer: Image.Image) -> CompositeImages:
    """Composite one RGBA layer. Both deliverables use that same array."""
    if mannequin.size != garment_layer.size:
        raise IngestionError(
            "canvas_mismatch",
            "The garment layer must already match the mannequin canvas. It was not resized.",
        )
    base = np.asarray(mannequin.convert("RGB"), dtype=np.uint8)
    layer = np.asarray(garment_layer.convert("RGBA"), dtype=np.uint8).copy()
    blended = _blend(base, layer)
    overlay = _blend(base, layer)
    return CompositeImages(
        mannequin=Image.fromarray(blended, mode="RGB"),
        transparent=Image.fromarray(layer, mode="RGBA"),
        overlay=Image.fromarray(overlay, mode="RGB"),
        source=Image.fromarray(layer, mode="RGBA"),
    )


def write_composite(images: CompositeImages, output_dir: Path, product_name: str) -> dict[str, str]:
    """Write PNG deliverables and the untouched layer. Names cannot leave the directory."""
    slug = product_slug(product_name)
    filenames = {
        "mannequin": f"{slug}_mannequin.png",
        "transparent": f"{slug}_transparent.png",
        "overlay": f"{slug}_overlay.png",
        "source": f"{slug}_source.png",
    }
    payloads = {
        "mannequin": (images.mannequin, "PNG"),
        "transparent": (images.transparent, "PNG"),
        "overlay": (images.overlay, "PNG"),
        "source": (images.source, "PNG"),
    }
    written: dict[str, str] = {}
    for role, filename in filenames.items():
        path = safe_output_path(output_dir, filename)
        image, image_format = payloads[role]
        image.save(path, format=image_format)
        written[role] = filename
    return written


def _blend(base: np.ndarray, layer: np.ndarray) -> np.ndarray:
    alpha = layer[:, :, 3].astype(np.uint16)
    colour = layer[:, :, :3].astype(np.uint16)
    underneath = base.astype(np.uint16)
    inverse = np.uint16(255) - alpha
    mixed = colour * alpha[:, :, None] + underneath * inverse[:, :, None]
    return ((mixed + np.uint16(127)) // np.uint16(255)).astype(np.uint8)


def safe_output_path(output_dir: Path, filename: str) -> Path:
    root = output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    candidate = (root / Path(filename).name).resolve()
    if not candidate.is_relative_to(root):
        raise IngestionError("path_traversal", "The output filename escapes the output directory.")
    return candidate
