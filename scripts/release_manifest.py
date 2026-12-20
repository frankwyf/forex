"""Write or verify the exact source release asset list."""

import argparse
import hashlib
import json
from pathlib import Path


def manifest(directory, version, commit):
    names = [f"forex-{version}.tar.gz", f"forex-{version}.zip", "SHA256SUMS.txt", "components.json"]
    assets = {}
    for name in names:
        data = (directory / name).read_bytes()
        assets[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return {"version": version, "commit": commit, "assets": assets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("dist"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = args.directory / "manifest.json"
    expected = manifest(args.directory, args.version, args.commit)
    if args.verify:
        if json.loads(path.read_text(encoding="utf-8")) != expected:
            raise SystemExit("Release manifest mismatch")
        if {p.name for p in args.directory.iterdir()} != set(expected["assets"]) | {"manifest.json"}:
            raise SystemExit("Unexpected release assets")
    else:
        path.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
