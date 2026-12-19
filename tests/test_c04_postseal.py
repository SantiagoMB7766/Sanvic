"""Synthetic v1 editor records. The external resolver is a test double."""

from dataclasses import replace
from hashlib import sha256
import io
import json
import zipfile

import pytest

from tools.c04_postseal import Authority, Closure, Edition, compare_qa11, _intersection
from tools.c04_quality import Image


def digest(b):
    return sha256(b).hexdigest()


def enc(v):
    return json.dumps(
        v, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


CLASSES = ("ratón",) + tuple(f"test{i}" for i in range(13))
IMAGES = tuple(
    Image(
        f"task{i:02}",
        digest(bytes([i])),
        f"g{i}",
        "train15" if i < 34 else "validation15",
        48,
        36,
    )
    for i in range(38)
)
PLAN = IMAGES[34:] + tuple(
    sorted(IMAGES[:34], key=lambda i: digest(("Y16-QA-r1:" + i.digest).encode()))[:7]
)


def editor(role, images, *, changed_alias=False, closed=1700):
    person = "fixture-" + role.lower()
    items = [
        dict(
            id=f"Y16-{int(i.task[4:]) + (100 if changed_alias else 0):03}",
            digest=i.digest,
            w=48,
            h=36,
        )
        for i in images
    ]
    cfg = dict(
        version=1,
        role=role,
        kind="Y16",
        items=items,
        batch=role.lower() * 20,
        classes=CLASSES,
        expires=1900,
    )
    rows = {}
    summary = {}
    for j in items:
        key = j["id"]
        doubt = role == "A" and key == "Y16-035"
        shift = int(role == "A" and key == "Y16-034")
        rows[key] = dict(
            task=key,
            reviewer=role,
            classes=CLASSES,
            digest=j["digest"],
            boxes=[["ratón", shift, 1, 15, 11]],
            note="¿?" if doubt else "",
            decision="Parcial" if doubt else "Exhaustiva",
        )
        summary[key] = dict(closed=True, doubt=doubt)
    data = b"".join(enc(row) + b"\n" for row in rows.values())
    config = digest(enc(cfg))
    receipt = dict(
        schema="sanvic-ciego/1",
        role=role,
        batch=cfg["batch"],
        config=config,
        reviewer=person,
        human_declaration=True,
        independent=True,
        closed=closed,
        sha256=digest(data),
        summary=summary,
    )
    salt = digest(person.encode())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.comment = salt.encode()
        for name, value in [("revision.jsonl", data), ("recibo.json", enc(receipt))]:
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, value)
    material = ["Y16", CLASSES, sorted(items, key=lambda j: j["id"])]
    mine = dict(
        lote=cfg["batch"],
        rol=role,
        cerrado=closed,
        seleccion=digest(enc(material)),
        sha256_cierre=digest(buf.getvalue()),
    )
    progress = enc(
        dict(
            identity=digest(enc([role, *material])),
            config=config,
            revision=123,
            rows=rows,
            person=person,
        )
    )
    stamp = enc(dict(compromiso=mine, parcial=digest(progress), salt=salt))
    copies = tuple(i.digest for i in images)
    return (
        Closure(enc(cfg), enc(mine), stamp, progress),
        Edition(
            digest(role.encode()),
            person,
            1000,
            config,
            digest(enc(mine)),
            digest(stamp),
            copies,
            frozenset(copies),
        ),
    )


@pytest.fixture
def pair():
    b, left = editor("B", IMAGES[::-1])
    a, right = editor("A", PLAN)
    return (
        b,
        a,
        Authority(
            "1" * 64, 1800, 3000, left, right, IMAGES, CLASSES, right.copies, True, True
        ),
    )


def run(b, a, grant):
    return compare_qa11(b, a, resolve=lambda: grant, clock=lambda: 2000)


def test_different_sizes_and_orders_replay_only_frozen_scope(pair):
    result = run(*pair)
    assert len(result) == 11
    assert [i for i, d in enumerate(result) if d["literal_boxes_changed"]] == [0]
    assert result[0]["pairs"][0]["delta_xywh"] == (1, 0, -1, 0)
    assert [i for i, d in enumerate(result) if d["unresolved"]] == [1]
    assert result[1]["note_changed"] and result[1]["decision_changed"]
    assert run(*pair) == result


