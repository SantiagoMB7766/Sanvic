"""Compare explicitly empty common-review frames, excluding JSONL I/O."""
import json
import platform
import statistics
import time
import tracemalloc

from sanvic.object_evaluation import ObjectEvaluator


def neutral(counts):
    return {'matched_boxes':counts['true_positives'],'unmatched_a':counts['false_negatives'],'unmatched_b':counts['false_positives']}


def before(n):
    aggregate = ObjectEvaluator(min_iou=.5, score_threshold=1)
    totals = dict.fromkeys(('reviewed_both','both_empty','all_boxes_matched_frames','box_disagreement_frames'),0)
    for _ in range(n):
        totals['reviewed_both'] += 1
        totals['both_empty'] += 1
        current = ObjectEvaluator(min_iou=.5, score_threshold=1)
        current.update((), ())
        result = current.summary()
        counts = neutral(result['micro'])
        aggregate.merge(current)
        if counts['unmatched_a'] or counts['unmatched_b']:
            totals['box_disagreement_frames'] += 1
        else:
            totals['all_boxes_matched_frames'] += 1
    return totals, aggregate.summary()


def after(n):
    aggregate = ObjectEvaluator(min_iou=.5, score_threshold=1)
    totals = dict.fromkeys(('reviewed_both','both_empty','all_boxes_matched_frames','box_disagreement_frames'),0)
    for _ in range(n):
        totals['reviewed_both'] += 1
        totals['both_empty'] += 1
        aggregate.update((), ())
        totals['all_boxes_matched_frames'] += 1
    return totals, aggregate.summary()


def main():
    cases={}
    for n in (1,1000,10000):
        assert before(n)==after(n)
        calls=1000 if n==1 else 10 if n==1000 else 1
        data={k:{'cpu_ns_per_frame':[],'peak_python_bytes':[]} for k in ('before','after')}
        for i in range(7):
            variants=[('before',before),('after',after)]
            if i%2: variants.reverse()
            for k,fn in variants:
                fn(n)
                start=time.process_time_ns()
                for _ in range(calls): fn(n)
                data[k]['cpu_ns_per_frame'].append((time.process_time_ns()-start)/calls/n)
                tracemalloc.start()
                fn(n)
                data[k]['peak_python_bytes'].append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
        for d in data.values():
            d['median_cpu_ns_per_frame']=statistics.median(d['cpu_ns_per_frame'])
            d['median_peak_python_bytes']=statistics.median(d['peak_python_bytes'])
        cases[str(n)]={'calls_per_repetition':calls,'identical_totals_and_summary':True,**data}
    print(json.dumps({'python':platform.python_version(),'platform':platform.platform(),'repetitions':7,'cases':cases},indent=2))


if __name__=='__main__':
    main()
