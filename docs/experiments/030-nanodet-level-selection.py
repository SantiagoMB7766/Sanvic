import json,platform,statistics,time,tracemalloc
import numpy as np
SIZES=(2704,676,169)
def before(classes,logits,threshold,k):
    scores_by_class=np.concatenate(classes)
    labels=np.argmax(scores_by_class,axis=1)
    scores=scores_by_class[np.arange(len(labels)),labels]
    candidates=np.flatnonzero(scores>=threshold)
    candidates=candidates[np.argsort(-scores[candidates],kind='stable')[:k]]
    if not candidates.size: return candidates,labels[candidates],scores[candidates],np.empty((0,32),dtype=np.float64)
    selected=np.concatenate(logits)[candidates].astype(np.float64)
    return candidates,labels[candidates],scores[candidates],selected

def after(classes,logits,threshold,k):
    level_labels=[np.argmax(cls,axis=1) for cls in classes]
    labels=np.concatenate(level_labels)
    scores=np.concatenate([cls[np.arange(len(cls)), lab] for cls,lab in zip(classes,level_labels)])
    candidates=np.flatnonzero(scores>=threshold)
    candidates=candidates[np.argsort(-scores[candidates],kind='stable')[:k]]
    selected=np.empty((len(candidates),32),dtype=np.float64)
    offset=0
    for level in logits:
        end=offset+len(level)
        mask=(candidates>=offset)&(candidates<end)
        selected[mask]=level[candidates[mask]-offset]
        offset=end
    return candidates,labels[candidates],scores[candidates],selected

def fixture(kind):
    rng=np.random.default_rng(30)
    classes=[rng.uniform(0,.3 if kind!='dense' else 1,(n,80)).astype(np.float32) for n in SIZES]
    logits=[rng.normal(size=(n,32)).astype(np.float32) for n in SIZES]
    if kind=='sparse':
        for c in classes: c[::200,0]=.8
    return classes,logits,.4,300

def main():
    results={}
    for kind in ('empty','sparse','dense'):
        args=fixture(kind)
        a,b=before(*args),after(*args)
        assert all(np.array_equal(x,y) and x.dtype==y.dtype for x,y in zip(a,b))
        data={key:{'cpu_ns':[],'peak_bytes':[]} for key in ('before','after')}
        for i in range(7):
            variants=[('before',before),('after',after)]
            if i%2: variants.reverse()
            for key,fn in variants:
                fn(*args); start=time.process_time_ns()
                for _ in range(100): fn(*args)
                data[key]['cpu_ns'].append((time.process_time_ns()-start)/100)
                tracemalloc.start(); fn(*args); data[key]['peak_bytes'].append(tracemalloc.get_traced_memory()[1]); tracemalloc.stop()
        for d in data.values():
            d['median_cpu_ns']=statistics.median(d['cpu_ns']); d['median_peak_bytes']=statistics.median(d['peak_bytes'])
        results[kind]={'candidates':len(a[0]),**data}
    print(json.dumps({'python':platform.python_version(),'numpy':np.__version__,'platform':platform.platform(),'repetitions':7,'calls_per_repetition':100,'cases':results},indent=2))
if __name__=='__main__': main()
