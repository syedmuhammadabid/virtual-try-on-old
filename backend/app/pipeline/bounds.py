"""Foreground bounds for a product or mannequin on a plain background."""

import io

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict

from app.domain.errors import IngestionError


class BoundingBox(BaseModel):
    """Pixel box in the image's own coordinate system. Origin is the top left."""

    model_config = ConfigDict(frozen=True)

    x: int
    y: int
    width: int
    height: int

    def contains(self, other: "BoundingBox") -> bool:
        return (
            other.x >= self.x
            and other.y >= self.y
            and other.x + other.width <= self.x + self.width
            and other.y + other.height <= self.y + self.height
        )


def foreground_bounds(png_bytes: bytes, threshold: int = 18) -> BoundingBox | None:
    """Box around pixels that differ from the corner background colour."""
    image = _open_rgb(png_bytes)
    rgb = np.asarray(image, dtype=np.int16)
    corners = np.stack((rgb[0, 0], rgb[0, -1], rgb[-1, 0], rgb[-1, -1]))
    background = np.median(corners, axis=0)
    distance = np.max(np.abs(rgb - background), axis=2)
    mask = np.where(distance > threshold, np.uint8(255), np.uint8(0))
    points = cv2.findNonZero(mask)
    if points is None:
        return None
    x, y, width, height = cv2.boundingRect(points)
    return BoundingBox(x=int(x), y=int(y), width=int(width), height=int(height))


def _open_rgb(png_bytes: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(png_bytes)) as image:
            image.load()
            return image.convert("RGB")
    except (OSError, ValueError) as exc:
        raise IngestionError("corrupt_image", "The normalized image could not be read.") from exc
