"""Verify the exact release assets against the expected GitHub workflow identity."""

import argparse
from pathlib import Path
import re
import subprocess

if __package__:
    from .release_manifest import verify
else:
    from release_manifest import verify


def verify_provenance(directory, version, commit, repository, ref, run=subprocess.run):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected an owner/repository name")
    if ref != f"refs/tags/v{version}":
        raise ValueError("Expected the matching release tag")
    assets = verify(directory, version, commit)
    for asset in assets:
        run(["gh", "attestation", "verify", str(asset), "--repo", repository,
             "--signer-workflow", f"{repository}/.github/workflows/release.yml",
             "--source-digest", commit, "--source-ref", ref], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("dist"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--ref", required=True)
    args = parser.parse_args()
    verify_provenance(args.directory, args.version, args.commit, args.repository, args.ref)


if __name__ == "__main__":
    main()
