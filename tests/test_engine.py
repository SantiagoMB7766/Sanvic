import pytest
from sanvic.buffer import RingBuffer
from sanvic.engine import Engine, Settings
from sanvic.synthetic import frames

def test_byte_limit_and_eviction():
    b=RingBuffer(10,6)
    b.append(0,b'abc'); b.append(1,b'def'); b.append(2,b'g')
    assert b.bytes_used==4 and len(b)==2
    assert not b.append(3,b'1234567')
    assert b.bytes_used==4

def test_time_expiry_without_new_frame():
    b=RingBuffer(2,100); b.append(0,b'abc'); b.expire(3)
    assert len(b)==0 and b.bytes_used==0

def test_item_limit():
    b=RingBuffer(10,100,max_items=2)
    for i in range(5): b.append(i,b'x')
    assert len(b)==2 and b.bytes_used==2

def test_invalid_time():
    b=RingBuffer(10,100); b.append(1,b'a')
    with pytest.raises(ValueError): b.append(0,b'b')
    with pytest.raises(ValueError): b.expire(float('nan'))

def test_invalid_settings():
    with pytest.raises(ValueError): Settings(idle_fps=20,active_fps=10)

def test_adaptive_sampling():
    e=Engine(Settings())
    for t,f in frames(24): e.process(f,t)
    s=e.stats()
    assert s['input_frames']==600
    assert 0 < s['active_frames'] < 600
    assert 0 < s['sampled_frames'] < 600
    assert s['peak_buffer_payload_bytes']<=e.cfg.buffer_bytes

def test_long_stream_bounded():
    e=Engine(Settings(buffer_bytes=20_000))
    for t,f in frames(60):
        e.process(f,t)
        assert e.buffer.bytes_used<=20_000
    assert e.stats()['peak_buffer_payload_bytes']<=20_000
