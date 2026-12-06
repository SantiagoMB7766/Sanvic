import numpy as np
import cv2

def frames(seconds: float, fps: int = 25):
    """Deterministic scene: static / moving rectangle / static. No people."""
    for i in range(round(seconds*fps)):
        t = i/fps
        image = np.zeros((360,640,3), dtype=np.uint8)
        phase = t % 12
        x = 20 if phase < 4 else (20 + int((phase-4)*100) if phase < 8 else 420)
        cv2.rectangle(image,(x,100),(x+80,230),(210,210,210),-1)
        yield t,image
