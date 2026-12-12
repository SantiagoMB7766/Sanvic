import hashlib
import json
from dataclasses import replace

import numpy as np
import pytest

from tools.relative_motion_lab import read_plan, run_lab, verify_video, main
from test_offline_relative_motion import PixelDetector

STEP = 100_000_000


def payload():
    return dict(video_sha256='0'*64, timestamps_ns=[i*STEP for i in range(4)],
                frame_shape=[100,100,3], scene_valid=[True]*4, center_error_px=[0]*4,
                motion=dict(first_class=41,second_class=73,min_score=.5,
                            max_gap_ns=150_000_000,change_per_second=.1),
                temporal=dict(min_score=.5,min_margin=.25,min_span_ns=STEP,
                              min_observations=2,max_gap_ns=150_000_000),
                duration_ns=4*STEP, reviewed=[[0,4*STEP]], observed=[[0,4*STEP]],
                reference=[[0,STEP,3*STEP]],transition_gap_ns=STEP)


def write_plan(tmp_path, value):
    path = tmp_path/'manifest.json'
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


class Source:
    def __init__(self, *, short=False, complete=True, wrong_time=False):
        self.closed = False
        self.short = short
        self.complete = complete
        self.wrong_time = wrong_time

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True

    def __iter__(self):
        for i,x in enumerate((70,60,50,40)[:3 if self.short else 4]):
            frame = np.zeros((100,100,3), np.uint8)
            frame[20:30,10:20,0] = 255
            frame[20:30,x:x+10,2] = 255
            yield i*STEP + int(self.wrong_time), frame

    def report(self):
        return dict(schedule_complete=self.complete,source_closed=self.closed,
                    decoder_eof_certified=False)


def test_full_schedule_pixels_and_omission(tmp_path):
    plan = read_plan(write_plan(tmp_path,payload()))
    source,detector = Source(),PixelDetector()
    report = run_lab(plan,source,detector)
    assert source.closed and detector.calls == 4
    assert report['frames'] == 4 and report['confirmations'] == 1
    assert report['counts']['tp'] == 1 and report['counts']['fn'] == 0
    assert report['stages']['inference']['calls'] == 4
    assert report['reasons'] == {'initialization':1,'supported':3}
    # The reference remains frozen even when the camera observation is unusable.
    missed = run_lab(replace(plan,valid=(True,False,True,True)),Source(),PixelDetector())
    assert missed['confirmations'] == 0 and missed['counts']['fn'] == 1
    assert missed['reasons']['scene_invalid'] == 1
    assert missed['stages']['inference']['calls'] == 3


@pytest.mark.parametrize('kwargs', [{'short':True},{'complete':False},{'wrong_time':True}])
def test_incomplete_or_wrong_schedule_closes_and_never_scores(tmp_path,kwargs):
    plan = read_plan(write_plan(tmp_path,payload()))
    source = Source(**kwargs)
    with pytest.raises(ValueError):
        run_lab(plan,source,PixelDetector())
    assert source.closed


@pytest.mark.parametrize('field,value', [
    ('video_sha256','bad'),('timestamps_ns',[0,0,2*STEP,3*STEP]),
    ('timestamps_ns',[1,STEP,2*STEP,3*STEP]),('frame_shape',[4000,4000,3]),
    ('scene_valid',[True,1,True,True]),('center_error_px',[0,-1,0,0]),
    ('duration_ns',3*STEP),('reference',[[3,STEP,2*STEP]]),
    ('reviewed',[[0,STEP]]),('observed',[[0,3*STEP],[STEP,4*STEP]]),
    ('transition_gap_ns',True),('extra',None),
])
def test_invalid_plan_rejected_before_inference(tmp_path,field,value):
    data = payload()
    data[field] = value
    with pytest.raises(ValueError):
        read_plan(write_plan(tmp_path,data))


def test_duplicate_keys_and_large_manifest(tmp_path):
    path = tmp_path/'manifest.json'
    for content in ('{"a":1,"a":2}', ' '*65537):
        path.write_text(content, encoding='utf-8')
        with pytest.raises(ValueError):
            read_plan(path)


def test_local_video_digest(tmp_path):
    video = tmp_path/'video.bin'
    video.write_bytes(b'local-fixture')
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    verify_video(video,digest)
    video.write_bytes(b'changed')
    with pytest.raises(ValueError,match='video_digest'):
        verify_video(video,digest)


def test_cli_fails_without_exposing_private_path(tmp_path,capsys):
    path = tmp_path/'private-manifest.json'
    assert main(['--video',str(path),'--model',str(path),'--manifest',str(path),
                 '--authorized-nonpersonal']) == 1
    result = json.loads(capsys.readouterr().out)
    assert result == {'status':'failed','error_type':'FileNotFoundError'}
