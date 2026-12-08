from sanvic.detection import COCO_LABELS
from sanvic.object_catalog import catalog


def test_catalog_preserves_all_model_ids():
    rows = catalog()
    assert len(rows) == len(COCO_LABELS) == 80
    assert {row["class_id"]: row["label"] for row in rows} == dict(enumerate(COCO_LABELS))
    assert [row["label"] for row in rows] == sorted(COCO_LABELS)
    assert rows[0] == {"class_id": 4, "label": "airplane"}


def test_catalog_is_fresh():
    rows = catalog()
    rows[0]["label"] = "modified"
    assert catalog()[0]["label"] == "airplane"
