"""Helpers for the data the removed Business workspace and Team pool left on
disk (USERS/{name}/Business/ and USERS/_team/) — never read by the app, never
deleted, but people can be told it exists and download a copy of it
(docs/FAMILY-CONVERSION-PLAN.md)."""

import io
import json
import zipfile
from pathlib import Path

# Operational/credential files that sit inside a user's folder but aren't part
# of their portable Brain data — excluded from every export (notably
# simplefin.json: the SimpleFIN bank-access URL is admin-only-reveal, and an
# export must not become a side channel around that).
EXCLUDED_FILENAMES = {"push_subscription.json", "simplefin.json"}


def has_real_data(folder: Path) -> bool:
    """True if `folder` holds anything beyond placeholder files and empty
    JSON collections — what a person would actually miss."""
    if not folder.is_dir():
        return False
    for f in folder.rglob("*"):
        if not f.is_file() or f.name == ".gitkeep":
            continue
        if f.suffix == ".json":
            try:
                content = json.loads(f.read_text())
            except (OSError, ValueError):
                return True
            if isinstance(content, dict):
                if any(v not in (None, "", 0, False, [], {}) for v in content.values()):
                    return True
                continue
            if content:
                return True
            continue
        if f.stat().st_size > 0:
            return True
    return False


def zip_folder(folder: Path) -> io.BytesIO:
    """The folder's files as an in-memory zip (paths relative to the folder)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if folder.exists():
            for f in folder.rglob("*"):
                if f.is_file() and f.name not in EXCLUDED_FILENAMES:
                    zf.write(f, f.relative_to(folder))
    buf.seek(0)
    return buf
