"""Select individual 256-pixel Amazon Berkeley Objects photographs by listing type."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import string
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, build_opener

import cv2

from tools.commons_recognition_corpus import _NoRedirect, _UA, _store_candidate
from tools.recognition_lab import _decode_image

_BASE = "https://amazon-berkeley-objects.s3.amazonaws.com/"
_MIB = 1024**2
_TYPES = {
    "botella": {"BOTTLE"},
    "taza": {"DRINKING_CUP"},
    "vaso": {"DRINKING_CUP"},
    "plato": {"DISHWARE_PLATE"},
    "cuenco": {"DISHWARE_BOWL"},
    "tenedor": {"FORK"},
    "cuchara": {"SPOON"},
    "teclado": {"KEYBOARDS"},
    "raton": {"INPUT_MOUSE"},
    "auriculares": {"HEADPHONES"},
    "reloj": {"CLOCK", "WATCH"},
    "mochila": {"BACKPACK"},
    "cartera": {"WALLET"},
    "paraguas": {"UMBRELLA"},
    "zapato": {"SHOES", "TECHNICAL_SPORT_SHOE"},
    "gafas": {"SUNGLASSES", "SAFETY_GLASSES"},
    "pelota": {"RECREATION_BALL"},
    "caja": {"SHIPPING_BOX"},
    "cable": {"ELECTRONIC_CABLE"},
    "portatil": {"NOTEBOOK_COMPUTER"},
    "cargador": {"CHARGING_ADAPTER", "BATTERY_CHARGER"},
    "tijeras": {"SCISSORS"},
}
_CUP = re.compile(r"\bmugs?\b|\b(?:coffee|tea|espresso) cups?\b", re.I)
_GLASS = re.compile(r"\b(?:tumbler|pint glass|drinking glass|old fashioned|highball|"
                    r"lowball|water glass|juice glass|rocks glass|drinkware set)s?\b", re.I)
_VARIANT_WORDS = {
    "black", "white", "grey", "gray", "pink", "purple", "brown", "green", "blue", "orange",
    "yellow", "red", "silver", "gold", "beige", "navy", "small", "medium", "large", "pack",
    "renewed", "piece", "pieces", "set", "size", "oz", "ml", "inch", "inches",
}


def _object(key: str, limit: int) -> tuple[bytes, str]:
    request = Request(_BASE + key, headers={"User-Agent": _UA})
    with build_opener(_NoRedirect()).open(request, timeout=20) as response:
        token = response.headers.get("ETag", "").strip('"')
        payload = response.read(limit + 1)
        length = response.headers.get("Content-Length")
    if (not 0 < len(payload) <= limit or length != str(len(payload))
            or hashlib.md5(payload, usedforsecurity=False).hexdigest() != token):
        raise ValueError(f"{key}: size or single-part S3 ETag mismatch")
    return payload, token


def _english(item: dict, key: str) -> str:
    return next((entry["value"] for entry in item.get(key, [])
                 if entry.get("language_tag", "").startswith("en")), "")


def _family(title: str) -> str:
    # Variant sizes/colours and renewed copies should never straddle a split.
    words = [word for word in re.findall(r"[a-z0-9]+", title.casefold())
             if word not in _VARIANT_WORDS and not word.isdecimal()]
    return hashlib.sha256(" ".join(words[:13]).encode()).hexdigest()[:20]


def _select(labels: list[str], shards: int, evidence: dict) -> dict[str, list[dict]]:
    selections = defaultdict(list)
    for symbol in string.hexdigits[:shards].lower():
        key = f"listings/metadata/listings_{symbol}.json.gz"
        data, etag = _object(key, 6 * _MIB)
        evidence[key] = {"etag": etag, "sha256": hashlib.sha256(data).hexdigest()}
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as records:
            for line in records:
                item = json.loads(line)
                types = {entry["value"] for entry in item.get("product_type", [])}
                if not any(types & _TYPES[label] for label in labels):
                    continue
                title = _english(item, "item_name")
                if not title or not item.get("item_id") or not item.get("main_image_id"):
                    continue
                for label in labels:
                    if not types & _TYPES[label]:
                        continue
                    if label == "taza" and not _CUP.search(title):
                        continue
                    if label == "vaso" and (_CUP.search(title) or not _GLASS.search(title)):
                        continue
                    selections[label].append({
                        "label": label, "title": title, "item_id": item["item_id"],
                        "market": item.get("domain_name"), "brand": _english(item, "brand"),
                        "product_types": sorted(types), "image_id": item["main_image_id"],
                        "listing": _BASE + key, "group_hint": f"abo-{_family(title)}",
                    })
    return selections


def _image_paths(image_ids: set[str], evidence: dict) -> dict[str, str]:
    key = "images/metadata/images.csv.gz"
    payload, etag = _object(key, 8 * _MIB)
    evidence[key] = {"etag": etag, "sha256": hashlib.sha256(payload).hexdigest()}
    with gzip.GzipFile(fileobj=io.BytesIO(payload)) as data, io.TextIOWrapper(data) as text:
        return {row["image_id"]: row["path"] for row in csv.DictReader(text)
                if row["image_id"] in image_ids
                and re.fullmatch(r"[a-f0-9]{2}/[a-f0-9]{8}\.jpg", row["path"])}


def _download(root: Path, row: dict, path: str) -> dict:
    key = "images/small/" + path
    data, etag = _object(key, 128 * 1024)
    if not data.startswith(b"\xff\xd8\xff"):
        raise ValueError(f"{key}: expected a JPEG")
    image = _decode_image(data)
    height, width = image.shape[:2]
    if min(height, width) < 70 or max(height, width) > 256:
        raise ValueError(f"{key}: outside the small-image dimensions")
    record = {
        **row, "id": "a" + Path(path).stem, "source": _BASE + "index.html", "url": _BASE + key,
        "license": "https://creativecommons.org/licenses/by/4.0/", "license_name": "CC BY 4.0",
        "artist": "Amazon.com", "credit": "Amazon Berkeley Objects (catalog photography)",
        "etag": etag, "sha1": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
        "bytes": len(data), "width": width, "height": height, "mime": "image/jpeg",
    }
    return _store_candidate(root, record, data, image)


def acquire(root: Path, labels: list[str], shards: int, per_label: int) -> int:
    """Fetch indexes once and retain only selected photographs and their provenance."""
    root.mkdir(mode=0o700)
    (root / "originals").mkdir()
    evidence: dict = {}
    for key in ("LICENSE-CC-BY-4.0.txt", "listings/README.md"):
        payload, etag = _object(key, 128 * 1024)
        (root / Path(key).name).write_bytes(payload)
        evidence[key] = {"etag": etag, "sha256": hashlib.sha256(payload).hexdigest()}
    readme = (root / "README.md").read_text(encoding="utf-8")
    if "CC-BY-4.0" not in readme or "Credit for the data, including all images" not in readme:
        raise ValueError("ABO dataset attribution or license text changed")
    candidates = _select(labels, shards, evidence)
    paths = _image_paths({row["image_id"] for rows in candidates.values() for row in rows}, evidence)
    (root / "indexes.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    seen_items: set[str] = set()
    seen_paths: set[str] = set()
    count: Counter[str] = Counter()
    failures: list[dict] = []
    with (root / "candidates.jsonl").open("x", encoding="utf-8") as manifest:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for label in labels:
                options = sorted(candidates[label], key=lambda row: hashlib.sha256(
                    row["item_id"].encode()).digest())
                jobs = []
                family: set[str] = set()
                for row in options:
                    path = paths.get(row["image_id"])
                    if (not path or path in seen_paths or row["item_id"] in seen_items
                            or row["group_hint"] in family):
                        continue
                    seen_items.add(row["item_id"])
                    seen_paths.add(path)
                    family.add(row["group_hint"])
                    jobs.append((row, pool.submit(_download, root, row, path)))
                    if len(jobs) >= per_label:
                        break
                for row, job in jobs:
                    try:
                        result = job.result()
                    except (OSError, ValueError, cv2.error) as error:
                        failures.append({"item_id": row["item_id"], "error": str(error)})
                    else:
                        manifest.write(json.dumps(result, ensure_ascii=False) + "\n")
                        manifest.flush()
                        count[label] += 1
                print(f"{label}: {count[label]}/{len(jobs)}", file=sys.stderr, flush=True)
    report = {"acquired": dict(count), "failures": failures}
    (root / "acquisition.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return sum(count.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--labels", nargs="+", choices=tuple(_TYPES), required=True)
    parser.add_argument("--shards", type=int, default=8, choices=range(1, 17), metavar="1–16")
    parser.add_argument("--per-label", type=int, default=30, choices=range(1, 37), metavar="1–36")
    args = parser.parse_args(argv)
    try:
        return 0 if acquire(args.root, list(dict.fromkeys(args.labels)), args.shards,
                            args.per_label) else 2
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
