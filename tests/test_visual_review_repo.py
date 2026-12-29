"""Integration tests to run against the exact upstream checkout, not isolated."""

from contextlib import closing
from dataclasses import replace
import sqlite3
from tools.visual_review_screen import review_html
import pytest
from tools.visual_review import review_page
from tools.visual_delivery import deliver
from test_visual_delivery import recorded


@pytest.mark.parametrize("missing", [False, True])
def test_upstream_verified_delivery_pages(tmp_path, missing):
    payload, profile, witness, _ = recorded(tmp_path, missing=missing)
    with closing(sqlite3.connect(":memory:")) as db:
        assert deliver(db, payload, profile, witness, permitted=lambda: True)
        a = review_page(db, profile, witness, permitted=lambda: True, start=0, count=1)
        b = review_page(db, profile, witness, permitted=lambda: True, start=1, count=2)
        rows = a["frames"] + b["frames"]
        assert [x["index"] for x in rows] == [0, 1, 2]
        assert a["physical"] == b["physical"] == "abstain"
        assert b["next_start"] is None
        if missing:
            assert [x["detector_status"] for x in rows] == [
                "empty",
                "omitted",
                "omitted",
            ]
        else:
            assert all(x["detector_status"] == "bottle_proposed" for x in rows)


def test_screen_rechecks_the_whole_archive_on_every_page(tmp_path):
    payload, profile, witness, _ = recorded(tmp_path)
    with closing(sqlite3.connect(":memory:")) as db:
        assert deliver(db, payload, profile, witness, permitted=lambda: True)

        def render(pin):
            return review_html(
                db, profile, pin, start=2, count=1, permitted=lambda: True
            )

        html = render(witness)
        assert "unsafe-inline" not in html and witness.attempt not in html
        assert profile.sha256 not in html and '"pixels"' not in html
        assert '"start":2,"stop":3' in html
        with pytest.raises(ValueError):
            render(replace(witness, native="0" * 64))
        db.execute(
            "UPDATE visual_v1 SET payload=?",
            (payload.replace(b'"index":0', b'"index":1', 1),),
        )
        db.commit()
        with pytest.raises(ValueError):
            render(witness)
