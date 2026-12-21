from dataclasses import replace
from hashlib import sha256
import json

import pytest

from sanvic import coreml_detector, detection
from test_visual_delivery import recorded
from tools.mvp16 import canonical, fingerprint
from tools.release_trace import DevLink, archive_trace


def example(tmp_path, *, missing=False, converted=None):
    raw, profile, witness, _ = recorded(tmp_path, missing=missing)
    doc = json.loads(raw)
    doc["header"]["model"].update(model_sha256=detection.MODEL_SHA256, model_id=detection.MODEL_ID,
                                  recipe="c"*64, domain="d"*32, generation=3)
    if converted is not None:
        doc["header"]["model"].update(backend=coreml_detector.BACKEND, converted_sha256=converted)
    witness = replace(witness, header=fingerprint(doc["header"]))
    payload = canonical(doc).encode()
    link = DevLink("1"*40, "2"*64, detection.MODEL_SHA256, "3"*64,
                   "a"*40, "c"*64, sha256(payload).hexdigest(), "d"*32, converted)
    return link, dict(payload=payload, profile=profile, witness=witness, permitted=lambda _: True,
                      receipt=("delivery:" + witness.attempt, 3, link.payload_sha256))


def test_omissions_are_not_negative_observations(tmp_path):
    link, args = example(tmp_path, missing=True)
    result = archive_trace(link, approved_seal=link.seal, **args)
    assert (result["frames"], result["calls"], result["omitted"], result["empty"]) == (3, 1, 2, 1)
    assert result["final_evaluation"] is None


def test_converted_archive_needs_matching_conversion_and_all_calls(tmp_path):
    link, args = example(tmp_path, converted="e"*64)
    assert archive_trace(link, approved_seal=link.seal, **args)["calls"] == 3
    other = replace(link, converted_sha256="f"*64)
    with pytest.raises(ValueError, match="model"):
        archive_trace(other, approved_seal=other.seal, **args)
    incomplete = tmp_path / "incomplete"
    incomplete.mkdir()
    link, args = example(incomplete, converted="e"*64, missing=True)
    with pytest.raises(ValueError, match="Incomplete Core ML"):
        archive_trace(link, approved_seal=link.seal, **args)


def test_separate_inventory_and_delivery_authority(tmp_path):
    link, args = example(tmp_path)
    for field in ("upstream", "adapter_sha256", "license_sha256"):
        changed = replace(link, **{field: "f"*len(getattr(link, field))})
        with pytest.raises(ValueError, match="inventory"):
            archive_trace(changed, approved_seal=link.seal, **args)
    for change in (dict(revision="1"*40), dict(recipe="2"*64), dict(converted_sha256="b"*64),
                   dict(domain="1"*32)):
        other = replace(link, **change)
        with pytest.raises(ValueError, match="model"):
            archive_trace(other, approved_seal=other.seal, **args)
    key, generation, result = args["receipt"]
    for row in ((key, True, result), (key, generation+1, result), (key[9:], generation, result)):
        with pytest.raises(ValueError):
            archive_trace(link, approved_seal=link.seal, **dict(args, receipt=row))
    for checks in ([1], [True, False]):
        with pytest.raises(PermissionError):
            archive_trace(link, approved_seal=link.seal, **dict(args, permitted=lambda _: checks.pop(0)))
