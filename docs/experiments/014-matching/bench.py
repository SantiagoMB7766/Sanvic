import json
import platform
import random
import statistics
import time
import tracemalloc
from itertools import product
import baseline
from sanvic import evaluation as candidate


def cases():
    n = 500
    rng = random.Random(71)
    return {
        'empty': [[] for _ in range(n)],
        'unique': [[i] for i in range(n)],
        'mixed_sparse': [[] if i % 3 == 0 else [i, (i+1)%n] for i in range(n)],
        'dense_free': [list(range(150)) for _ in range(150)],
        'dense_saturated': [list(range(50)) for _ in range(100)],
        'long_augmenting': [[i,i+1] for i in range(n-1)]+[[0]],
        'random_sparse': [rng.sample(range(n), 3) for _ in range(n)],
        'contended_single': [[0] for _ in range(n)],
    }


def main():
    old, new = baseline._maximum_matching, candidate._maximum_matching
    rng = random.Random(73)
    for bits in product((False, True), repeat=9):
        graph = [[j for j in range(3) if bits[3*i+j]] for i in range(3)]
        assert list(old(graph).items()) == list(new(graph).items())
    for _ in range(2000):
        graph = [[rng.randrange(12) for _ in range(rng.randrange(12))] for _ in range(rng.randrange(20))]
        assert list(old(graph).items()) == list(new(graph).items())
    results = {}
    for name, graph in cases().items():
        expected = list(old(graph).items())
        assert expected == list(new(graph).items())
        times = [[], []]
        loops = 20 if name not in ('dense_saturated', 'dense_free') else 5
        for i in range(7):
            for k in (range(2) if i % 2 == 0 else (1, 0)):
                fn = (old, new)[k]
                start = time.process_time_ns()
                for _ in range(loops):
                    result = fn(graph)
                times[k].append((time.process_time_ns()-start)/loops/1e6)
                assert list(result.items()) == expected
        peaks=[]
        for fn in (old,new):
            tracemalloc.start()
            result=fn(graph)
            peaks.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
            assert list(result.items()) == expected
        medians=[statistics.median(t) for t in times]
        results[name]={'loops_per_trial':loops,'cpu_ms':times,'median_ms':medians,'change_percent':(medians[1]/medians[0]-1)*100,'python_peak_bytes':peaks}
    print(json.dumps({'python':platform.python_version(),'platform':platform.platform(),'results':results},indent=2))

if __name__ == '__main__':
    main()
