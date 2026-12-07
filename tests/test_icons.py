"""Exercise the icon archive's public commands with local, synthetic packs."""

import base64
import hashlib
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "icons.py"
NETWORK = "services/network.svg"
STORAGE = "services/storage.svg"
NETWORK_PNG = "services/network.png"
PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jS1kAAAAASUVORK5CYII="
)


def icon(color):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        f'<rect width="16" height="16" fill="{color}"/></svg>'
    ).encode("ascii")


class IconArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="icon-archive-test-")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.archive = self.work / "archive"
        self.catalog = self.work / "catalog.json"
        self.sources = {}

    def pack(self, filename, entries):
        path = self.work / filename
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name, data in entries:
                bundle.writestr(name, data)
        return path

    def source(self, pack_id, release, bundle):
        digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
        self.sources[pack_id] = {
            "name": pack_id.title(),
            "release": release,
            "page": "https://example.org/icons",
            "terms": "https://example.org/terms",
            "licenseNote": "Synthetic test fixture.",
            "url": None,
            "sha256": digest,
        }
        self.write_catalog()
        return digest

    def write_catalog(self):
        self.catalog.write_text(json.dumps({"version": 1, "sources": self.sources}), encoding="utf-8")

    def test_private_pack_can_reference_local_provenance_and_usage_notes(self):
        bundle = self.pack("internal.zip", [(NETWORK, icon("blue"))])
        self.source("internal", "one", bundle)
        notes = self.work / "notes"
        notes.mkdir()
        (notes / "origin.md").write_text("Internal component library.", encoding="utf-8")
        self.sources["internal"].update(page="notes/origin.md", terms="notes/usage.md")
        self.write_catalog()
        self.cli("fetch", "internal", "--file", bundle, success=False)
        (notes / "usage.md").write_text("Approved for internal diagrams.", encoding="utf-8")
        self.cli("fetch", "internal", "--file", bundle)
        self.assertIn(NETWORK, json.dumps(self.cli("search", "internal")))

    def cli(self, *arguments, success=True):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "--catalog", str(self.catalog),
             "--archive", str(self.archive), *map(str, arguments)],
            cwd=self.work, capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_import_is_repeatable_and_search_and_extraction_are_scoped(self):
        bundle = self.pack("example.zip", [(NETWORK, icon("blue")), (NETWORK_PNG, PIXEL), (STORAGE, icon("green"))])
        other = self.pack("other.zip", [("other/network.svg", icon("red"))])
        digest = self.source("example", "one", bundle)
        self.source("other", "one", other)
        self.assertIn("example", json.dumps(self.cli("list")))
        self.cli("fetch", "example", "--file", bundle, "--expect-sha256", digest)
        self.cli("fetch", "example", "--file", bundle)
        self.cli("fetch", "other", "--file", other)
        self.cli("verify", "example")

        found = json.dumps(self.cli("search", "example", "network.svg", "--limit", "1"))
        self.assertIn(NETWORK, found)
        self.assertNotIn(STORAGE, found)
        self.assertNotIn("other/network.svg", found)

        destination = self.work / "selected"
        self.cli("extract", "example", "--dest", destination, "--match", "network.svg")
        self.assertEqual((destination / NETWORK).read_bytes(), icon("blue"))
        self.assertFalse((destination / NETWORK_PNG).exists())
        self.assertFalse((destination / STORAGE).exists())
        self.assertFalse((destination / "other/network.svg").exists())

    def test_old_release_can_be_verified_and_extracted_after_catalog_update(self):
        old_pack = self.pack("old.zip", [(NETWORK, icon("blue"))])
        new_pack = self.pack("new.zip", [(NETWORK, icon("red")), (STORAGE, icon("gold"))])
        self.source("example", "one", old_pack)
        self.cli("fetch", "example", "--file", old_pack)
        self.source("example", "two", new_pack)
        self.cli("fetch", "example", "--file", new_pack)

        self.cli("verify", "example", "--release", "one")
        self.cli("verify", "example", "--release", "two")
        self.cli("extract", "example", "--release", "one", "--dest", self.work / "old")
        self.cli("extract", "example", "--dest", self.work / "current")
        self.assertEqual((self.work / "old" / NETWORK).read_bytes(), icon("blue"))
        self.assertFalse((self.work / "old" / STORAGE).exists())
        self.assertEqual((self.work / "current" / NETWORK).read_bytes(), icon("red"))
        self.assertEqual((self.work / "current" / STORAGE).read_bytes(), icon("gold"))

    def test_checksum_rejection_and_conflicting_release_preserve_archived_bytes(self):
        original = self.pack("original.zip", [(NETWORK, icon("blue"))])
        different = self.pack("different.zip", [(NETWORK, icon("red"))])
        self.source("example", "one", original)
        self.cli("fetch", "example", "--file", different, success=False)
        self.cli("fetch", "example", "--file", original, "--expect-sha256", "0" * 64, success=False)
        self.cli("verify", "example", success=False)
        self.cli("fetch", "example", "--file", original)

        self.source("example", "one", different)
        self.cli("fetch", "example", "--file", different, success=False)
        self.source("example", "one", original)
        self.cli("extract", "example", "--dest", self.work / "result")
        self.assertEqual((self.work / "result" / NETWORK).read_bytes(), icon("blue"))

    def test_existing_destination_is_preserved(self):
        bundle = self.pack("safe.zip", [(NETWORK, icon("blue"))])
        self.source("example", "one", bundle)
        self.cli("fetch", "example", "--file", bundle)
        existing = self.work / "existing"
        existing.mkdir()
        (existing / "owner.txt").write_bytes(b"keep")
        self.cli("extract", "example", "--dest", existing, success=False)
        self.assertEqual(list(existing.iterdir()), [existing / "owner.txt"])
        self.assertEqual((existing / "owner.txt").read_bytes(), b"keep")

    def test_destination_alias_cannot_write_into_the_archived_release(self):
        bundle = self.pack("safe.zip", [(NETWORK, icon("blue"))])
        self.source("example", "one", bundle)
        self.cli("fetch", "example", "--file", bundle)
        release = next(self.archive.rglob("source.zip")).parent
        alias = self.work / "sibling"
        alias.mkdir()
        destination = alias / ".." / release.relative_to(self.work) / "extracted"
        self.cli("extract", "example", "--dest", destination, success=False)
        self.assertFalse((release / "extracted").exists())

    def test_catalog_directory_filter_cannot_change_an_existing_release(self):
        bundle = self.pack("icons.zip", [(NETWORK, icon("blue")), ("legacy/old.svg", icon("red"))])
        self.source("example", "one", bundle)
        self.sources["example"]["includePrefixes"] = ["services/"]
        self.write_catalog()
        self.cli("fetch", "example", "--file", bundle)
        before = self.cli("search", "example")
        self.assertIn(NETWORK, json.dumps(before))
        self.assertNotIn("legacy/old.svg", json.dumps(before))
        self.sources["example"]["includePrefixes"] = ["legacy/"]
        self.write_catalog()
        self.cli("fetch", "example", success=False)
        self.cli("verify", "example", success=False)
        self.sources["example"]["release"] = "two"
        self.write_catalog()
        self.cli("fetch", "example", "--file", bundle)
        self.assertEqual(self.cli("search", "example", "--release", "one"), before)
        self.assertIn("legacy/old.svg", json.dumps(self.cli("search", "example")))

    def test_verify_detects_changed_archive_before_extracting(self):
        bundle = self.pack("intact.zip", [(NETWORK, icon("blue"))])
        self.source("example", "one", bundle)
        self.cli("fetch", "example", "--file", bundle)
        original = bundle.read_bytes()
        saved = [path for path in self.archive.rglob("*") if path.is_file()
                 and path.stat().st_size == len(original) and path.read_bytes() == original]
        self.assertTrue(saved, "Import should retain the original ZIP bytes for verification")
        for path in saved:
            path.write_bytes(original + b"modified")
        self.cli("verify", "example", success=False)
        destination = self.work / "after-corruption"
        self.cli("extract", "example", "--dest", destination, success=False)
        self.assertFalse(destination.exists())

    def test_archive_rejects_unsafe_paths_before_registering_a_release(self):
        names = ["../escaped.svg", "/absolute.svg", "C:/drive.svg", "icons/../escaped.svg",
                 r"icons\..\escaped.svg"]
        for number, name in enumerate(names):
            with self.subTest(name=name):
                pack_id = f"pack-{number}"
                bundle = self.pack(f"{number}.zip", [(NETWORK, icon("blue")), (name, icon("red"))])
                self.source(pack_id, "one", bundle)
                self.cli("fetch", pack_id, "--file", bundle, success=False)
                self.cli("verify", pack_id, success=False)
        self.assertFalse((self.work / "escaped.svg").exists())

    def test_links_and_encrypted_zip_members_are_rejected(self):
        link = zipfile.ZipInfo("link.svg")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        linked = self.pack("link.zip", [(link, b"fixture-target")])
        self.source("linked", "one", linked)
        self.cli("fetch", "linked", "--file", linked, success=False)

        encrypted = self.pack("encrypted.zip", [(NETWORK, icon("blue"))])
        # Mark the fixture member encrypted in both standard ZIP headers. The CLI
        # should reject that metadata before it attempts to read the entry.
        data = bytearray(encrypted.read_bytes())
        for signature, flag_offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            location = data.index(signature) + flag_offset
            flags = struct.unpack_from("<H", data, location)[0]
            struct.pack_into("<H", data, location, flags | 1)
        encrypted.write_bytes(data)
        self.source("encrypted", "one", encrypted)
        self.cli("fetch", "encrypted", "--file", encrypted, success=False)
        self.cli("verify", "linked", success=False)
        self.cli("verify", "encrypted", success=False)

    def test_declared_outside_symlink_is_never_opened_or_extracted(self):
        name = "docs/notice.svg"
        link = zipfile.ZipInfo(name)
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        payload = b"synthetic-link-payload"
        bundle = self.pack("ignored.zip", [(NETWORK, icon("blue")), (link, payload)])
        # Keep the ZIP structure intact and invalidate only the link's stored CRC.
        # Reading that member (including to inspect its target) would now fail.
        data = bytearray(bundle.read_bytes())
        data[data.index(payload)] ^= 1
        bundle.write_bytes(data)
        with zipfile.ZipFile(bundle) as packed:
            with self.assertRaises(zipfile.BadZipFile):
                packed.read(name)
        self.source("example", "one", bundle)
        self.sources["example"].update(includePrefixes=["services/"], ignoredSymlinks=[name])
        self.write_catalog()
        self.cli("fetch", "example", "--file", bundle)
        self.assertEqual(self.cli("verify", "example")["icons"], 1)
        self.assertEqual([row["path"] for row in self.cli("search", "example")["matches"]], [NETWORK])
        dest = self.work / "selected"
        self.cli("extract", "example", "--dest", dest)
        self.assertEqual((dest / NETWORK).read_bytes(), icon("blue"))
        self.assertFalse((dest / "docs").exists())
        receipt = json.loads(next(self.archive.rglob("manifest.json")).read_text(encoding="utf-8"))
        self.assertEqual(receipt["ignoredSymlinks"], [name])
        del self.sources["example"]["ignoredSymlinks"]
        self.write_catalog()
        self.cli("verify", "example", success=False)
        self.cli("fetch", "example", success=False)
        self.source("example", "two", self.pack("next.zip", [(NETWORK, icon("green"))]))
        self.cli("verify", "example", "--release", "one")

    def test_declared_symlinks_require_exact_names_types_and_disjoint_paths(self):
        def unix_link(name):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            return entry

        link = unix_link("docs/notice.svg")
        other = unix_link("docs/second.svg")
        windows_link = unix_link(link.filename)
        windows_link.create_system = 0
        linked = (link, b"synthetic")
        child = (link.filename + "/child.txt", b"child")
        cases = [
            ("no-prefixes", [], [link.filename], [linked]),
            ("inside", ["services/", "docs/"], [link.filename], [linked]),
            ("ancestor", ["services/", link.filename + "/"], [link.filename], [linked]),
            ("traversal", ["services/"], ["docs/../file"], []),
            ("directory-name", ["services/"], ["docs/"], []),
            ("duplicate", ["services/"], [link.filename, link.filename], [linked]),
            ("missing", ["services/"], [link.filename], []),
            ("regular", ["services/"], [link.filename], [(link.filename, b"regular")]),
            ("directory", ["services/"], [link.filename], [(link.filename + "/", b"")]),
            ("non-unix", ["services/"], [link.filename], [(windows_link, b"synthetic")]),
            ("other-link", ["services/"], [link.filename], [linked, (other, b"other")]),
            ("link-first", ["services/"], [link.filename], [linked, child]),
            ("link-last", ["services/"], [link.filename], [child, linked]),
        ]
        for issue, prefixes, ignored, entries in cases:
            with self.subTest(issue=issue):
                bundle = self.pack(issue + ".zip", [(NETWORK, icon("blue")), *entries])
                self.source("example", "one", bundle)
                self.sources["example"].update(includePrefixes=prefixes, ignoredSymlinks=ignored)
                self.write_catalog()
                self.cli("fetch", "example", "--file", bundle, success=False)
                self.assertFalse((self.archive / "example/one").exists())

    def test_receipts_from_before_symlink_selection_remain_verifiable(self):
        bundle = self.pack("legacy.zip", [(NETWORK, icon("blue"))])
        self.source("example", "one", bundle)
        self.cli("fetch", "example", "--file", bundle)
        path = next(self.archive.rglob("manifest.json"))
        receipt = json.loads(path.read_text(encoding="utf-8"))
        del receipt["ignoredSymlinks"]
        path.write_text(json.dumps(receipt), encoding="utf-8")
        self.assertEqual(self.cli("verify", "example")["icons"], 1)


if __name__ == "__main__":
    unittest.main()
