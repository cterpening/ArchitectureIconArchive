"""Reproduce the E42-33 review using pinned Git objects and genuine Azure V24 icons."""
import argparse
import ast
import base64
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import unquote_to_bytes
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "ADLC_Docs/diagrams/architecture"
VIEWS = ("overview", "network-connectivity")
SVG = "{http://www.w3.org/2000/svg}"


def git(checkout, *args):
    result = subprocess.run(["git", "-C", str(checkout), *args], stdout=subprocess.PIPE, check=True)
    return result.stdout


def export_files(checkout, revision, paths, target):
    """Read canonical bytes without executing or copying a checkout's working tree."""
    archive = git(checkout, "archive", "--format=zip", revision, "--", *paths)
    with ZipFile(io.BytesIO(archive)) as bundle:
        for item in bundle.infolist():
            if item.is_dir():
                continue
            dest = target / item.filename
            if not dest.resolve().is_relative_to(target):
                raise ValueError("Archive entry outside temporary source tree")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(bundle.read(item))


def export_runtime(checkout, revision, target):
    entry = "scripts/architecture_views.py"
    source = git(checkout, "show", f"{revision}:{entry}")
    declaration = next(node for node in ast.parse(source).body if isinstance(node, ast.Assign)
                       and any(getattr(t, "id", None) == "EXPORT_FILES" for t in node.targets))
    files = list(ast.literal_eval(declaration.value))
    export_files(checkout, revision, [*files, "tests/test_azure_iac_accuracy.py"], target)
    sys.path[:0] = [str(target / "scripts"), str(target / "tests")]


def export_module(checkout, revision, module, target):
    names = git(checkout, "ls-tree", "--name-only", "-z", f"{revision}:{module}").decode().split("\0")
    paths = [module + "/" + name for name in sorted(names) if name.endswith((".tf", ".tf.json", ".tofu", ".tofu.json"))]
    if not paths:
        raise ValueError(f"No configuration in pinned module {module}")
    export_files(checkout, revision, paths, target)


def verify_icons(files, assets):
    manifest = json.loads(files["icon-manifest.json"])["iconMap"]
    drawing = ET.fromstring(files["architecture.drawio"])
    if [p.get("id") for p in drawing.findall("diagram")] != list(VIEWS):
        raise ValueError("Draw.io must have both editable sheets")
    for view in VIEWS:
        nodes = {row["id"]: row["type"] for row in json.loads(files[view + ".model.json"])["nodes"]}
        svg = ET.fromstring(files[view + ".svg"])
        cards = {card.get("data-adlc-id"): card.find(SVG + "image") for card in svg.findall(SVG + "g")}
        graph = drawing.find(f"./diagram[@id='{view}']/mxGraphModel/root")
        icons = {cell.get("adlcPresentationFor"): cell for cell in graph.findall("mxCell[@adlcPresentationFor]")}
        if cards.keys() != nodes.keys() or icons.keys() != nodes.keys():
            raise ValueError(f"{view} icon coverage differs from its visible resources")
        for node, kind in nodes.items():
            raw = assets[kind]
            binding = manifest[kind]
            if sha256(raw).hexdigest() != binding["sha256"] or files[binding["path"]] != raw:
                raise ValueError(f"Packaged icon binding differs for {kind}")
            svg_uri = cards[node].get("href")
            prefix = "data:image/svg+xml;base64,"
            if not svg_uri.startswith(prefix) or base64.b64decode(svg_uri[len(prefix):], validate=True) != raw:
                raise ValueError(f"SVG image differs for {kind}")
            payload = icons[node].get("style").partition("image=data:image/svg+xml,")[2].partition(";")[0]
            if unquote_to_bytes(payload) != raw.removeprefix(b"\xef\xbb\xbf"):
                raise ValueError(f"Draw.io image differs for {kind}")


def case_package(case, config, source, revision, icon_pack, assets):
    import architecture_views
    import azure_iac
    import azure_iac_render
    import test_azure_iac_accuracy as accuracy

    module = case["module"]
    options = {"sourceDirectory": module, "engine": "terraform", "title": case["title"],
               "generatedAtUtc": config["generatedAtUtc"], "referenceUrl": None,
               "allowDiagnosticDraft": case["source"] == "corpus"}
    manifest, _ = azure_iac.select_sources(source, module, "terraform")
    manifest["sourceRevision"] = revision
    files = azure_iac_render.build(source, options, icons=icon_pack, saved_manifest=manifest)
    if "oracle" in case:
        if case["source"] == "corpus":
            digest = next(row[1] for row in accuracy.HOLDOUTS if row[0] == module)
            if accuracy.module_digest(source / module) != digest:
                raise ValueError(f"Original coverage fixture differs: {module}")
        accuracy.AzureAccuracy().verify_case(files, source, getattr(accuracy, case["oracle"]))
    else:
        facts = json.loads(files["facts.json"])
        if ([n["address"] for n in facts["resources"]] != ["azurerm_virtual_network." + "W" * 36]
                or facts["relationships"] or facts["status"] != "source-qualified-draft"):
            raise ValueError("Long-label fixture no longer isolates one VNet")
    verify_icons(files, assets)
    if case["source"] != "local":
        # The full upstream modules stay in their own repositories. Publish links to
        # the exact lines used by the independent oracle and bind the published HTML.
        base = config[case["source"]]["repository"] + "/blob/" + revision + "/"
        files["index.html"] = files["index.html"].replace(b'href="../../../../../', f'href="{base}'.encode())
        summary = json.loads(files["validation-summary.json"])
        summary["files"]["index.html"] = sha256(files["index.html"]).hexdigest()
        files["validation-summary.json"] = architecture_views.json_bytes(summary)
    return files


