"""Export an internal CycloneDX inventory of declared and observed dependencies."""

import argparse
from importlib.metadata import distributions
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import quote

from tools.local_artifact import _sbom


_PROJECT = Path(__file__).resolve().parents[1]
_LICENSE = re.compile(r"[A-Za-z0-9.()+ -]{1,120}")
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_VERSION = re.compile(r"[A-Za-z0-9.!+_-]{1,96}")


def _property(name: str, value: str) -> dict[str, str]:
    return {"name": f"sanvic:{name}", "value": value}


def inventory(root: Path) -> dict:
    files = {path: (root / path).read_bytes() for path in ("requirements-dev.lock", "frontend/package-lock.json")}
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    report = json.loads(_sbom(files, version))
    components = report["components"]
    reviewed = {}
    for row in (root / "docs/licenses/python-wheel-review.tsv").read_text().splitlines():
        if not row.startswith("#"):
            name, pinned, digest, evidence = row.split("\t")
            reviewed[name, pinned, digest] = evidence
    for component in components:
        for integrity in component.get("hashes", []):
            normalized = re.sub(r"[-_.]+", "-", component["name"]).lower()
            key = (normalized, component["version"], integrity["content"])
            if component["purl"].startswith("pkg:pypi/") and key in reviewed:
                component["properties"].extend([
                    _property("reviewed-wheel-sha256", key[2]),
                    _property("reviewed-wheel-license-evidence", reviewed.pop(key)),
                ])
    if reviewed:
        raise ValueError("Hay evidencia de ruedas que ya no coincide con los locks.")
    observed = {}
    for package in distributions():
        name, installed = package.metadata.get("Name", ""), package.version or ""
        if not _NAME.fullmatch(name) or not _VERSION.fullmatch(installed) or name == "sanvic-edge":
            continue
        canonical = re.sub(r"[-_.]+", "-", name).lower()
        expression = package.metadata.get("License-Expression") or ""
        value = expression if expression and _LICENSE.fullmatch(expression) else "review_required"
        observed[canonical, installed] = {
            "type": "library", "name": canonical, "version": installed,
            "purl": f"pkg:pypi/{canonical}@{quote(installed, safe='')}",
            "properties": [_property("scope", "installed-python"), _property("declared-license-expression", value)],
        }
    components.extend(observed[key] for key in sorted(observed))
    for name, kind, review in (
        ("OpenCV/FFmpeg native libraries", "library", "inspect each platform wheel and bundled notices"),
        ("NumPy native libraries", "library", "inspect platform wheel and bundled BLAS notices"),
        ("Node.js runtime", "application", "inspect runtime bundle, notices and target platform"),
        ("age CLI", "application", "external BSD-3-Clause tool; authenticate each platform build"),
        ("YOLOX-S ONNX", "file", "Apache-2.0 declaration at pinned OpenCV Zoo source; excluded"),
        ("NanoDet-m ONNX", "file", "Apache-2.0 declaration at pinned OpenCV Zoo source; excluded"),
        ("external corpus and prospective weights", "data", "permissions vary per asset; excluded"),
    ):
        components.append({
            "name": name, "type": kind, "properties": [
                _property("scope", "external-review"), _property("distribution-review", review),
            ],
        })
    report["metadata"]["component"]["properties"] = [
        _property("source-license", "ownership-and-distribution-pending"),
        _property("report-scope", "lock-candidates-and-observed-python; not a redistribution approval"),
    ]
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(inventory(_PROJECT), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
