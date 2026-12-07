"""Fetch, inventory, verify, search and extract versioned architecture icon packs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
PACK_LIMIT = 512 * MIB
EXPANDED_LIMIT = 2048 * MIB
IMAGE_LIMIT = 32 * MIB
ENTRY_LIMIT = 60_000
IMAGE_TYPES = {".svg", ".png"}
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.IGNORECASE)


def label(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", value):
        raise ValueError("Expected a portable source ID or release name")
    check_member(value)
    return value


def fingerprint(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", value):
        raise ValueError("Expected a 64-character SHA-256 fingerprint")
    return value.lower()


def https(url: str) -> str:
    if not isinstance(url, str):
        raise ValueError("Expected an HTTPS source URL")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("Source URLs must use HTTPS without embedded credentials")
    return url


class HttpsRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_member(name: str) -> tuple[str, ...]:
    parts = name.removesuffix("/").split("/")
    for part in parts:
        if (part in {"", ".", ".."} or part.endswith((" ", "."))
                or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                or DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" "))
                or part.casefold() == ".git"):
            raise ValueError("Archive contains a nonportable or unsafe path")
    return tuple(parts)


def read_json(path: Path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field: " + key)
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def check_selection(prefixes: list[str], links: list[str] | tuple[str, ...]) -> None:
    if not isinstance(prefixes, list):
        raise ValueError("includePrefixes must be an array of ZIP directory prefixes")
    for prefix in prefixes:
        if not isinstance(prefix, str) or not prefix.endswith("/"):
            raise ValueError("Directory prefixes must end with a slash")
        check_member(prefix)
    if not isinstance(links, (list, tuple)):
        raise ValueError("ignoredSymlinks must be an array of exact ZIP member names")
    normalized_prefixes = [unicodedata.normalize("NFC", prefix).casefold() for prefix in prefixes]
    seen = set()
    for link in links:
        if not isinstance(link, str) or link.endswith("/"):
            raise ValueError("An ignored symlink must name a file entry")
        check_member(link)
        name = unicodedata.normalize("NFC", link).casefold()
        if name in seen:
            raise ValueError("Duplicate ignored symlink name")
        if not prefixes or any(name.startswith(prefix) or prefix.startswith(name + "/")
                               for prefix in normalized_prefixes):
            raise ValueError("Ignored symlinks must be outside all selected directories")
        seen.add(name)


def read_catalog(path: Path) -> dict:
    data = read_json(path)
    if data.get("version") != 1 or not isinstance(data.get("sources"), dict):
        raise ValueError("Unsupported icon source catalog")
    for key, record in data["sources"].items():
        label(key)
        label(record["release"])
        for field in ("name", "licenseNote"):
            if not isinstance(record.get(field), str) or not record[field].strip():
                raise ValueError(f"Missing {field} in the {key} catalog entry")
        for field in ("page", "terms"):
            reference = record[field]
            if not isinstance(reference, str):
                raise ValueError("Expected a publisher URL or a local catalog reference")
            if reference.startswith("https://"):
                https(reference)
            elif not plain_path(path.parent.joinpath(*check_member(reference))).is_file():
                raise ValueError("Missing local catalog reference: " + reference)
        if record["url"] is not None:
            https(record["url"])
        if record["sha256"] is not None:
            fingerprint(record["sha256"])
        check_selection(record.get("includePrefixes", []), record.get("ignoredSymlinks", []))
    return data["sources"]


def plain_path(path: Path) -> Path:
    if ".." in path.parts:
        raise ValueError("Archive and output paths must not use parent-directory traversal")
    path = path.absolute()
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Destination and archive paths must not traverse links")
    return path


def scan(stream, limit: int, output=None) -> tuple[str, int]:
    hasher = hashlib.sha256()
    size = 0
    while chunk := stream.read(MIB):
        size += len(chunk)
        if size > limit:
            raise ValueError("Icon data exceeds the byte limit")
        hasher.update(chunk)
        if output is not None:
            output.write(chunk)
    return hasher.hexdigest(), size


def inventory(pack: zipfile.ZipFile, prefixes: list[str], ignored_symlinks: list[str] | tuple[str, ...] = ()) -> list[dict]:
    check_selection(prefixes, ignored_symlinks)
    entries = pack.infolist()
    if len(entries) > ENTRY_LIMIT or sum(item.file_size for item in entries) > EXPANDED_LIMIT:
        raise ValueError("Icon archive exceeds the entry or expansion limit")
    known, directories, files, images = {}, set(), set(), []
    missing_links = set(ignored_symlinks)
    for item in entries:
        parts = check_member(item.orig_filename)
        if item.flag_bits & 1:
            raise ValueError("Encrypted ZIP entries are unsupported")
        kind = stat.S_IFMT(item.external_attr >> 16)
        ignored = item.orig_filename in missing_links
        if ignored and (item.create_system != 3 or kind != stat.S_IFLNK or item.is_dir()):
            raise ValueError("Declared ignored entry is not a Unix symlink")
        if (not ignored and kind not in (0, stat.S_IFREG, stat.S_IFDIR)) or (item.external_attr & 0x400):
            raise ValueError("Archive contains a link or special file")
        for end in range(1, len(parts) + 1):
            name = "/".join(parts[:end])
            normalized = unicodedata.normalize("NFC", name).casefold()
            if known.setdefault(normalized, name) != name:
                raise ValueError("Archive contains colliding path spellings")
            is_dir = end < len(parts) or item.is_dir()
            if name in files or (not is_dir and name in directories):
                raise ValueError("Archive contains duplicate or conflicting paths")
            (directories if is_dir else files).add(name)
        if ignored:
            # Register the file path above so no other member can descend through it.
            # Its payload is never opened and the entry cannot reach the icon inventory.
            missing_links.remove(item.orig_filename)
            continue
        if (item.is_dir() or PurePosixPath(item.filename).suffix.lower() not in IMAGE_TYPES
                or "__MACOSX" in parts or parts[-1].startswith("._")
                or (prefixes and not item.filename.startswith(tuple(prefixes)))):
            continue
        if item.file_size > IMAGE_LIMIT:
            raise ValueError("An icon exceeds the per-image byte limit")
        with pack.open(item) as stream:
            digest, size = scan(stream, IMAGE_LIMIT)
        images.append({"path": item.filename, "sha256": digest, "bytes": size})
    if missing_links:
        raise ValueError("Expected ignored symlink is missing from the archive")
    if not images:
        raise ValueError("No SVG or PNG icons matched this source")
    return sorted(images, key=lambda item: item["path"])


def inspect(blob: Path, prefixes: list[str], ignored_symlinks: list[str] | tuple[str, ...] = ()) -> tuple[str, int, list[dict]]:
    with blob.open("rb") as stream:
        digest, size = scan(stream, PACK_LIMIT)
        stream.seek(0)
        with zipfile.ZipFile(stream) as pack:
            icons = inventory(pack, prefixes, ignored_symlinks)
    return digest, size, icons


def verify(folder: Path, key: str, source: dict, release: str) -> dict:
    receipt = read_json(plain_path(folder / "manifest.json"))
    if (receipt["version"] != 1 or receipt["id"] != key or receipt["release"] != release
            or not isinstance(receipt["includePrefixes"], list)):
        raise ValueError("Stored manifest does not match the requested source and release")
    ignored_symlinks = receipt.get("ignoredSymlinks", [])
    if release == source["release"]:
        if (receipt["includePrefixes"] != source.get("includePrefixes", [])
                or ignored_symlinks != source.get("ignoredSymlinks", [])):
            raise ValueError("Icon selection changed; choose a new catalog release")
        if source.get("sha256") and receipt["sha256"] != fingerprint(source["sha256"]):
            raise ValueError("Stored archive differs from the catalog pin")
    digest, size, icons = inspect(plain_path(folder / "source.zip"), receipt["includePrefixes"], ignored_symlinks)
    if digest != receipt["sha256"] or size != receipt["bytes"] or icons != receipt["icons"]:
        raise ValueError("Stored archive or icon inventory failed verification")
    return receipt


def fetch(folder: Path, key: str, source: dict, local: Path | None, expected: str | None) -> dict:
    pinned = fingerprint(source["sha256"]) if source["sha256"] else None
    if expected is not None:
        expected = fingerprint(expected)
        if pinned and expected != pinned:
            raise ValueError("Requested checksum differs from the catalog pin")
    expected = expected or pinned
    if folder.exists() and local is None:
        saved = verify(folder, key, source, source["release"])
        if expected and saved["sha256"] != expected:
            raise ValueError("Stored ZIP checksum mismatch")
        return saved
    if local is None and not source["url"]:
        raise ValueError("This source requires an official ZIP supplied with --file")
    if local is None and not expected:
        raise ValueError("Pin the official download in the catalog or supply --expect-sha256")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".import-", dir=folder.parent) as temp:
        staged = Path(temp) / "release"
        staged.mkdir()
        blob = staged / "source.zip"
        if local is None:
            request = Request(source["url"], headers={"User-Agent": "ArchitectureIconArchive/1"})
            stream = build_opener(HttpsRedirect()).open(request, timeout=60)
        else:
            stream = local.open("rb")
        with stream, blob.open("xb") as dest:
            digest, size = scan(stream, PACK_LIMIT, dest)
        if expected and digest != expected:
            raise ValueError("Downloaded or imported ZIP checksum mismatch")
        ignored_symlinks = source.get("ignoredSymlinks", [])
        with zipfile.ZipFile(blob) as pack:
            icons = inventory(pack, source.get("includePrefixes", []), ignored_symlinks)
        receipt = {"version": 1, "id": key, "release": source["release"], "name": source["name"],
                   "page": source["page"], "url": source["url"], "terms": source["terms"],
                   "licenseNote": source["licenseNote"], "includePrefixes": source.get("includePrefixes", []),
                   "ignoredSymlinks": ignored_symlinks, "method": "local-file" if local else "https",
                   "sha256": digest, "bytes": size, "icons": icons}
        (staged / "manifest.json").write_bytes((json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode())
        try:
            if not folder.exists():
                staged.rename(folder)
                return receipt
        except OSError:
            if not folder.is_dir():
                raise
        existing = verify(folder, key, source, source["release"])
        if existing["sha256"] != digest or existing["icons"] != icons:
            raise ValueError("A different archive already owns this release; select a new release name")
        return existing


def matching(receipt: dict, query: str) -> list[dict]:
    terms = query.casefold().split()
    return [row for row in receipt["icons"] if all(term in row["path"].casefold() for term in terms)]


def extract(folder: Path, receipt: dict, dest: Path, query: str) -> dict:
    dest = plain_path(dest)
    if dest.exists() or dest.is_relative_to(folder) or folder.is_relative_to(dest):
        raise ValueError("Choose a new destination outside the archived release")
    rows = matching(receipt, query)
    if not rows:
        raise ValueError("No icons matched the extraction query")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".extract-", dir=dest.parent) as temp:
        stage = Path(temp) / "icons"
        stage.mkdir()
        with zipfile.ZipFile(plain_path(folder / "source.zip")) as pack:
            for row in rows:
                output = stage.joinpath(*check_member(row["path"]))
                output.parent.mkdir(parents=True, exist_ok=True)
                with pack.open(row["path"]) as src, output.open("xb") as out:
                    digest, size = scan(src, IMAGE_LIMIT, out)
                if digest != row["sha256"] or size != row["bytes"]:
                    raise ValueError("Icon changed during extraction")
        if dest.exists():
            raise ValueError("Extraction destination already exists")
        stage.rename(dest)
    return {"id": receipt["id"], "release": receipt["release"], "count": len(rows), "destination": str(dest)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "catalog/sources.json")
    parser.add_argument("--archive", type=Path, default=ROOT / "archive")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List configured sources and locally archived releases")
    for name in ["fetch", "verify", "search", "extract"]:
        sub = commands.add_parser(name)
        sub.add_argument("id")
        if name == "fetch":
            sub.add_argument("--file", type=Path, help="Import a local publisher ZIP instead of downloading")
            sub.add_argument("--expect-sha256")
        else:
            sub.add_argument("--release", help="Select an older archived release")
        if name == "search":
            sub.add_argument("query", nargs="?", default="")
            sub.add_argument("--limit", type=int, default=30)
        if name == "extract":
            sub.add_argument("--dest", required=True, type=Path)
            sub.add_argument("--match", default="", help="Space-separated terms to match in archive paths")
    args = parser.parse_args()
    try:
        sources = read_catalog(args.catalog)
        archive = plain_path(args.archive)
        if args.command == "list":
            result = []
            for key, source in sorted(sources.items()):
                parent = plain_path(archive / key)
                releases = sorted(p.name for p in parent.iterdir() if not p.name.startswith(".")
                                  and (plain_path(p) / "manifest.json").is_file()) if parent.is_dir() else []
                result.append({"id": key, "name": source["name"], "release": source["release"],
                               "archivedReleases": releases, "page": source["page"]})
        else:
            key = label(args.id)
            if key not in sources:
                raise ValueError("Unknown source ID; see the list command")
            source = sources[key]
            release = label(getattr(args, "release", None) or source["release"])
            folder = plain_path(archive / key / release)
            receipt = (fetch(folder, key, source, args.file, args.expect_sha256) if args.command == "fetch"
                       else verify(folder, key, source, release))
            if args.command == "search":
                if args.limit < 1:
                    raise ValueError("Search limit must be positive")
                rows = matching(receipt, args.query)
                result = {"id": key, "release": release, "total": len(rows), "matches": rows[:args.limit]}
            elif args.command == "extract":
                dest = plain_path(args.dest)
                if dest.is_relative_to(archive):
                    raise ValueError("Extract icons outside the managed archive")
                result = extract(folder, receipt, dest, args.match)
            else:
                result = {field: receipt[field] for field in ("id", "release", "sha256", "bytes")}
                result["icons"] = len(receipt["icons"])
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RuntimeError, EOFError, zipfile.BadZipFile) as error:
        print(f"icons: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
