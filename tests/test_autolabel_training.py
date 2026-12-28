"""End to end: drawings → native Sanvic preparation → reviewed training plan."""
from hashlib import sha256
from io import BytesIO
import os

import pytest

from sanvic.prepare_image_corpus import prepare_images
from tools.autolabel.campaign import digest, encode, load_json
from tools.autolabel.conversion import ConversionScope, convert, export_reference, review_commitments
from tools.autolabel.review import ReviewBook
from tools.autolabel.training import proposal_plan
from tools.bottle_batch import prepare_batch
from tools.bottle_reference import BottleDecision, ReferenceScope
from tools.corpus_binding import CopyEvidence
from tools.corpus_lineage import Origin
from test_autolabel_review import FixtureDetector, finish, new_campaign

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX-only local editor")


def sha(b):
    return sha256(b).hexdigest()


def lines(rows):
    return b"".join(encode(r)+b"\n" for r in rows)


def inventories(tmp, campaign):
    source = tmp/"drawings"
    source.mkdir()
    manifest = [{"kind": "corpus_manifest", "schema_version": 1}]
    index = [{"kind": "media_index", "schema_version": 1}]
    agenda = []
    for i, image in enumerate(campaign.items):
        session = f"frame-{i:04d}"
        name = f"frame-{i:04d}.png"
        (source/name).write_bytes(campaign.photo(i))
        manifest.append(dict(kind="session", session_id=session, partition="train",
                             group_id=image["group"], video_sha256=image["copy"], frame_count=1))
        index.append(dict(kind="media", session_id=session, relative_path=name))
        agenda.append(dict(key=[session, 0], pixels=image["bgr"], width=image["w"], height=image["h"],
                           pts_ns=None, rejected=None, conditions=["generated"]))
    end = dict(kind="end", sessions=campaign.size)
    target = tmp/"prepared"
    output = prepare_images(BytesIO(lines([*manifest, end])), BytesIO(lines([*index, end])),
                            source, target, max_side=3840, native_png=True)
    assert output["native_bgr_verified"] is True
    return (*((target/name).read_bytes() for name in (
        "manifest.jsonl", "media-index.jsonl", "provenance.jsonl")), lines(agenda))


@pytest.mark.parametrize("gap", [True, False])
def test_from_sealed_editor_to_canonical_training_batch(tmp_path, gap):
    c = new_campaign(tmp_path)
    c.run(FixtureDetector, lambda *_: None)
    book = ReviewBook(c)
    for i in range(3):
        row = finish(book.load(i)["row"])
        if i == 1:  # correction must not replace the machine input to #529
            row["objects"][0].update(box=[4, 0, 20, 40], status="corrected")
        if i == 2 and gap:
            row.update(decision="Parcial", note="ambigua", swept=False)
            row["objects"][0].update(status="doubt", reason="reflejo")
        book.save(i, 0, row, "confirmar", 42)
    book.export()
    review = book.delivery.read_bytes()
    assert sha(review) == book.seal.read_text().strip()
    data = inventories(tmp_path, c)
    positions = review_commitments(review)
    decisions, origins = [], []
    # Independent fabricated adjudication. A real plan requires a custodian.
    rulings = [(), ((4, 0, 20, 40),), () if gap else ((5, 0, 20, 40), (25, 0, 40, 40))]
    for i, image in enumerate(c.items):
        source = load_json(data[2].splitlines()[i+1])
        key = source["session_id"]
        copy = CopyEvidence(key, "v2", image["copy"], image["w"], image["h"], image["bgr"],
                            digest(["grid", i]), digest(["authority", i]), digest(["procedure", i]),
                            digest(["exposure", i]))
        status = "gap" if gap and i == 2 else "positive" if i else "negative"
        decisions.append(BottleDecision(copy, positions[i], digest(["ruling", i]), status, rulings[i]))
        related = tuple(dict.fromkeys(x for x in (image["source"], image["raw"], image["copy"])
                                      if x != source["png_sha256"]))
        origins.append(Origin(key, image["group"], source["png_sha256"], True, True, related))
    scope = ReferenceScope("fixture", 10, 40, *map(sha, data), tuple(decisions), tuple(origins), frozenset())
    allowed = {scope.commitment()}
    kw = dict(recipient="fixture", resolve=lambda: scope, clock=lambda: 20,
              current=lambda key: key in allowed)
    export = export_reference(review, *data, **kw)
    grant = ConversionScope(scope.commitment(), sha(export.reference), sha(export.sidecar), 15, 25)
    allowed.add(grant.commitment())
    converted = convert(review, *data, export=export, resolve_conversion=lambda: grant, **kw)
    assert len(converted.yolo) == (2 if gap else 3)
    assert converted.yolo[0][1] == b""
    if gap:
        with pytest.raises(ValueError, match="complete"):
            proposal_plan(review, *data, export=export, **kw)
        return
    plan = proposal_plan(review, *data, export=export, **kw)
    assert plan.views[1].boxes == ((5, 0, 20, 40),)
    calls = []

    def clock():
        calls.append(True)
        return 20

    args = (review, *data)
    assert plan == proposal_plan(*args, export=export, **dict(kw, clock=clock))
    for last in (19, 40, True):
        samples = iter([20]*(len(calls)-1) + [last])
        with pytest.raises(PermissionError):
            proposal_plan(*args, export=export, **dict(kw, clock=lambda: next(samples)))
    with pytest.raises(PermissionError):
        prepare_batch(*data, plan=plan, **kw)
    allowed.add(plan.commitment())
    batch = prepare_batch(*data, plan=plan, **kw)
    assert [s.positives for s in batch.support] == [(), (1,), (1, 1)]
