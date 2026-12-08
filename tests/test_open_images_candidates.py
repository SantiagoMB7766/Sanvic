import io

import pytest

from sanvic.open_images_candidates import REQUIRED, select_candidates


def row(i, label="/m/test", flags="0,0,0,0,0", box="0.1,0.9,0.2,0.8"):
    return f"{i:016x},xclick,{label},1,{box},{flags}"


def source(*rows):
    return io.BytesIO((",".join(REQUIRED) + "\n" + "\n".join(rows) + "\n").encode())


def test_bounded_unique_and_order_independent():
    rows = [row(i) for i in [9, 3, 5, 3, 1, 8, 1, 2]]
    a = select_candidates(source(*rows), ["/m/test"], per_class=2)
    b = select_candidates(source(*reversed(rows)), ["/m/test"], per_class=2)
    assert a == b
    assert a["classes"][0]["image_ids"] == ["0000000000000001", "0000000000000002"]
    assert a["classes"][0]["eligible_box_rows"] == 8
    assert a["rights_verified"] is False
    assert a["references_complete"] is False


def test_filters_groups_depictions_inside_unknown_and_preserves_occlusion():
    data = source(
        row(1, flags="1,1,0,0,0"),
        row(2, flags="0,0,1,0,0"),
        row(3, flags="0,0,0,1,0"),
        row(4, flags="0,0,0,0,-1"),
        row(5, label="/m/other"),
    )
    result = select_candidates(data, ["/m/test", "/m/absent"])
    absent, target = result["classes"]
    assert absent["image_ids"] == []
    assert target["image_ids"] == ["0000000000000001"]
    assert target["excluded_box_rows"] == 3


@pytest.mark.parametrize("bad", [
    row(1, box="nan,0.9,0.2,0.8"),
    row(1, box="0.9,0.1,0.2,0.8"),
    row(1, flags="0,0,0,0,2"),
    row(1) + ",extra",
    "x" * 16385,
])
def test_bad_row_rejected(bad):
    with pytest.raises(ValueError):
        select_candidates(source(row(1), bad), ["/m/test"])


@pytest.mark.parametrize("kwargs", [
    {"per_class": 0}, {"per_class": 1001}, {"max_rows": True},
    {"max_rows": 1},
])
def test_limits(kwargs):
    with pytest.raises(ValueError):
        select_candidates(source(row(1), row(2)), ["/m/test"], **kwargs)


def test_duplicate_labels_rejected():
    with pytest.raises(ValueError):
        select_candidates(source(row(1)), ["/m/test", "/m/test"])


def test_bad_header_rejected():
    with pytest.raises(ValueError):
        select_candidates(io.BytesIO(b"ImageID,LabelName\n"), ["/m/test"])
