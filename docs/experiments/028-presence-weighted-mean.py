"""Isolated weighted-mean arithmetic from PresenceEvaluator.merge."""
from fractions import Fraction
import json
import math
import platform
import random
import statistics
import time


def before(a, n, b, m):
    hits = n + m
    if m:
        a += (b - a) * (m / hits)
    return a


def after(a, n, b, m):
    hits = n + m
    if m:
        if not n:
            a = b
        elif m > n:
            a = b + (a - b) * (n / hits)
        else:
            a += (b - a) * (m / hits)
    return a


def oracle(a, n, b, m):
    return float((Fraction(a)*n + Fraction(b)*m)/(n+m)) if n+m else 0.


def fixtures():
    rng = random.Random(28)
    ordinary = [(rng.random()*5, rng.randrange(1,1000), rng.random()*5, rng.randrange(1,1000)) for _ in range(1000)]
    extreme = [(1e308, 1, 0., 2**54), (0., 2**54, 1e308, 1)]*500
    return {'ordinary':ordinary, 'extreme_imbalance':extreme}


def main():
    cases = {}
    for key, items in fixtures().items():
        data = {k: [] for k in ('before','after')}
        err = {k: max(abs(fn(*x)-oracle(*x))/max(abs(oracle(*x)),1e-300) for x in items) for k,fn in [('before',before),('after',after)]}
        for i in range(7):
            variants = [('before',before),('after',after)]
            if i%2: variants.reverse()
            for k, fn in variants:
                for x in items: fn(*x)
                start=time.process_time_ns()
                for _ in range(100):
                    for x in items: fn(*x)
                data[k].append((time.process_time_ns()-start)/100/len(items))
        cases[key]={'calls_per_repetition':100*len(items),'cpu_ns_per_merge':data,'median_ns':{k:statistics.median(v) for k,v in data.items()},'max_relative_error':err}
    print(json.dumps({'python':platform.python_version(),'platform':platform.platform(),'repetitions':7,'cases':cases,'counterexample':{'a':1e308,'n':1,'b':0.,'m':2**54,'before':before(1e308,1,0.,2**54),'after':after(1e308,1,0.,2**54),'oracle':oracle(1e308,1,0.,2**54)}},indent=2))


if __name__=='__main__':
    main()
