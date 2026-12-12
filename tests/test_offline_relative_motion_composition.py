"""Generated pixels through the exact candidate motion, segment and evaluation modules."""
import numpy as np

from sanvic.offline_action_time import ActionTimeSegmenter, ActionTimeSettings
from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trial,
)
from sanvic.temporal import Interval
from test_offline_relative_motion import PixelDetector, motion, ref


def test_composition_preserves_gap_and_missed_reference():
    step = 100_000_000
    # Scripted independent schedule, including one hidden, stationary interval.
    # Reference labels and exposure are not derived from detector output.
    references = tuple(ReferenceAction(label, Interval(a*step, b*step))
                       for label,a,b in ((0,1,4),(1,4,7),(2,7,10),(1,10,11),(0,12,15)))
    observed = (Interval(0,10*step), Interval(11*step,15*step))
    decoder = ActionTimeSegmenter(ActionTimeSettings(3,.5,.25,step,2,150_000_000))
    extractor, detector = motion(), PixelDetector()
    runs, confirmations = [], []
    for i,x in enumerate((70,60,50,40,40,40,40,50,60,70,None,60,50,40,30)):
        frame = np.zeros((100,100,3),np.uint8)
        frame[20:30,10:20,0] = 255
        if x is not None:
            frame[20:30,x:x+10,2] = 255
        evidence = extractor.observe_frame(ref(i),frame,detector,scene_valid=True,center_error_px=0)
        update = decoder.update(evidence.ref,evidence.scores)
        if update.confirmed is not None:
            confirmations.append(update.confirmed)
        if update.completed is not None:
            runs.append(update.completed)
    final = decoder.finish()
    if final is not None:
        runs.append(final)
    assert confirmations == [run.action for run in runs]
    assert [run.action.label for run in runs] == [0,1,2,0]
    predictions = tuple(PredictedAction(run.action.label,
                        Interval(run.action.first.timestamp_ns,run.last.timestamp_ns),
                        run.action.confirmation.timestamp_ns) for run in runs)
    report = evaluate_action_trial(ActionTrial('s','generated',15*step,
                                   (Interval(0,15*step),),observed,references,predictions),
                                   max_transition_gap_ns=step)
    assert (report.counts.tp,report.counts.fp,report.counts.fn,report.counts.duplicates) == (4,0,1,0)
    assert report.counts.recall == .8
    assert (report.transitions.tp,report.transitions.fp,report.transitions.fn) == (2,0,2)
    assert report.reviewed_observed_ns == 14*step
    assert report.counts.late_quantile_ns(95,include_missed=True) is None
