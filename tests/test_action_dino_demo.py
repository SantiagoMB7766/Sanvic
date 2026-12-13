import pytest

from tools.action_dino_demo import generated


def test_no_arbitrary_blind_package(tmp_path):
    (tmp_path / "blind.json").write_bytes(b'{"model":"untrusted","predictions":{}}')
    with pytest.raises(ValueError, match="pinned generated"):
        generated(tmp_path)
