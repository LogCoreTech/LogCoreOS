"""The instance owner's private layer folder (LAYER_PATH, mounted read-only).

A layer is optional: a plain install has none and every function here returns
an empty result. What a layer can hold is documented in
docs/MODULE_AUTHORING.md ("Private layer"). Modules from a layer are wired in
by module_packages/__init__.py; this service covers the non-code parts.
"""

import json
import logging
from pathlib import Path

from config import settings

logger = logging.getLogger("logcore.layer")

FAMILY_NOTES_MAX_BYTES = 20_000

_notes_cache: dict[str, tuple[float, str]] = {}


def layer_root() -> Path | None:
    raw = (settings.layer_path or "").strip()
    if not raw:
        return None
    root = Path(raw)
    return root if root.is_dir() else None


def family_notes() -> str:
    """`ai/family.md` from the layer: shared notes every member's AI reads
    (who's who, house rules). Cached by mtime, capped at FAMILY_NOTES_MAX_BYTES.
    Empty string when there's no layer or no file."""
    root = layer_root()
    if root is None:
        return ""
    path = root / "ai" / "family.md"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return ""
    cached = _notes_cache.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    text = raw[:FAMILY_NOTES_MAX_BYTES].decode("utf-8", errors="ignore").strip()
    if len(raw) > FAMILY_NOTES_MAX_BYTES:
        text += "\n\n(Family notes truncated: the file is over 20 KB.)"
    _notes_cache[str(path)] = (mtime, text)
    return text


def layer_config() -> dict:
    """`layer.json` from the layer (free-form settings the layer's own modules
    read, e.g. which users a private module is for). {} when absent/invalid."""
    root = layer_root()
    if root is None:
        return {}
    path = root / "layer.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("layer.json could not be read — ignored")
        return {}
    return data if isinstance(data, dict) else {}


DEFAULT_BRAND = {
    "name": "LogCore OS",
    "shortName": "LogCore",
    "description": "Your values-driven family life operating system",
    "accentHex": "#f97316",
}


def brand() -> dict:
    """App name/colors: `brand/brand.json` from the layer over DEFAULT_BRAND.
    The frontend reads the same file at build time (src/lib/brand.js)."""
    out = dict(DEFAULT_BRAND)
    root = layer_root()
    if root is None:
        return out
    try:
        data = json.loads((root / "brand" / "brand.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return out
    except (OSError, ValueError):
        logger.warning("brand/brand.json could not be read — default brand used")
        return out
    if isinstance(data, dict):
        for key in DEFAULT_BRAND:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                out[key] = value.strip()
    return out


def brand_icon(filename: str) -> Path | None:
    """A layer's own app icon (`brand/public/<filename>`), served as-is (never
    hue-recolored: the recolor is tuned to the stock orange icon)."""
    root = layer_root()
    if root is None:
        return None
    path = root / "brand" / "public" / filename
    return path if path.is_file() else None
