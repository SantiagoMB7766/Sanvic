"""Isolated CVAT read/hash/parse comparison, not a full import benchmark."""
import hashlib
import io
import json
import platform
import statistics
import time
import tracemalloc
import xml.etree.ElementTree as ET

MAX_XML_BYTES = 4 * 1024 * 1024


def read_xml(source):
    raw = bytearray()
    while len(raw) <= MAX_XML_BYTES:
        chunk = source.read(min(65536, MAX_XML_BYTES + 1 - len(raw)))
        if not isinstance(chunk, bytes):
            raise ValueError("Expected a blocking binary XML stream")
        if not chunk:
            break
        raw.extend(chunk)
    if len(raw) > MAX_XML_BYTES or b"\0" in raw or b"<!" in raw:
        raise ValueError("Unsupported or oversized CVAT XML")
    return raw


def before(source):
    raw = read_xml(source)
    try:
        root = ET.fromstring(raw.decode("utf-8-sig"))
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError("Invalid CVAT XML") from exc
    digest = hashlib.sha256(raw).hexdigest()
    return root, digest


def after(source):
    raw = read_xml(source)
    try:
        text = raw.decode("utf-8-sig")
        digest = hashlib.sha256(raw).hexdigest()
        del raw
        root = ET.fromstring(text)
        del text
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError("Invalid CVAT XML") from exc
    return root, digest


def fixture(size, count):
    header = (f"<annotations><version>1.1</version><meta><task><mode>annotation</mode>"
              f"<flipped>False</flipped><size>{count}</size></task></meta>").encode()
    body = b"".join(
        f'<image id="{i}" name="frame_{i:012d}.png" width="640" height="480">'
        '<box label="person" xtl="10" ytl="20" xbr="50" ybr="100" occluded="0"/>'
        '</image>'.encode() for i in range(count)
    )
    footer = b"</annotations>"
    padding = size - len(header) - len(body) - len(footer)
    assert padding >= 0
    return header + body + b" " * padding + footer


def paired(size, count):
    payload = fixture(size, count)
    root1, digest1 = before(io.BytesIO(payload))
    root2, digest2 = after(io.BytesIO(payload))
    assert digest1 == digest2 == hashlib.sha256(payload).hexdigest()
    assert ET.tostring(root1) == ET.tostring(root2)
    del root1, root2
    results = {name: {"cpu_ns": [], "peak_python_bytes": []} for name in ("before", "after")}
    repetitions, calls = 7, 10
    for i in range(repetitions):
        variants = [("before", before), ("after", after)]
        if i % 2:
            variants.reverse()
        for name, run in variants:
            run(io.BytesIO(payload))
            start = time.process_time_ns()
            for _ in range(calls):
                run(io.BytesIO(payload))
            results[name]["cpu_ns"].append((time.process_time_ns() - start) / calls)
            tracemalloc.start()
            run(io.BytesIO(payload))
            results[name]["peak_python_bytes"].append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
    for result in results.values():
        result["median_cpu_ns"] = statistics.median(result["cpu_ns"])
        result["median_peak_python_bytes"] = statistics.median(result["peak_python_bytes"])
    return {"bytes": size, "images": count, "repetitions": repetitions,
            "calls_per_repetition": calls, "identical_tree_and_digest": True, **results}


if __name__ == "__main__":
    with open('/proc/cpuinfo') as info:
        cpu = next((line.split(':', 1)[1].strip() for line in info if line.startswith('model name')), 'unknown')
    print(json.dumps({"python": platform.python_version(), "platform": platform.platform(),
                      "cpu": cpu, "cases": [paired(size, count) for size, count in
                      ((65536, 16), (1048576, 512), (4194304, 4000))]}, indent=2))
