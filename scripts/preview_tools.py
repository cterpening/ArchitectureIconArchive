"""Build an offline tool icon sheet from verified local packs."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path, PurePosixPath
import sys
import tempfile
from urllib.parse import quote
import zipfile

import icons


NOTICES = {
    "devicon": ["devicon-LICENSE.txt"],
    "simple-icons": ["simple-icons-LICENSE.md", "simple-icons-DISCLAIMER.md"],
    "lobe-icons": ["lobe-icons-LICENSE.txt"],
}


def page(sections, sources):
    parts = ['''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; base-uri 'none'">
<title>DevOps and AI tool icons</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#18222c;font:16px/1.5 Inter,"Segoe UI",sans-serif}
main{max-width:1080px;margin:auto;padding:2rem 1.25rem 3rem}h1,h2,h3{line-height:1.2}h1{margin-bottom:.5rem}
h2{margin:2.2rem 0 1rem}h3{margin:.7rem 0 .15rem;font-size:1rem}a{color:#164d76;text-underline-offset:3px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(185px,100%),1fr));gap:.75rem}
article{background:white;border:1px solid #cdd5dc;border-radius:.5rem;padding:1rem}
article img{width:48px;height:48px;object-fit:contain;display:block}article a{font: .82rem/1.4 ui-monospace,monospace;overflow-wrap:anywhere}
footer{margin-top:2rem;border-top:1px solid #b8c3cd}footer li{margin:.3rem 0}p{max-width:75ch}
</style></head><body><main><h1>DevOps and AI tool icons</h1>
<p>Open a filename to use its SVG in a diagram. These samples come from community-maintained collections.</p>''']
    for section in sections:
        parts.append('<section><h2>' + escape(section["name"]) + '</h2><div class="grid">')
        for row in section["tools"]:
            href = escape(quote(row["file"]))
            name = escape(PurePosixPath(row["file"]).name)
            parts.append(f'<article><img src="{href}" alt=""><h3>{escape(row["name"])}</h3>'
                         f'<a href="{href}">{name}</a></article>')
        parts.append('</div></section>')
    parts.append('<footer><h2>Sources and usage terms</h2><ul>')
    for key, source in sources.items():
        links = " · ".join(f'<a href="notices/{name}">{escape(name)}</a>' for name in NOTICES[key])
        parts.append(f'<li><a href="{escape(icons.https(source["page"]))}">{escape(source["name"])}</a>'
                     f' ({escape(source["release"])}) · <a href="{escape(icons.https(source["terms"]))}">Terms</a> · {links}</li>')
    parts.append('</ul><a href="manifest.json">Source paths and SHA-256 fingerprints</a></footer></main></body></html>\n')
    return "\n".join(parts).encode("utf-8")


def build_files(catalog, archive, examples):
    files, used = {}, {}
    sections = icons.read_json(examples)["sections"]
    selections = {}
    for section in sections:
        for row in section["tools"]:
            selections.setdefault(row["source"], []).append(row)

    for key, selected in selections.items():
        source = catalog[key]
        folder = icons.plain_path(archive / icons.label(key) / source["release"])
        if not folder.is_dir():
            raise ValueError(f"Fetch the {key} pack before building the preview")
        receipt = icons.verify(folder, key, source, source["release"])
        used[key] = {"name": source["name"], "release": source["release"], "sha256": receipt["sha256"],
                     "page": source["page"], "terms": source["terms"]}
        for name in NOTICES[key]:
            files["notices/" + name] = (icons.ROOT / "notices" / name).read_bytes()
        with zipfile.ZipFile(icons.plain_path(folder / "source.zip")) as pack:
            for row in selected:
                parts = icons.check_member(row["member"])
                target = "icons/" + parts[-1]
                if not target.endswith(".svg") or target.casefold() in {p.casefold() for p in files}:
                    raise ValueError("Each example needs a distinct SVG filename")
                suffix = "/" + "/".join(parts)
                candidates = [item for item in receipt["icons"] if ("/" + item["path"]).endswith(suffix)]
                if len(candidates) != 1:
                    raise ValueError(f'{key} must have one exact match for {row["member"]}, found {len(candidates)}')
                item = candidates[0]
                with pack.open(item["path"]) as stream:
                    raw = stream.read(item["bytes"] + 1)
                if len(raw) != item["bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
                    raise ValueError(f'Icon failed verification: {item["path"]}')
                files[target] = raw
                row.update(file=target, member=item["path"], sha256=item["sha256"], bytes=item["bytes"])
    files["index.html"] = page(sections, used)
    files["manifest.json"] = (json.dumps({"sources": used, "sections": sections}, ensure_ascii=False, indent=2)
                              + "\n").encode("utf-8")
    return files


def publish(dest, files):
    if dest.exists():
        paths = {dest / name for name in files}
        allowed_dirs = {p.parent for p in paths}
        if not dest.is_dir() or set(dest.rglob("*")) != (paths | allowed_dirs) - {dest}:
            raise ValueError("Destination has different contents; choose a new preview directory")
        for name, raw in files.items():
            item = icons.plain_path(dest / name)
            if not item.is_file() or item.stat().st_size != len(raw) or item.read_bytes() != raw:
                raise ValueError("Existing preview differs; choose a new directory")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tool-preview-", dir=dest.parent) as temp:
        stage = Path(temp) / "preview"
        stage.mkdir()
        for name, raw in files.items():
            item = stage / name
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_bytes(raw)
        stage.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=icons.ROOT / "catalog/sources.json")
    parser.add_argument("--archive", type=Path, default=icons.ROOT / "archive")
    parser.add_argument("--examples", type=Path, default=icons.ROOT / "examples/tools.json")
    parser.add_argument("--dest", type=Path, default=icons.ROOT / ".cache/tool-icons")
    args = parser.parse_args()
    try:
        archive = icons.plain_path(args.archive)
        dest = icons.plain_path(args.dest)
        if dest.is_relative_to(archive) or archive.is_relative_to(dest):
            raise ValueError("Choose a preview directory separate from the archive")
        files = build_files(icons.read_catalog(args.catalog), archive, args.examples)
        publish(dest, files)
        print(json.dumps({"icons": sum(name.startswith("icons/") for name in files), "index": str(dest / "index.html")}))
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as error:
        print(f"preview: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