def review_page(cases):
    sections = []
    for case in cases:
        folder = case["id"] + "/v1/"
        title = escape(case["title"])
        pictures = []
        for view, label in zip(VIEWS, ("Overview", "Network and controls"), strict=True):
            url = folder + view + ".svg"
            pictures.append(f'<figure><figcaption><a href="{url}">{label} at full size</a></figcaption>'
                            f'<a href="{url}"><img src="{url}" alt="{title} — {label}"></a></figure>')
        sections.append(f'<section id="{case["id"]}"><h2>{title}</h2><p>{escape(case["description"])}</p>'
                        f'<p><a href="{folder}index.html">Resource details and coverage</a> · '
                        f'<a href="{folder}architecture.drawio">Editable Draw.io file</a></p>'
                        + "".join(pictures) + "</section>")
    nav = " · ".join(f'<a href="#{c["id"]}">{escape(c["title"])}</a>' for c in cases)
    header = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Azure network diagram review</title>
<style>
body{max-width:1080px;margin:2rem auto;padding:0 1rem;background:#f6f8fb;color:#152b3e;font:16px/1.55 Inter,"Segoe UI",Arial,sans-serif}
h1,h2{line-height:1.2}section{background:white;border:1px solid #cddbe5;padding:1.3rem;margin:1.7rem 0}
a{color:#00598e;text-underline-offset:3px}figure{margin:1rem 0}figcaption{margin-bottom:.4rem;font-weight:600}
img{display:block;width:100%;height:auto;border:1px solid #d7e0e6;box-sizing:border-box}
</style></head><body><h1>Azure network diagram review</h1>
<p>Open a drawing at full size to inspect its service icons and connections. Each case also includes a two-sheet editable Draw.io file.</p>"""
    return (header + f'<nav aria-label="Diagram cases">{nav}</nav><main>' + "".join(sections)
            + '</main><footer>Microsoft Azure architecture icons, V24.</footer></body></html>\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolkit", type=Path, required=True, help="AgenticDevelopment Git checkout")
    parser.add_argument("--corpus", type=Path, required=True, help="AzureArchitecture Git checkout")
    parser.add_argument("--icons", type=Path, required=True, help="Root of the extracted Azure V24 ZIP")
    parser.add_argument("--check", action="store_true", help="Regenerate in memory and verify the published review")
    args = parser.parse_args()
    config = json.loads((ROOT / "diagrams/cases.json").read_text(encoding="utf-8"))
    mapping = json.loads((ROOT / "diagrams/azure-icon-map.json").read_text(encoding="utf-8"))
    icon_root = args.icons.resolve()
    assets = {kind: (icon_root / path).read_bytes() for kind, path in mapping["iconMap"].items()}
    if {k: sha256(v).hexdigest() for k, v in assets.items()} != mapping["sha256"]:
        raise ValueError("Extracted service icons differ from the published Azure V24 bindings")
    output = {"index.html": review_page(config["cases"])}
    with tempfile.TemporaryDirectory(prefix="azure-icon-review-") as temp:
        scratch = Path(temp).resolve()
        export_runtime(args.toolkit, config["toolkit"]["revision"], scratch / "runtime")
        import azure_iac_render
        import diagram_tools
        icon_pack = azure_iac_render.prepare_icons(str(icon_root), mapping)
        checkouts = {"toolkit": args.toolkit, "corpus": args.corpus}
        for case in config["cases"]:
            origin = case["source"]
            revision = None
            if origin == "local":
                source = ROOT
            else:
                source = scratch / "inputs"
                revision = config[origin]["revision"]
                export_module(checkouts[origin], revision, case["module"], source)
            files = case_package(case, config, source, revision, icon_pack, assets)
            output.update({case["id"] + "/v1/" + name: raw for name, raw in files.items()})
    if args.check or OUTPUT.exists():
        actual = {p.relative_to(OUTPUT).as_posix() for p in OUTPUT.rglob("*") if p.is_file()}
        if set(output) != actual:
            raise ValueError(f"Published files differ: {sorted(set(output) ^ actual)}")
        for name, raw in output.items():
            if (OUTPUT / name).read_bytes() != raw:
                raise ValueError(f"Published bytes differ: {name}")
    else:
        diagram_tools.publish_bundle(OUTPUT, output)
    print(f"{len(config['cases'])} cases, 8 SVG views, 4 editable Draw.io files and {len(assets)} Azure V24 icons verified")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, AssertionError) as error:
        sys.exit(f"Diagram build failed: {error}")
