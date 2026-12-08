"""Capacity contracts must reject values that bypass comparisons."""

import pytest

from sanvic.buffer import RingBuffer


@pytest.mark.parametrize('name', ['max_bytes', 'max_items'])
@pytest.mark.parametrize('value', [0, -1, 1.5, float('nan'), float('inf'), True])
def test_invalid_capacities(name, value):
    kwargs = {'max_bytes': 100, 'max_items': 10, name: value}
    with pytest.raises(ValueError):
        RingBuffer(10, **kwargs)


def test_bad_payload_does_not_expire_or_advance_buffer():
    buffer = RingBuffer(1, 100)
    buffer.append(0, b'evidence')
    with pytest.raises(TypeError):
        buffer.append(5, bytearray(b'mutable'))
    assert buffer.bytes_used == len(b'evidence')
    assert buffer.append(0.5, b'next')


def test_negative_time_does_not_advance_buffer():
    buffer = RingBuffer(1, 100)
    with pytest.raises(ValueError):
        buffer.append(-1, b'bad')
    assert buffer.append(0, b'valid')


def test_expiry_boundary_and_oversized_sample():
    buffer = RingBuffer(1, 3)
    buffer.append(0, b'abc')
    buffer.expire(1)
    assert buffer.bytes_used == 3
    # Oversized samples are not stored, but time still advances and expires data.
    assert not buffer.append(1.1, b'1234')
    assert len(buffer) == buffer.bytes_used == 0


@pytest.mark.parametrize("value", [True, "1", None, float("inf"), 10**400])
def test_invalid_numeric_capacity_or_time(value):
    with pytest.raises(ValueError):
        RingBuffer(value, 100)
    buffer = RingBuffer(1, 100)
    buffer.append(0, b"valid")
    with pytest.raises(ValueError):
        buffer.expire(value)
    assert buffer.bytes_used == 5 and len(buffer) == 1
    assert buffer.append(.1, b"next")
