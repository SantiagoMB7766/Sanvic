"""Compare exact matching and reports; synthetic graphs/boxes only."""
from dataclasses import asdict
import hashlib
from itertools import permutations, product
import json
from pathlib import Path
import platform
import random
import statistics
import time
import tracemalloc
import types
import sys

import baseline
import previous_candidate
from bench import cases
from sanvic import evaluation as candidate

ROOT = Path(__file__).resolve().parent


def load_spatial(name):
    path = ROOT / 'compatibility' / f'object_evaluation_{name}.py'
    data = path.read_bytes()
    expected = {'main': 'b92b4f617a0717987b068f2bc8eb627e7386bf55',
                'pr67': 'bbdf68c3cd0f465fa31d4908c394d63e2417dac0'}[name]
    assert hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() == expected
    module = types.ModuleType(f'sanvic.object_evaluation_{name}')
    module.__package__ = 'sanvic'
    sys.modules[module.__name__] = module
    exec(compile(data, str(path), 'exec'), module.__dict__)
    return module


def compare_reports():
    rng = random.Random(711)
    for _ in range(1000):
        def intervals(mod, n):
            return [mod.Interval(a, a+b) for a,b in n]
        ref = [(rng.randrange(30), rng.randrange(1,10)) for _ in range(rng.randrange(24))]
        pred = [(rng.randrange(30), rng.randrange(1,10)) for _ in range(rng.randrange(24))]
        threshold = rng.choice([.1,.3,.5,1.])
        assert asdict(baseline.evaluate_events(intervals(baseline,ref), intervals(baseline,pred),40,threshold)) == asdict(candidate.evaluate_events(intervals(candidate,ref),intervals(candidate,pred),40,threshold))
    modules = [load_spatial(name) for name in ('main','pr67')]
    all_frames = []
    def box():
        x,y = rng.randrange(8)/10, rng.randrange(8)/10
        return (rng.randrange(3), (x,y,x+.2,y+.2))
    for i in range(1000):
        refs = [box() for _ in range(rng.randrange(31))]
        preds = [(box(), rng.choice([0,.4,.7,1])) for _ in range(rng.randrange(31))] if i % 5 else []
        all_frames.append((refs,preds))
    # Compare cumulative reports after every frame, on each exact spatial module.
    for module in modules:
        def obj(o):
            return module.ObjectBox(o[0],module.Box(*o[1]))
        old, new = module.ObjectEvaluator(), module.ObjectEvaluator()
        for refs,preds in all_frames:
            r = [obj(o) for o in refs]
            p = [module.ObjectPrediction(obj(o), score) for o,score in preds]
            module._maximum_matching = baseline._maximum_matching
            old.update(r,p)
            module._maximum_matching = candidate._maximum_matching
            new.update(r,p)
            assert old.summary() == new.summary()
    return {'temporal_reports':1000,'spatial_frames_each':1000,'spatial_modules':2,'skipped_frames_each':200}


def graph_oracle():
    old,new = baseline._maximum_matching,candidate._maximum_matching
    for bits in product((False,True),repeat=16):
        g=[[j for j in range(4) if bits[4*i+j]] for i in range(4)]
        assert list(old(g).items()) == list(new(g).items())
    rng=random.Random(713)
    for _ in range(10000):
        nr,nl=rng.randrange(1,51),rng.randrange(1,51)
        g=[[rng.randrange(nr) for _ in range(rng.randrange(16))] for _ in range(nl)]
        assert list(old(g).items()) == list(new(g).items())
    return {'exhaustive_4x4':65536,'random_with_duplicates':10000}


def main():
    oracle=graph_oracle()
    reports=compare_reports()
    fns=[baseline._maximum_matching,previous_candidate._maximum_matching,candidate._maximum_matching]
    inputs=cases()
    inputs['saturated_components']=[list(range(k,k+10)) for k in range(0,100,10) for _ in range(25)]
    inputs['closed_then_augment']=[[0,1],[1,0],[0]]+[[i,i+1] for i in range(2,499)]+[[2]]
    inputs['tiny']=[[0,1],[0],[2],[],[2]]
    results={}
    for name,g in inputs.items():
        expected=list(fns[0](g).items())
        for fn in fns:
            assert list(fn(g).items()) == expected
        timings=[[],[],[]]
        loops=1000 if name=='tiny' else 10 if name.startswith('dense') else 25
        for order in list(permutations(range(3)))*2:
            for k in order:
                start=time.process_time_ns()
                for _ in range(loops):
                    result=fns[k](g)
                timings[k].append((time.process_time_ns()-start)/loops/1e6)
                assert list(result.items())==expected
        peaks=[]
        for fn in fns:
            tracemalloc.start()
            result=fn(g)
            peaks.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
            assert list(result.items())==expected
        medians=[statistics.median(t) for t in timings]
        results[name]={'loops_per_trial':loops,'cpu_ms':timings,'median_ms':medians,'change_vs_main_pct':(medians[2]/medians[0]-1)*100,'change_vs_previous_pct':(medians[2]/medians[1]-1)*100,'python_peak_bytes':peaks}
    print(json.dumps({'python':platform.python_version(),'platform':platform.platform(),'variant_order':['main','previous_local','candidate'],'oracle':oracle,'reports':reports,'results':results},indent=2))

if __name__ == '__main__':
    main()
