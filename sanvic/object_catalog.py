"""Inspect the existing detector vocabulary without loading model weights."""

import argparse
import json

from .detection import COCO_LABELS


def catalog() -> list[dict[str, int | str]]:
    """Alphabetical display, preserving the model's original class IDs."""
    return [
        {"class_id": index, "label": label}
        for index, label in sorted(enumerate(COCO_LABELS), key=lambda pair: pair[1])
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(catalog(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
