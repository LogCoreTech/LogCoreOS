"""The library: reference pages in markdown that the AI can search and read.

Pages live in a `Library/` folder: USERS/_household/Library/ for the family's
pages (everyone but Guests reads them), USERS/<name>/Library/ for one
person's own (only they do). Front matter such as `last_updated` and
`status` is read when a page has it. The index (documents table, kind
"library") is kept in step by documents_service.reconcile().

`import_folder` brings a folder of pages in (for example an existing
notes/knowledge folder): it copies .md files into one Library and indexes
them. It never deletes anything and never overwrites a page that changed.
"""

import shutil
from pathlib import Path
from typing import Any

from module_registry import search_snippet
from services import documents_service
from services.file_service import user_path
from services.store import documents
from services.store.scoped import FAMILY_STORE

KIND = "library"


def library_root(store: str) -> Path:
    return user_path(store) / documents_service.LIBRARY_FOLDER


def _stores_for(user: dict) -> list[str]:
    from services import family_scope

    if family_scope.is_guest(user):
        return [user["name"]]
    return [user["name"], FAMILY_STORE]


def _page_file(store: str, path: str) -> Path:
    if not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError("Invalid page path")
    root = library_root(store).resolve()
    file = (root / f"{path}.md").resolve()
    if root not in file.parents:
        raise ValueError("Invalid page path")
    return file


def search(user: dict, query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Pages this person may read that match `query`, best first, each with
    a short bit of text around the match."""
    out = []
    for row in documents.search(query, _stores_for(user), (KIND,), limit=limit):
        text = ""
        try:
            text = _page_file(row["store"], row["path"]).read_text(errors="replace")
        except (OSError, ValueError):
            pass
        out.append(
            {
                "path": row["path"],
                "title": row["title"],
                "family": row["store"] == FAMILY_STORE,
                "last_updated": (row["meta"] or {}).get("last_updated"),
                "status": row["status"],
                "snippet": search_snippet(documents_service.parse_front_matter(text)[1], query),
            }
        )
    return out


def read(user: dict, path: str, family: bool | None = None) -> dict[str, Any] | None:
    """One page by its path in a library. `family=None` looks in the
    person's own library first, then the family's."""
    stores = _stores_for(user)
    if family is True:
        stores = [s for s in stores if s == FAMILY_STORE]
    elif family is False:
        stores = [user["name"]]
    for store in stores:
        file = _page_file(store, path)
        if file.is_file():
            text = file.read_text(errors="replace")
            fields, body = documents_service.parse_front_matter(text)
            return {
                "path": path,
                "family": store == FAMILY_STORE,
                "title": documents_service.title_of(path, body, fields),
                "fields": fields,
                "content": text,
            }
    return None


def import_folder(source: Path, store: str, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    """Copy every .md file under `source` into `store`'s Library, keeping
    subfolders, then index them. Skips hidden files and any top-level folder
    named in `exclude`. A page that already exists is replaced only when the
    library copy is unchanged since the last import (same size and time as
    the source it came from); otherwise it is kept and reported."""
    source = Path(source).resolve()
    if not source.is_dir():
        raise ValueError(f"Not a folder: {source}")
    target_root = library_root(store)
    copied, kept, skipped = [], [], []
    for file in sorted(source.rglob("*.md")):
        rel = file.relative_to(source)
        if any(part.startswith(".") for part in rel.parts) or (
            len(rel.parts) > 1 and rel.parts[0] in exclude
        ):
            skipped.append(rel.as_posix())
            continue
        dest = target_root / rel
        if dest.exists():
            row = documents.get(KIND, store, rel.with_suffix("").as_posix())
            unchanged_since_import = row is not None and (
                row["size"] == dest.stat().st_size and row["mtime"] == dest.stat().st_mtime
            )
            if not unchanged_since_import:
                kept.append(rel.as_posix())
                continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, dest)
        copied.append(rel.as_posix())
    documents_service.reconcile_store(store)
    return {"copied": copied, "kept_local_changes": kept, "skipped": skipped, "store": store}


def main(argv: list[str] | None = None) -> int:
    """python -m services.library_service SOURCE --owner NAME [--family] [--exclude DIR ...]"""
    import argparse
    import json

    from services import auth_service, db

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("source")
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--owner", help="the account whose private library gets the pages")
    who.add_argument("--family", action="store_true", help="the family library instead")
    parser.add_argument("--exclude", nargs="*", default=[], help="top-level folders to leave out")
    args = parser.parse_args(argv)
    db.open_pool()
    if args.family:
        store = FAMILY_STORE
    else:
        if auth_service.get_user_by_name(args.owner) is None:
            parser.error(f"no account named {args.owner!r}")
        store = args.owner
    result = import_folder(Path(args.source), store, tuple(args.exclude))
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in result.items()}))
    for rel in result["kept_local_changes"]:
        print(f"kept (changed in the library since the last import): {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
