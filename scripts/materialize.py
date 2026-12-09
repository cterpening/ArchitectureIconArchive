"""Reproduce a project's exact icon set from a reviewed lock file."""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import unicodedata
import zipfile

import icons

RECEIPT = "icon-receipt.json"


def load_lock(lock: Path) -> tuple[dict, list]:
    sources = icons.read_catalog(lock)
    data = icons.read_json(lock)
    return validate_lock(sources, data["icons"])


def validate_lock(sources: dict, rows: list) -> tuple[dict, list]:
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
        raise ValueError("A lock needs between 1 and 1000 exact icon selections")
    if set(sources) != {row["source"] for row in rows}:
        raise ValueError("Lock sources must match the referenced sources")
    if any(not src["sha256"] for src in sources.values()):
        raise ValueError("Every source pack must have a SHA-256 pin")
    names = {RECEIPT}
    for row in rows:
        member, name = row["member"], row["name"]
        icons.check_member(member)
        icons.check_member(name)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}\.(?:svg|png)", name)
                or PurePosixPath(member).suffix.lower() != PurePosixPath(name).suffix):
            raise ValueError("Output names must be flat, lowercase SVG or PNG names of the original format")
        key = unicodedata.normalize("NFC", name).casefold()
        if key in names:
            raise ValueError("Duplicate output icon name")
        names.add(key)
        icons.fingerprint(row["sha256"])
    return sources, rows


def create_lock(catalog: Path, lock: Path, archive: Path, selections: list, offline: bool) -> dict:
    """Pin exact members from verified packages; never overwrite a consumer lock."""
    archive, lock = icons.plain_path(archive), icons.plain_path(lock)
    if lock.exists() or lock.is_relative_to(archive):
        raise ValueError("Choose a new lock file outside the archive")
    catalog_sources = icons.read_catalog(catalog)
    sources, indexed, rows = {}, {}, []
    for key, member, name in selections:
        icons.label(key)
        icons.check_member(member)
        if key not in sources:
            src = catalog_sources[key]
            if not src["sha256"]:
                raise ValueError("Lock creation requires an already-pinned source")
            # Local publisher references are relative to the original catalog.
            # Do not silently copy them into a lock somewhere else.
            if any(not src[field].startswith("https://") for field in ("page", "terms")):
                raise ValueError("Portable locks require HTTPS page and terms references")
            folder = icons.plain_path(archive / key / src["release"])
            receipt = (icons.verify(folder, key, src, src["release"]) if offline
                       else icons.fetch(folder, key, src, None, None))
            sources[key] = src
            indexed[key] = {row["path"]: row["sha256"] for row in receipt["icons"]}
        if member not in indexed[key]:
            raise ValueError(f"Archive does not contain the exact icon: {member}")
        rows.append({"name": name, "source": key, "member": member, "sha256": indexed[key][member]})
    validate_lock(sources, rows)
    result = {"version": 1, "sources": sources, "icons": sorted(rows, key=lambda row: row["name"])}
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("xb") as output:
        output.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    return result


def materialize(lock: Path, archive: Path, dest: Path, offline: bool = False) -> dict:
    sources, rows = load_lock(lock)
    archive, dest = icons.plain_path(archive), icons.plain_path(dest)
    if dest.exists() or dest.is_relative_to(archive) or archive.is_relative_to(dest):
        raise ValueError("Choose a new destination outside the managed archive")
    folders, inventories, origin = {}, {}, {}
    for key, src in sorted(sources.items()):
        folder = icons.plain_path(archive / key / src["release"])
        if offline:
            manifest = icons.verify(folder, key, src, src["release"])
        else:
            manifest = icons.fetch(folder, key, src, None, None)
        folders[key] = folder
        inventories[key] = {row["path"]: row for row in manifest["icons"]}
        origin[key] = {field: manifest[field] for field in ("release", "sha256")}
        origin[key].update({field: src[field] for field in ("page", "url", "terms", "licenseNote")})

    for row in rows:
        member = inventories[row["source"]].get(row["member"])
        if member is None or member["sha256"] != icons.fingerprint(row["sha256"]):
            raise ValueError(f"Locked icon is missing or changed: {row['member']}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    result = {"version": 1, "sources": origin, "icons": []}
    with tempfile.TemporaryDirectory(prefix=".materialize-", dir=dest.parent) as temp:
        stage = Path(temp) / "icons"
        stage.mkdir()
        for key, folder in folders.items():
            with zipfile.ZipFile(icons.plain_path(folder / "source.zip")) as pack:
                for row in (r for r in rows if r["source"] == key):
                    member = inventories[key][row["member"]]
                    with pack.open(row["member"]) as data, (stage / row["name"]).open("xb") as output:
                        digest, size = icons.scan(data, icons.IMAGE_LIMIT, output)
                    if (digest, size) != (member["sha256"], member["bytes"]):
                        raise ValueError("Icon changed during extraction")
                    result["icons"].append({**row, "sha256": digest, "bytes": size})
        result["icons"].sort(key=lambda r: r["name"])
        (stage / RECEIPT).write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
        if dest.exists():
            raise ValueError("Extraction destination already exists")
        stage.rename(dest)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True, help="Reviewed project lock JSON")
    parser.add_argument("--archive", type=Path, default=icons.ROOT / "archive", help="Shared ZIP cache")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dest", type=Path, help="New output directory")
    mode.add_argument("--pin", action="append", nargs=3, metavar=("SOURCE", "MEMBER", "OUTPUT"),
                      help="Create a new lock from this exact member; repeat for more icons")
    parser.add_argument("--catalog", type=Path, default=icons.ROOT / "catalog/sources.json",
                        help="Source catalog when creating a lock")
    parser.add_argument("--offline", action="store_true", help="Require previously cached ZIPs; never download")
    args = parser.parse_args()
    try:
        result = (create_lock(args.catalog, args.lock, args.archive, args.pin, args.offline)
                  if args.pin else materialize(args.lock, args.archive, args.dest, args.offline))
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RuntimeError, EOFError, zipfile.BadZipFile) as exc:
        print(f"materialize: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
