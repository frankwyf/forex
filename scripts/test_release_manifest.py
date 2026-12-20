import json
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from scripts.verify_provenance import verify_provenance


class ManifestTests(unittest.TestCase):
    def test_exact_assets_and_tampering(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            archives = ("forex-0.3.0.tar.gz", "forex-0.3.0.zip")
            for name in (*archives, "components.json"):
                (directory / name).write_bytes(b"synthetic")
            digest = hashlib.sha256(b"synthetic").hexdigest()
            (directory / "SHA256SUMS.txt").write_text(
                "".join(f"{digest}  {name}\n" for name in archives), encoding="utf-8"
            )
            command = [sys.executable, "scripts/release_manifest.py", "--directory", temp,
                       "--version", "0.3.0", "--commit", "a" * 40]
            subprocess.run(command, check=True, capture_output=True)
            manifest = json.loads((directory / "manifest.json").read_text())
            self.assertEqual(len(manifest["assets"]), 4)
            subprocess.run(command + ["--verify"], check=True, capture_output=True)
            gh = Mock()
            verify_provenance(directory, "0.3.0", "a" * 40, "owner/repo", "refs/tags/v0.3.0", run=gh)
            self.assertEqual(gh.call_count, 5)
            for call in gh.call_args_list:
                args = call.args[0]
                self.assertEqual(args[:3], ["gh", "attestation", "verify"])
                self.assertIn("--source-digest", args)
                self.assertIn("--signer-workflow", args)
                self.assertTrue(call.kwargs["check"])
            with self.assertRaises(ValueError):
                verify_provenance(directory, "0.3.0", "a" * 40, "owner/repo", "refs/heads/main", run=gh)
            failing = Mock(side_effect=subprocess.CalledProcessError(1, "gh"))
            with self.assertRaises(subprocess.CalledProcessError):
                verify_provenance(directory, "0.3.0", "a" * 40, "owner/repo", "refs/tags/v0.3.0", run=failing)
            (directory / "extra").write_text("unexpected")
            self.assertNotEqual(subprocess.run(command + ["--verify"], capture_output=True).returncode, 0)
            (directory / "extra").unlink()
            (directory / "forex-0.3.0.zip").write_bytes(b"changed")
            self.assertNotEqual(subprocess.run(command + ["--verify"], capture_output=True).returncode, 0)

    def test_invalid_version_and_commit_are_rejected(self):
        with TemporaryDirectory() as temp:
            for version, commit in (("../outside", "a" * 40), ("0.3.0", "short")):
                result = subprocess.run([
                    sys.executable, "scripts/release_manifest.py", "--directory", temp,
                    "--version", version, "--commit", commit,
                ], capture_output=True)
                self.assertNotEqual(result.returncode, 0)
