import cv2
import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.offline_relative_motion import MotionSettings, RelativeMotion
from sanvic.temporal import ObservationRef


def ref(i, t=None, session='s'):
    return ObservationRef(session, i*100_000_000 if t is None else t, i)


def box(c, x, y=20, score=.9, scale=1):
    return Detection(c, 'object', score, tuple(v*scale for v in (x,y,x+10,y+10)))


def pair(x, shift=0, scale=1):
    return box(41, 10+shift, scale=scale), box(73, x+shift, scale=scale)


def motion(**kwargs):
    return RelativeMotion(MotionSettings(**(dict(first_class=41, second_class=73,
                          min_score=.5, max_gap_ns=150_000_000, change_per_second=.1) | kwargs)))


def update(m, i, data, **kwargs):
    return m.update(ref(i), data, **(dict(width=100,height=100,scene_valid=True,center_error_px=0) | kwargs))


def test_approaching_stable_separating_and_displacements():
    m = motion()
    assert update(m,0,pair(70)).scores is None
    a = update(m,1,pair(60))
    assert a.scores == (1.,0.,0.) and a.delta[1] < 0
    assert a.displacement[0] == (0.,0.)
    assert update(m,2,pair(60,shift=5)).scores == (0.,1.,0.)
    assert update(m,3,pair(70,shift=5)).scores == (0.,0.,1.)


@pytest.mark.parametrize('bad,reason', [(None,'unobserved'), ((),'missing_or_low_score'),
    (pair(60)+(box(73,30,score=.1),),'ambiguous_category'),
    ((box(41,10,score=.1),box(73,60)),'missing_or_low_score'),
    ((box(41,10),box(73,98)),'invalid_box')])
def test_breaks_support(bad, reason):
    m = motion()
    update(m,0,pair(70))
    assert update(m,1,bad).reason == reason
    assert update(m,2,pair(50)).reason == 'initialization'
    assert update(m,3,pair(40)).label == 0


@pytest.mark.parametrize('flags,reason', [({'scene_valid':False},'scene_invalid'),
                                          ({'center_error_px':None},'no_error_tolerance')])
def test_explicit_abstention(flags, reason):
    m = motion()
    update(m,0,pair(70))
    assert update(m,1,pair(60),**flags).reason == reason
    assert update(m,2,pair(50)).scores is None


def test_uncertain_delta_and_scale_equivalence():
    a,b = motion(),motion()
    for i,x in enumerate((70,68,48)):
        v = update(a,i,pair(x),center_error_px=2)
        w = update(b,i,pair(x,scale=2),width=200,height=200,center_error_px=4)
        assert v.label == w.label and v.distance == w.distance and v.delta == w.delta
        if i == 1:
            assert v.reason == 'uncertain_change'
        if i == 2:
            assert v.label == 0


def test_index_gap_shape_and_timestamp_tie():
    m = motion()
    update(m,0,pair(70))
    assert update(m,2,pair(60)).reason == 'observation_gap'
    assert update(m,3,pair(50,scale=2),width=200,height=200).reason == 'shape_change'
    assert m.update(ref(4,300_000_000),pair(50,scale=2),width=200,height=200,
                    scene_valid=True,center_error_px=0).reason == 'timestamp_tie'
    assert update(m,5,pair(40)).reason == 'initialization'


def test_bad_order_does_not_mutate():
    m = motion()
    update(m,0,pair(70))
    with pytest.raises(ValueError):
        m.update(ref(1,session='other'),pair(60),width=100,height=100,scene_valid=True,center_error_px=0)
    assert update(m,1,pair(60)).label == 0


@pytest.mark.parametrize('kwargs', [{'first_class':0},{'first_class':73},{'first_class':14},
    {'min_score':float('nan')},{'change_per_second':0},{'max_gap_ns':True}])
def test_settings(kwargs):
    with pytest.raises(ValueError):
        motion(**kwargs)


class PixelDetector:
    """Generated-pixel test double, not YOLOX or a learned classifier."""
    def __init__(self):
        self.calls = 0
    def detect(self, frame):
        self.calls += 1
        result = []
        for channel,c in ((0,41),(2,73)):
            n,_,stats,_ = cv2.connectedComponentsWithStats((frame[:,:,channel]>0).astype(np.uint8))
            for x,y,w,h,_ in stats[1:n]:
                result.append(Detection(c,'object',1.,(int(x),int(y),int(x+w),int(y+h))))
        return tuple(result)


def test_pixels_through_detector_protocol():
    m,d = motion(),PixelDetector()
    labels = []
    for i,x in enumerate((70,60,50,50,60,None,40,30)):
        frame = np.zeros((100,100,3),np.uint8)
        frame[20:30,10:20,0] = 255
        if x is not None:
            frame[20:30,x:x+10,2] = 255
        labels.append(m.observe_frame(ref(i),frame,d,scene_valid=True,center_error_px=0).label)
    assert labels == [None,0,0,1,2,None,None,0]
    assert d.calls == 8
    assert m.observe_frame(ref(8),frame,d,scene_valid=False,center_error_px=0).scores is None
    assert d.calls == 8


@pytest.mark.parametrize('bad_ref,shape,error', [
    (None, (100, 100, 3), 0),
    (ref(1, session='other'), (100, 100, 3), 0),
    (ref(0), (100, 100, 3), 0),
    (ref(2, 0), (100, 100, 3), 0),
    (ref(2), (100, 100, 3), -1),
    (ref(2), (100, 100, 3), float('nan')),
    (ref(2), (100, 100, 3), 200),
    (ref(2), (1, 16385, 3), 0),
])
def test_invalid_frame_observation_rejected_before_detector(bad_ref, shape, error):
    m, d = motion(), PixelDetector()
    update(m, 1, pair(70))
    with pytest.raises(ValueError):
        m.observe_frame(bad_ref, np.zeros(shape, np.uint8), d,
                        scene_valid=True, center_error_px=error)
    assert d.calls == 0
    assert update(m, 2, pair(60)).label == 0


def test_detector_failure_does_not_consume_valid_observation():
    m = motion()
    update(m, 1, pair(70))

    class FailingDetector:
        def detect(self, frame):
            raise RuntimeError('detector failure')

    with pytest.raises(RuntimeError, match='detector failure'):
        m.observe_frame(ref(2), np.zeros((100, 100, 3), np.uint8), FailingDetector(),
                        scene_valid=True, center_error_px=0)
    assert update(m, 2, pair(60)).label == 0
