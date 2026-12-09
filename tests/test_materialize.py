"""Test the cross-project CLI with synthetic assets and a shared offline cache."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DATA = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><path d="M0 0h1v1Z"/></svg>'
MEMBER = "pack/network.svg"


class MaterializeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.archive = self.work / "archive"
        self.catalog = self.work / "catalog.json"
        self.lock = self.work / "consumer" / "icons.lock.json"
        self.destination = self.work / "consumer" / "assets"
        pack = self.work / "test.zip"
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr(MEMBER, DATA)
            z.writestr("pack/spare.svg", DATA)
        self.catalog.write_text(json.dumps({"version": 1, "sources": {"cloud": {
            "name": "Test cloud", "release": "v1", "page": "https://example.org/icons",
            "terms": "https://example.org/terms", "licenseNote": "Synthetic",
            "url": None, "sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
            "includePrefixes": ["pack/"],
        }}}))
        self.run_cli("icons.py", "--catalog", self.catalog, "--archive", self.archive,
                     "fetch", "cloud", "--file", pack)

    def run_cli(self, script, *args, succeeds=True):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                              cwd=self.work, capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0 if succeeds else 2, proc.stderr)
        return json.loads(proc.stdout) if succeeds else proc.stderr

    def command(self, *args, succeeds=True):
        return self.run_cli("materialize.py", "--archive", self.archive, "--lock", self.lock,
                            "--offline", *args, succeeds=succeeds)

    def pin(self):
        self.command("--catalog", self.catalog, "--pin", "cloud", MEMBER, "network.svg")

    def test_exact_lock_replays_without_the_source_catalog(self):
        self.pin()
        self.catalog.unlink()
        result = self.command("--dest", self.destination)
        self.assertEqual((self.destination / "network.svg").read_bytes(), DATA)
        self.assertEqual(result["sources"]["cloud"]["release"], "v1")
        self.assertEqual(result, json.loads((self.destination / "icon-receipt.json").read_text()))
        self.assertEqual(len(list(self.destination.iterdir())), 2)

    def test_wrong_member_digest_leaves_no_partial_output(self):
        self.pin()
        lock = json.loads(self.lock.read_text())
        lock["icons"][0]["sha256"] = "0" * 64
        self.lock.write_text(json.dumps(lock))
        self.assertIn("missing or changed", self.command("--dest", self.destination, succeeds=False))
        self.assertFalse(self.destination.exists())

    def test_refuses_duplicate_output_and_unsafe_alias(self):
        for alias in ("../network.svg", "network.svg", "network.png"):
            with self.subTest(alias=alias):
                self.command("--catalog", self.catalog, "--pin", "cloud", MEMBER, "network.svg",
                             "--pin", "cloud", "pack/spare.svg", alias, succeeds=False)
                self.assertFalse(self.lock.exists())

    def test_refuses_to_overwrite_lock_or_output(self):
        self.pin()
        self.assertIn("new lock", self.command("--catalog", self.catalog, "--pin", "cloud", MEMBER,
                                               "network.svg", succeeds=False))
        self.command("--dest", self.destination)
        self.assertIn("new destination", self.command("--dest", self.destination, succeeds=False))

    def test_offline_cache_miss_does_not_generate_output(self):
        self.pin()
        self.archive = self.work / "empty-cache"
        self.command("--dest", self.destination, succeeds=False)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
