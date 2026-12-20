from copy import deepcopy
from dataclasses import replace

import pytest

from tools.c04_quality import (
    EMPTY,
    Image,
    compare,
    overlaps,
    read_sheets,
    support,
    verify_selection,
)

CLASSES = tuple(f"kind-{i}" for i in range(14))
X, Y = CLASSES[:2]


def image(n):
    split = "train15" if n < 34 else "validation15"
    return Image(f"task-{n:03}", f"{n:064x}", f"g{n}", split, 100, 50)


def session(*images):
    items = [
        {"id": f"Y16-{n:03}", "digest": i.digest, "w": i.width, "h": i.height}
        for n, i in enumerate(images, 1)
    ]
    config = dict(kind="Y16", version=1, role="B", classes=list(CLASSES), items=items)
    rows = [
        dict(
            task=item["id"],
            digest=item["digest"],
            reviewer="B",
            classes=list(CLASSES),
            decision="Exhaustiva",
            note="",
            boxes=[[X, 0, 0, 100, 50]],
        )
        for item in items
    ]
    return config, rows


def sheet(boxes, *, state="Exhaustiva", note="", source=None):
    source = source or image(0)
    config, rows = session(source)
    rows[0].update(boxes=boxes, decision=state, note=note)
    return read_sheets([source], CLASSES, config, rows)[source.digest]


def test_frozen_qa_order_and_coverage():
    images = [image(n) for n in range(38)]
    frozen = [images[n].digest for n in (34, 35, 36, 37, 21, 23, 1, 13, 14, 25, 9)]
    verify_selection(images[::-1], frozen)
    for changed in (
        frozen[:-1],
        frozen[:4] + frozen[4:][::-1],
        [i.digest for i in images[:11]],
        frozen[:-1] + [frozen[0]],
        frozen[:-1] + ["f" * 64],
    ):
        with pytest.raises(ValueError):
            verify_selection(images, changed)
    with pytest.raises(ValueError):
        verify_selection([*images[:-1], replace(images[-1], group="g0")], frozen)


def test_join_by_digest_with_session_specific_aliases_and_read_only_inputs():
    images = [image(1), image(2)]
    config, rows = session(*images)
    snapshot = deepcopy((config, rows))
    sheets = read_sheets(images[::-1], CLASSES, config, rows)
    assert sheets[images[0].digest].image == images[0]
    assert (config, rows) == snapshot
    for invalid in (rows[::-1], rows[:1], rows + rows, [rows[0], rows[0]]):
        with pytest.raises(ValueError):
            read_sheets(images, CLASSES, config, invalid)
    config["items"][1]["id"] = rows[1]["task"] = rows[0]["task"]
    with pytest.raises(ValueError):
        read_sheets(images, CLASSES, config, rows)


def test_sheet_requires_exact_version_shape_and_vocabulary():
    i = image(1)
    config, rows = session(i)
    for update in (
        {"version": True},
        {"version": 2},
        {"classes": list(reversed(CLASSES))},
    ):
        with pytest.raises(ValueError):
            read_sheets([i], CLASSES, {**config, **update}, rows)
    with pytest.raises(ValueError):
        read_sheets([replace(i, width=101)], CLASSES, config, rows)
    with pytest.raises(ValueError):
        read_sheets([i], CLASSES, config, [{**rows[0], "digest": "1" * 64}])
    del rows[0]["note"]
    with pytest.raises(ValueError):
        read_sheets([i], CLASSES, config, rows)


@pytest.mark.parametrize(
    "boxes",
    [
        [],
        [[]],
        [[X, 0, 0, 0, 1]],
        [[X, 0, 2, 1, 2]],
        [[X, -1, 1, 2, 3]],
        [[X, 0, 0, 100, 51]],
        [[X, False, 0, 1, 1]],
        [[X, 0, 0, float("nan"), 2]],
        [[X, 0, 0, 5, float("inf")]],
        [[X, 0, 0, 2, 2]] * 2,
        [["other", 0, 0, 2, 2]],
        [["Ignorar", 0, 0, 2, 2]],
    ],
)
def test_invalid_exhaustive_sheet(boxes):
    with pytest.raises(ValueError):
        sheet(boxes)


def test_partial_is_not_an_empty_review_or_a_negative():
    empty = sheet([], state=EMPTY)
    partial = sheet([["Ignorar", 0, 0, 1, 1]], state="Parcial", note="duda")
    report = compare(partial, empty, min_iou=0.5)
    assert (
        report["decision_changed"] and report["note_changed"] and report["unresolved"]
    )
    assert not report["primary_only"] and not empty.unresolved
    with pytest.raises(ValueError):
        sheet([[X, 0, 0, 2, 2]], state=EMPTY)


def test_competing_boxes_require_augmenting_path_and_preserve_geometry():
    left = sheet([[X, 2, 0, 12, 10], [X, 0, 0, 9, 10]])
    right = sheet([[X, 1, 0, 11, 10], [X, 5, 0, 15, 10]])
    report = compare(left, right, min_iou=0.5)
    pairs = {tuple(p["pair"]): p for p in report["pairs"]}
    assert set(pairs) == {(0, 1), (1, 0)}
    assert pairs[1, 0]["delta_xywh"] == (1, 0, 1, 0)
    assert pairs[0, 1]["competing"] and not report["same_multiset"]
    assert not report["primary_only"] and not report["review_only"]


def test_class_change_and_exact_order_are_distinct_from_matching():
    boxes = [[X, 0, 0, 10, 10], [X, 0, 0, 10, 9]]
    left = sheet(boxes)
    assert overlaps(left, min_iou=0.9) == [(0, 1, 0.9)]
    order = compare(left, sheet(boxes[::-1]), min_iou=1)
    assert order["literal_boxes_changed"] and order["same_multiset"]
    changed = compare(left, sheet([[Y, 0, 0, 10, 10]]), min_iou=1)
    assert changed["other_label_candidates"] == [(0, 0, 1)]
    assert changed["primary_only"] == [0, 1] and changed["review_only"] == [0]
    with pytest.raises(ValueError):
        compare(left, sheet(boxes, source=image(3)), min_iou=0.5)


def test_distinct_group_support_and_absent_classes():
    boxes = [[X, 0, 0, 10, 10], [X, 10, 10, 20, 20]]
    a = sheet(boxes)
    b = sheet(boxes, source=replace(image(1), group="g0"))
    assert support([a, b])[X] == {"instances": 4, "images": 2, "groups": 1}
    assert support([a, b])[Y]["instances"] == 0
    with pytest.raises(ValueError):
        support([a, a])
    with pytest.raises(ValueError):
        support([a, sheet(boxes, source=replace(image(34), group="g0"))])


def test_pairwise_limits_do_not_truncate_or_discard_inventory():
    many = sheet([[X, i % 100, i // 100, 100, 50] for i in range(501)])
    assert support([many])[X]["instances"] == 501
    with pytest.raises(ValueError):
        compare(many, many, min_iou=0.5)
    with pytest.raises(ValueError):
        overlaps(sheet([], state=EMPTY), min_iou=float("nan"))