@pytest.mark.parametrize("overlap", [0, 3, 10])
def test_intersection_does_not_replace_plan(pair, overlap):
    b, _, grant = pair
    others = tuple(
        Image(f"task{i}", digest(bytes([i])), f"g{i}", "train15", 48, 36)
        for i in range(60, 71)
    )
    a, review = editor("A", PLAN[:overlap] + others[overlap:])
    common = _intersection(grant.primary.copies, review.copies)
    assert common == grant.intersection[:overlap]
    with pytest.raises(ValueError):
        run(b, a, replace(grant, review=review, intersection=common))


@pytest.mark.parametrize("side", ["primary", "review"])
def test_resealed_changes_on_either_side(pair, side):
    b, a, grant = pair
    raw = b if side == "primary" else a
    edition = getattr(grant, side)

    def reject(item, **changes):
        altered = replace(grant, **{side: replace(edition, **changes)})
        with pytest.raises((ValueError, PermissionError)):
            run(
                item if side == "primary" else b,
                item if side == "review" else a,
                altered,
            )

    for field in ("commitment", "config", "stamp", "progress"):
        reject(replace(raw, **{field: getattr(raw, field)[:-1]}))
    cfg = json.loads(raw.config)
    cfg["items"].reverse()  # sorted selection alone would not detect this
    reject(replace(raw, config=enc(cfg)), config_sha256=digest(enc(cfg)))
    stamp = json.loads(raw.stamp)
    fake = dict(stamp["compromiso"], sha256_cierre="0" * 64)
    forged = enc(dict(stamp, compromiso=fake))
    reject(
        replace(raw, stamp=forged, commitment=enc(fake)),
        stamp_sha256=digest(forged),
        commitment_sha256=digest(enc(fake)),
    )
    for field, value in (
        ("person", "intruder"),
        ("revision", True),
        ("rows", {}),
        ("identity", "0" * 64),
    ):
        saved = enc(dict(json.loads(raw.progress), **{field: value}))
        new = enc(dict(stamp, parcial=digest(saved)))
        reject(replace(raw, stamp=new, progress=saved), stamp_sha256=digest(new))
    duplicate = b'{"salt":"bad",' + raw.stamp[1:]
    reject(replace(raw, stamp=duplicate), stamp_sha256=digest(duplicate))
    reject(raw, permitted=frozenset(edition.copies[1:]))
    reject(raw, issued=1800)


def test_reordered_or_realiased_valid_package_is_not_the_control(pair):
    b, _, grant = pair
    for images, alias in ((PLAN[::-1], False), (PLAN, True)):
        a, right = editor("A", images, changed_alias=alias)
        with pytest.raises(ValueError):
            run(b, a, replace(grant, review=right, intersection=right.copies))


def test_unbound_second_seal_never_opens_first_answers(pair, monkeypatch):
    b, a, grant = pair

    def unexpected_read(*args, **kwargs):
        pytest.fail("A private sheet was read before both stamps were bound")

    monkeypatch.setattr("tools.c04_postseal.read_sheets", unexpected_read)
    with pytest.raises(ValueError):
        run(b, replace(a, progress=a.progress[:-1]), grant)
    for field, value in (("salt", ""), ("compromiso", json.loads(b.commitment))):
        stamp = enc({**json.loads(a.stamp), field: value})
        review = replace(grant.review, stamp_sha256=digest(stamp))
        with pytest.raises(ValueError):
            run(b, replace(a, stamp=stamp), replace(grant, review=review))


def test_authority_identity_and_deadlines(pair):
    b, a, g = pair
    for invalid in (
        replace(g, blind=False),
        replace(g, distinct_humans=False),
        replace(g, record_sha256=""),
        replace(g, valid_until=2000),
        replace(g, review=replace(g.review, subject=g.primary.subject)),
        replace(g, review=replace(g.review, person=g.primary.person)),
    ):
        with pytest.raises(PermissionError):
            run(b, a, invalid)
    expired, edition = editor("A", PLAN, closed=1900)
    with pytest.raises(PermissionError):
        run(b, expired, replace(g, review=edition))
    with pytest.raises(ValueError):
        run(b, a, replace(g, intersection=g.intersection[:-1]))


def test_revocation_expiration_or_interruption_never_return_partial_results(pair):
    b, a, g = pair
    for current, now in [
        (replace(g, blind=False), 2000),
        (replace(g, record_sha256="2" * 64), 2000),
        (g, 3000),
        (g, 1999),
    ]:
        with pytest.raises(PermissionError):
            compare_qa11(
                b,
                a,
                resolve=iter([g, current]).__next__,
                clock=iter([2000, now]).__next__,
            )

    def unavailable():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        compare_qa11(b, a, resolve=unavailable, clock=lambda: 2000)
    assert len(run(b, a, g)) == 11
