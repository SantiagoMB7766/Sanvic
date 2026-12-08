import io, hashlib, time, tracemalloc, statistics, json, platform
MAX_XML_BYTES=4*1024*1024

def before(source):
    raw_buffer=bytearray()
    while len(raw_buffer)<=MAX_XML_BYTES:
        chunk=source.read(min(65536, MAX_XML_BYTES+1-len(raw_buffer)))
        if not isinstance(chunk,bytes): raise ValueError
        if not chunk: break
        raw_buffer.extend(chunk)
    raw=bytes(raw_buffer)
    del raw_buffer
    return raw

def after(source):
    raw=bytearray()
    while len(raw)<=MAX_XML_BYTES:
        chunk=source.read(min(65536, MAX_XML_BYTES+1-len(raw)))
        if not isinstance(chunk,bytes): raise ValueError
        if not chunk: break
        raw.extend(chunk)
    return raw

def process(fn,payload):
    raw=fn(io.BytesIO(payload))
    assert len(raw)<=MAX_XML_BYTES and b'\0' not in raw and b'<!' not in raw
    return hashlib.sha256(raw).digest(),raw.decode('utf-8-sig')

def paired(n):
    payload=b'<annotations>'+b' '*(n-27)+b'</annotations>'
    assert len(payload)==n
    assert process(before,payload)==process(after,payload)
    result={name:{'cpu_ns':[],'peak':[]} for name in ('before','after')}
    for i in range(7):
        functions=[('before',before),('after',after)]
        if i%2: functions.reverse()
        for name,fn in functions:
            process(fn,payload)
            start=time.process_time_ns()
            for _ in range(30): process(fn,payload)
            result[name]['cpu_ns'].append((time.process_time_ns()-start)/30)
            tracemalloc.start(); process(fn,payload); result[name]['peak'].append(tracemalloc.get_traced_memory()[1]); tracemalloc.stop()
    return {k:v|{'median_cpu_ns':statistics.median(v['cpu_ns']),'median_peak':statistics.median(v['peak'])} for k,v in result.items()}

if __name__=='__main__':
    print(json.dumps({'python':platform.python_version(),'platform':platform.platform(),'cpu':next((s.split(':',1)[1].strip() for s in open('/proc/cpuinfo') if s.startswith('model name')),'unknown'),'sizes':{str(n):paired(n) for n in (1024,1024**2,4*1024**2)}},indent=2))
