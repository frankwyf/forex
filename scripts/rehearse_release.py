"""Rehearse a tagged source release in a disposable local Git repository."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parent.parent


def run(cwd, *args, env=None, check=True, stdout=subprocess.PIPE):
    return subprocess.run(args, cwd=cwd, env=env, check=check, stdout=stdout,
                          stderr=subprocess.PIPE, text=True)


def rehearse():
    # Archive only tracked source. No working-tree databases, credentials or caches enter the fixture.
    with TemporaryDirectory(prefix="forex-release-rehearsal-") as temp:
        base = Path(temp)
        fixture = base / "repo"
        fixture.mkdir()
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_AUTHOR_NAME": "Synthetic Release", "GIT_AUTHOR_EMAIL": "test@example.invalid",
               "GIT_COMMITTER_NAME": "Synthetic Release", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        archive = base / "source.tar"
        with archive.open("wb") as stream:
            subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, env=env, stdout=stream, check=True)
        with tarfile.open(archive) as source:
            source.extractall(fixture, filter="data")
        run(fixture, "git", "init", "-b", "main", env=env)
        run(fixture, "git", "add", ".", env=env)
        run(fixture, "git", "-c", "commit.gpgsign=false", "commit", "-m", "Synthetic release fixture", env=env)
        version = run(fixture, sys.executable, "-c",
                      "from forex import __version__; print(__version__)", env=env).stdout.strip()
        tag = f"v{version}"
        run(fixture, "git", "-c", "tag.gpgsign=false", "tag", tag, env=env)
        commit = run(fixture, "git", "rev-parse", "HEAD", env=env).stdout.strip()
        output = base / "dist"
        run(fixture, sys.executable, "scripts/build_release.py", "--tag", tag, "--output", str(output), env=env)
        run(fixture, sys.executable, "scripts/component_inventory.py", "--output", str(output / "components.json"), env=env)
        command = [sys.executable, "scripts/release_manifest.py", "--directory", str(output),
                   "--version", version, "--commit", commit]
        run(fixture, *command, env=env)
        run(fixture, *command, "--verify", env=env)
        sums = (output / "SHA256SUMS.txt").read_text(encoding="utf-8")
        for extension in ("tar.gz", "zip"):
            name = f"forex-{version}.{extension}"
            digest = hashlib.sha256((output / name).read_bytes()).hexdigest()
            if f"{digest}  {name}" not in sums:
                raise RuntimeError("Archive checksum mismatch")
        with zipfile.ZipFile(output / f"forex-{version}.zip") as archive_file:
            names = archive_file.namelist()
            if any(Path(name).name == ".env" or name.endswith((".sqlite3", ".log")) for name in names):
                raise RuntimeError("Runtime file included in release")
            extracted = base / "download"
            archive_file.extractall(extracted)
        source_root = extracted / f"forex-{version}"
        test_env = {key: value for key, value in env.items() if key != "PYTHONPATH"}
        verification = run(source_root, sys.executable, "scripts/verify.py", env=test_env, check=False)
        if verification.returncode:
            raise RuntimeError("Extracted source verification failed:\n" +
                               verification.stdout + verification.stderr)
        print("Extracted source passed isolated Django checks, migrations and tests")
        inventory = json.loads((output / "components.json").read_text(encoding="utf-8"))
        if inventory.get("bomFormat") != "CycloneDX" or not any(
            item["name"] == "echarts" for item in inventory["components"]
        ):
            raise RuntimeError("Component inventory missing ECharts")
        (output / f"forex-{version}.zip").write_bytes(b"synthetic tampering")
        if run(fixture, *command, "--verify", env=env, check=False).returncode == 0:
            raise RuntimeError("Tampered asset was accepted")
        print(f"{tag} local tag, archives, checksums, inventory and tamper rejection verified")
        print("GitHub attestation and publishing remain untested")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    rehearse()
