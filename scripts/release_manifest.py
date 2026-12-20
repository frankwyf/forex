"""Write or verify the exact source release asset list."""

import argparse
import hashlib
import json
from pathlib import Path
import re


def manifest(directory, version, commit):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a semantic release version")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full Git commit SHA")
    names = [f"forex-{version}.tar.gz", f"forex-{version}.zip", "SHA256SUMS.txt", "components.json"]
    assets = {}
    for name in names:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsafe release asset: {name}")
        data = path.read_bytes()
        assets[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    expected_sums = "".join(f"{assets[name]['sha256']}  {name}\n" for name in names[:2])
    if (directory / "SHA256SUMS.txt").read_text(encoding="utf-8") != expected_sums:
        raise ValueError("Archive checksums do not match")
    return {"version": version, "commit": commit, "assets": assets}


def verify(directory, version, commit):
    expected = manifest(directory, version, commit)
    path = directory / "manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe release manifest")
    if json.loads(path.read_text(encoding="utf-8")) != expected:
        raise ValueError("Release manifest mismatch")
    if {p.name for p in directory.iterdir()} != set(expected["assets"]) | {"manifest.json"}:
        raise ValueError("Unexpected release assets")
    return [directory / name for name in (*expected["assets"], "manifest.json")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("dist"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = args.directory / "manifest.json"
    if path.is_symlink():
        raise SystemExit("Unsafe manifest path")
    if args.verify:
        verify(args.directory, args.version, args.commit)
    else:
        expected = manifest(args.directory, args.version, args.commit)
        path.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
