import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class ManifestTests(unittest.TestCase):
    def test_exact_assets_and_tampering(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            for name in ("forex-0.3.0.tar.gz", "forex-0.3.0.zip", "SHA256SUMS.txt", "components.json"):
                (directory / name).write_bytes(b"synthetic")
            command = [sys.executable, "scripts/release_manifest.py", "--directory", temp,
                       "--version", "0.3.0", "--commit", "a" * 40]
            subprocess.run(command, check=True, capture_output=True)
            manifest = json.loads((directory / "manifest.json").read_text())
            self.assertEqual(len(manifest["assets"]), 4)
            subprocess.run(command + ["--verify"], check=True, capture_output=True)
            (directory / "extra").write_text("unexpected")
            self.assertNotEqual(subprocess.run(command + ["--verify"], capture_output=True).returncode, 0)
            (directory / "extra").unlink()
            (directory / "forex-0.3.0.zip").write_bytes(b"changed")
            self.assertNotEqual(subprocess.run(command + ["--verify"], capture_output=True).returncode, 0)
