"""Compare contour coverage and CPU on synthetic silhouettes; no camera."""
import json
import statistics
import time
import cv2
import numpy as np
from sanvic.detection import Detection
from sanvic.preview import ContourCache, PreviewState

def main():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    image = np.full((480, 640, 3), (25, 30, 35), np.uint8)
    boxes = []
    # Two distractors first; two person-shaped silhouettes after them.
    for i, (x, y, c) in enumerate(((95,110,1),(390,110,2),(95,350,0),(390,350,0))):
        if c:
            cv2.ellipse(image, (x,y), (45,65), 0, 0, 360, (180,90,230), -1)
        else:
            cv2.circle(image, (x,y-65), 18, (180,90,230), -1)
            cv2.rectangle(image, (x-20,y-47), (x+20,y+20), (180,90,230), -1)
            cv2.line(image, (x-12,y+15), (x-24,y+72), (180,90,230), 13)
            cv2.line(image, (x+12,y+15), (x+24,y+72), (180,90,230), 13)
        boxes.append(Detection(c, "person" if c == 0 else "object", .99-i*.05,
                               (x-58.,y-90.,x+58.,y+90.)))
    state = PreviewState(tuple(boxes), 0., False)
    result = {}
    caches = {p: ContourCache(profile=p) for p in ("standard","fast","balanced")}
    for p, cache in caches.items():
        cv2.setRNGSeed(42)
        polygons = cache.resolve(image,state)
        result[p] = {"indices": [i for i,v in enumerate(polygons) if v is not None], "cpu_ms": []}
    for rep in range(7):
        order = list(caches) if rep%2==0 else list(reversed(caches))
        for p in order:
            cv2.setRNGSeed(42)
            start = time.process_time_ns()
            for _ in range(30):
                caches[p].resolve(image,state)
            result[p]["cpu_ms"].append((time.process_time_ns()-start)/30/1e6)
    for v in result.values():
        v["median_cpu_ms"] = statistics.median(v["cpu_ms"])
    print(json.dumps({"opencv":cv2.__version__,"threads":cv2.getNumThreads(),"results":result},indent=2))
if __name__ == "__main__":
    main()
