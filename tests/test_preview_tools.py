"""Exercise the offline preview using a temporary pack and the public commands."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class PreviewTests(unittest.TestCase):
    def test_preview_binds_original_bytes_and_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pack = root / "source.zip"
            svg = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>'
            with zipfile.ZipFile(pack, "w") as z:
                z.writestr("pack/icons/example.svg", svg)
            source = {
                "name": "Example pack", "page": "https://example.org/icons",
                "terms": "https://example.org/terms", "licenseNote": "Test pack.",
                "release": "one", "url": None, "sha256": hashlib.sha256(pack.read_bytes()).hexdigest(),
            }
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({"version": 1, "sources": {"devicon": source}}))
            selection = {"name": "Test tool", "source": "devicon", "member": "icons/example.svg"}
            examples = root / "examples.json"
            examples.write_text(json.dumps({"sections": [{"name": "Tools", "tools": [selection]}]}))
            args = ["--catalog", str(catalog), "--archive", str(root / "archive")]
            python = [sys.executable, "-B"]
            subprocess.run(python + [str(ROOT / "scripts/icons.py"), *args, "fetch", "devicon", "--file", str(pack)],
                           capture_output=True, check=True)
            dest = root / "preview"
            preview = python + [str(ROOT / "scripts/preview_tools.py"), *args, "--examples", str(examples),
                                "--dest", str(dest)]
            subprocess.run(preview, capture_output=True, check=True)
            copied = dest / "icons/example.svg"
            self.assertEqual(copied.read_bytes(), svg)
            self.assertIn('href="icons/example.svg"', (dest / "index.html").read_text())
            manifest = json.loads((dest / "manifest.json").read_bytes())
            record = manifest["sections"][0]["tools"][0]
            self.assertEqual(record["member"], "pack/icons/example.svg")
            self.assertEqual(record["sha256"], hashlib.sha256(svg).hexdigest())
            self.assertEqual((dest / "notices/devicon-LICENSE.txt").read_bytes(),
                             (ROOT / "notices/devicon-LICENSE.txt").read_bytes())
            subprocess.run(preview, capture_output=True, check=True)
            copied.write_bytes(b"edited by user")
            self.assertNotEqual(subprocess.run(preview, capture_output=True).returncode, 0)
            self.assertEqual(copied.read_bytes(), b"edited by user")


if __name__ == "__main__":
    unittest.main()
