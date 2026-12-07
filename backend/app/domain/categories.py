"""Catalogue of the supplied garment folders.

Classification is declared by the caller or guessed from a filename.
An unknown label is kept, with low confidence, and is not an exception.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Confidence = Literal["high", "low"]
Family = Literal["tops", "bottoms", "accessory"]


class CategoryInfo(BaseModel):
    """One supplied apparel category."""

    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    family: Family
    folder: str
    provider_category: str | None


class Classification(BaseModel):
    """How a run was categorised."""

    model_config = ConfigDict(frozen=True)

    category_id: str | None
    label: str
    family: Family | None
    provider_category: str | None
    folder: str | None
    confidence: Confidence
    low_confidence: bool
    source: Literal["declared", "filename", "unspecified"]


_CATEGORIES: tuple[CategoryInfo, ...] = (
    CategoryInfo(id="polo", label="Polo shirt", family="tops", folder="01_men_polo", provider_category="tops"),
    CategoryInfo(id="half_zip", label="Half-zip midlayer", family="tops", folder="02_men_half_zip_midlayer", provider_category="tops"),
    CategoryInfo(id="hoodie", label="Hoodie", family="tops", folder="03_men_hoodie", provider_category="tops"),
    CategoryInfo(id="cargo", label="Cargo pants", family="bottoms", folder="04_men_pants", provider_category="bottoms"),
    CategoryInfo(id="jogger", label="Jogger pants", family="bottoms", folder="05_men_jogger_pants", provider_category="bottoms"),
    CategoryInfo(id="trousers", label="Trousers", family="bottoms", folder="06_men_trousers", provider_category="bottoms"),
    CategoryInfo(id="shorts", label="Shorts", family="bottoms", folder="07_men_shorts", provider_category="bottoms"),
    CategoryInfo(id="belt", label="Belt", family="accessory", folder="08_men_belts", provider_category=None),
    CategoryInfo(id="socks", label="Socks", family="accessory", folder="09_men_socks", provider_category=None),
    CategoryInfo(id="cap", label="Cap", family="accessory", folder="10_men_caps", provider_category=None),
    CategoryInfo(id="beanie", label="Beanie", family="accessory", folder="11_men_beanies", provider_category=None),
)

_BY_ID = {item.id: item for item in _CATEGORIES}
_ALIASES = {
    "half-zip": "half_zip",
    "halfzip": "half_zip",
    "midlayer": "half_zip",
    "cargo_pants": "cargo",
    "pants": "cargo",
    "joggers": "jogger",
    "jogger_pants": "jogger",
    "trouser": "trousers",
    "short": "shorts",
    "belts": "belt",
    "sock": "socks",
    "caps": "cap",
    "beanies": "beanie",
    "polos": "polo",
    "hoodies": "hoodie",
}
_FILENAME_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("half-zip", "half_zip"),
    ("half_zip", "half_zip"),
    ("midlayer", "half_zip"),
    ("hoodie", "hoodie"),
    ("cargo", "cargo"),
    ("jogger", "jogger"),
    ("trouser", "trousers"),
    ("short", "shorts"),
    ("beanie", "beanie"),
    ("polo", "polo"),
    ("belt", "belt"),
    ("sock", "socks"),
    ("cap", "cap"),
)


def catalogue() -> tuple[CategoryInfo, ...]:
    return _CATEGORIES


def classify_garment(declared: str | None, filename: str) -> Classification:
    """Resolve a category. Family-only and unknown labels stay low confidence."""
    if declared is not None and declared.strip():
        return _from_declared(declared)
    guessed = _from_filename(filename)
    if guessed is not None:
        return _build(guessed, confidence="low", source="filename")
    return Classification(
        category_id=None,
        label="unspecified",
        family=None,
        provider_category=None,
        folder=None,
        confidence="low",
        low_confidence=True,
        source="unspecified",
    )


def _from_declared(declared: str) -> Classification:
    token = declared.strip().lower().replace(" ", "_")
    if token in {"tops", "bottoms", "accessory", "accessories"}:
        family: Family = "accessory" if token.startswith("accessor") else token
        return Classification(
            category_id=None,
            label=family,
            family=family,
            provider_category=None if family == "accessory" else family,
            folder=None,
            confidence="low",
            low_confidence=True,
            source="declared",
        )
    category_id = _ALIASES.get(token, token)
    info = _BY_ID.get(category_id)
    if info is None:
        return Classification(
            category_id=None,
            label=declared.strip(),
            family=None,
            provider_category=None,
            folder=None,
            confidence="low",
            low_confidence=True,
            source="declared",
        )
    return _build(info, confidence="high", source="declared")


def _from_filename(filename: str) -> CategoryInfo | None:
    lowered = filename.lower()
    matches = [category_id for keyword, category_id in _FILENAME_KEYWORDS if keyword in lowered]
    unique = list(dict.fromkeys(matches))
    if len(unique) != 1:
        return None
    return _BY_ID[unique[0]]


def _build(info: CategoryInfo, confidence: Confidence, source: Literal["declared", "filename"]) -> Classification:
    return Classification(
        category_id=info.id,
        label=info.label,
        family=info.family,
        provider_category=info.provider_category,
        folder=info.folder,
        confidence=confidence,
        low_confidence=confidence == "low",
        source=source,
    )
