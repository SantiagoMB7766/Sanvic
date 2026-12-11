import csv
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pytest

from tools import abo_recognition_corpus as abo
from tools import commons_recognition_corpus as commons
from tools.recognition_lab import _read_batch


def _page() -> dict:
    return {
        "pageid": 13, "lastrevid": 14, "title": "File:Mug.jpg", "imagerepository": "local",
        "imageinfo": [{
            "url": "https://upload.wikimedia.org/wikipedia/commons/0/00/Mug.jpg?tracking=1",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Mug.jpg",
            "timestamp": "2026-01-01T00:00:00Z", "sha1": "a" * 40, "size": 1536,
            "width": 200, "height": 250, "mime": "image/jpeg", "user": "example",
            "extmetadata": {key: {"value": value} for key, value in {
                "LicenseShortName": "CC BY-SA 4.0", "Artist": "<b>Example</b>",
                "LicenseUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
                "Credit": '<span class="int-own-work">Own work</span>', "Restrictions": "",
            }.items()},
        }],
    }


def test_commons_accepts_revisioned_own_work_and_removes_tracking() -> None:
    row = commons._eligible(_page(), "taza", "Mugs")
    assert row is not None
    assert row["artist"] == "Example"
    assert row["revision"].endswith("oldid=14")
    assert row["url"].endswith("/Mug.jpg")


@pytest.mark.parametrize(("key", "value"), [
    ("LicenseShortName", "CC BY-NC 4.0"), ("LicenseUrl", ""),
    ("Credit", "Copied from unknown site"), ("Restrictions", "personality rights"),
    ("Artist", "<b></b>"),
])
def test_commons_fails_closed_on_uncertain_provenance(key: str, value: str) -> None:
    page = _page()
    page["imageinfo"][0]["extmetadata"][key]["value"] = value
    assert commons._eligible(page, "taza", "Mugs") is None


def test_commons_stops_on_throttle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    requests = []

    def discover(_root, _label, category, _pages):
        requests.append(category)
        raise HTTPError("https://commons.wikimedia.org", 429, "Too Many Requests",
                        {"Retry-After": "120"}, None)

    root = tmp_path / "new"
    monkeypatch.setattr(commons, "_discover", discover)
    assert commons.acquire(root, ["taza", "botella"], 5, []) == 0
    assert requests == ["Mugs"]
    report = json.loads((root / "acquisition.json").read_text())
    assert report["throttled"] == {"status": 429, "retry_after": "120"}


def test_commons_follows_only_requested_pages_and_keeps_raw_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "metadata").mkdir()
    tokens = []

    def fetch(url, byte_limit):
        assert byte_limit == 1024**2
        token = parse_qs(urlsplit(url).query).get("gcmcontinue")
        tokens.append(token)
        page = _page()
        page["pageid"] += len(tokens)
        return json.dumps({
            "continue": {"continue": "gcmcontinue||", "gcmcontinue": f"file|{len(tokens)}"},
            "query": {"pages": [page]},
        }).encode()

    monkeypatch.setattr(commons, "_fetch", fetch)
    rows = commons._discover(tmp_path, "taza", "Mugs", 2)
    assert tokens == [None, ["file|1"]]
    assert [row["id"] for row in rows] == ["c14", "c15"]
    assert sorted(p.name for p in (tmp_path / "metadata").iterdir()) == [
        "taza-0-2.json", "taza-0.json",
    ]


def test_commons_refuses_unbounded_paginated_discovery(tmp_path: Path) -> None:
    root = tmp_path / "new"
    with pytest.raises(ValueError, match="pages per category"):
        commons.acquire(root, ["taza"], 5, [], pages_per_category=4)
    assert not root.exists()


def _record(root: Path, ident: str, seed: int, owner: str) -> dict:
    image = np.random.default_rng(seed).integers(0, 256, (100, 120, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    data = encoded.tobytes()
    return commons._store_candidate(root, {
        "id": ident, "label": "taza", "artist": owner, "uploader": owner,
        "width": 120, "height": 100, "bytes": len(data), "mime": "image/jpeg",
        "sha1": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
    }, data, image)


def _make_review(root: Path, *, crossed: bool = False) -> Path:
    (root / "originals").mkdir()
    rows = [_record(root, "c1", 1, "Alice"), _record(root, "c2", 2, "Bob"),
            _record(root, "c3", 3, "ALICE" if crossed else "Carol")]
    (root / "candidates.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    path = root / "review.csv"
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows([
            commons._REVIEW_FIELDS, ("c1", "taza", "one", "learn", "full"),
            ("c2", "taza", "two", "learn", "1 5 110 86"),
            ("c3", "taza", "three", "development", "full"),
        ])
    return path


def test_prepare_uses_review_crops_and_existing_batch_reader(tmp_path: Path) -> None:
    review = _make_review(tmp_path)
    commons.prepare(tmp_path, review)
    path = commons.batch(tmp_path, ["taza"], [], 2, "diverse")
    examples, queries = _read_batch(path)
    assert [row.path.name for row in examples] == ["c1.jpg", "c2.jpg"]
    assert examples[1].path.parent.name == "prepared"
    assert [row.id for row in queries] == ["c3"]
    assert cv2.imread(str(examples[1].path)).shape[:2] == (81, 109)


def test_review_rejects_crossed_author_before_materializing(tmp_path: Path) -> None:
    review = _make_review(tmp_path, crossed=True)
    with pytest.raises(ValueError, match="crosses partitions"):
        commons.prepare(tmp_path, review)
    assert not (tmp_path / "prepared").exists()


def test_batch_rejects_changed_reviewed_crop(tmp_path: Path) -> None:
    commons.prepare(tmp_path, _make_review(tmp_path))
    (tmp_path / "prepared" / "c2.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256 differs"):
        commons.batch(tmp_path, ["taza"], [], 2, "changed")
    assert not (tmp_path / "changed.csv").exists()


def test_near_duplicate_connects_groups_transitively() -> None:
    root = {"partition": "learn", "dhash": "0000000000000000", "group_hint": "family"}
    rows = [dict(root, id="c1", instance="one", sha256="1"),
            dict(root, id="c2", instance="two", sha256="2", dhash="0000000000000007"),
            dict(root, id="c3", instance="three", sha256="3", dhash="000000000000000f",
                 group_hint="unrelated", partition="development")]
    with pytest.raises(ValueError, match="crosses partitions"):
        commons._group_rows(rows)


def test_abo_model_family_merges_named_size_and_colour_variants() -> None:
    assert abo._family("North Slim 10 black") == abo._family("North Slim 12 white")
    assert abo._family("North Slim 10 black") != abo._family("North Tall 10 black")
