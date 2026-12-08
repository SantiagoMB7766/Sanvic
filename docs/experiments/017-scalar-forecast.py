import math
import random
import statistics
import time
from sanvic.scalar_forecast import ScalarForecast


def batch(points, h):
    n = len(points)
    t = points[-1][0]
    if n < 3 or t - points[0][0] < 0.1:
        return None
    mt = math.fsum(a for a, _ in points) / n
    my = math.fsum(b for _, b in points) / n
    xx = math.fsum((a - mt)**2 for a, _ in points)
    xy = math.fsum((a - mt) * (b - my) for a, b in points)
    slope = xy / xx
    offset = t + h - mt
    residual = math.fsum((b - my - slope * (a - mt))**2 for a, b in points)
    std = math.sqrt(residual / (n - 2) * (1 + 1/n + offset**2/xx))
    value = my + slope * offset
    return (value, slope, std) if 0 <= value <= 1 and std <= 0.08 else None


rng = random.Random(42)
segments = [[(i/20, 0.3 + i/200 + rng.uniform(-0.02, 0.02)) for i in range(32)]
            for _ in range(100)]


def online():
    result = []
    for points in segments:
        m = ScalarForecast()
        for t,y in points:
            m.observe(t,y)
            p=m.predict(0.2)
            result.append(None if p.value is None else (p.value,p.slope,p.prediction_std))
    return result


def recompute():
    result=[]
    for points in segments:
        seen=[]
        for point in points:
            seen.append(point)
            result.append(batch(seen,0.2))
    return result


a,b=online(),recompute()
assert len(a)==len(b)
errors=[]
for x,y in zip(a,b):
    assert (x is None)==(y is None)
    if x is not None:
        errors.extend(abs(i-j) for i,j in zip(x,y))
assert max(errors)<1e-10
print('queries',len(a),'accepted',sum(x is not None for x in a),'max abs difference',max(errors))
results={'online':[],'batch':[]}
for i in range(7):
    order=[('online',online),('batch',recompute)]
    if i%2: order.reverse()
    for name,fn in order:
        t=time.process_time(); fn(); results[name].append((time.process_time()-t)*1e3)
print(results)
print('medians ms', {k:statistics.median(v) for k,v in results.items()})

# Forecast 0.2 s after the last of 20 observations, using known synthetic truth.
# Change of direction AFTER observation is deliberately unpredictable.
rng=random.Random(44)
for case in ['constant_velocity','unobserved_reversal']:
    err_model=[];err_hold=[];rejected=0
    for _ in range(200):
        origin=rng.uniform(.25,.55); slope=rng.uniform(.06,.15)
        m=ScalarForecast()
        for i in range(20):
            t=i/20; y=origin+slope*t+rng.uniform(-.02,.02);m.observe(t,y)
        truth=origin+slope*t+(slope if case=='constant_velocity' else -slope)*.2
        p=m.predict(.2)
        if p.value is None: rejected+=1; continue
        err_model.append((p.value-truth)**2);err_hold.append((y-truth)**2)
    print(case,'accepted',len(err_model),'rejected',rejected,'RMSE',math.sqrt(statistics.mean(err_model)),math.sqrt(statistics.mean(err_hold)))
