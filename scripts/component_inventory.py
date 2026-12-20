"""Create a scoped inventory of installed Python packages and bundled ECharts."""

import argparse
import hashlib
from importlib.metadata import distributions
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ECHARTS_SHA256 = "b66b25aeb4df84e33199dc21694014d336d222cbd9deb0e5a7c14bd6aa0d0fd0"


def inventory():
    bundle = ROOT / "static/js/echarts.min.js"
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    if digest != ECHARTS_SHA256:
        raise ValueError("ECharts bundle does not match its recorded upstream digest")
    packages = sorted(
        {(dist.metadata["Name"], dist.version) for dist in distributions() if dist.metadata["Name"]},
        key=lambda item: item[0].lower(),
    )
    components = [
        {"type": "library", "name": name, "version": version,
         "purl": f"pkg:pypi/{name.lower().replace('_', '-')}@{version}"}
        for name, version in packages
    ]
    components.append({
        "type": "library", "name": "echarts", "version": "6.1.0",
        "purl": "pkg:npm/echarts@6.1.0", "hashes": [{"alg": "SHA-256", "content": digest}],
    })
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "metadata": {"properties": [{"name": "forex:inventory:scope", "value":
            "Installed Python environment and bundled ECharts; platform-specific, includes installer packages"}]},
        "components": components,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(inventory(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
