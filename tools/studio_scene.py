"""Server-only synthetic tabletop. No annotations are passed to the worker."""

import numpy as np


def tabletop(index: int, texture: np.ndarray) -> np.ndarray:
    if not 0 <= index < 600:
        raise ValueError("Outside tabletop sequence")
    segment, i = divmod(index, 256)
    x, y = 90, 200
    if segment == 0:
        y -= min(60, max(0, i-20)*2, max(0, 130-i)*2)
        x += min(34, max(0, i-55), max(0, 200-i))
    elif segment == 1:
        x += min(42, max(0, i-30), max(0, 145-i))
    else:
        y -= max(0, i-50)*2
    image = np.full((320, 180, 3), (64, 43, 26), np.uint8)
    image[200:212, 8:172] = (87, 136, 179)
    for left in (16, 150):
        image[212:280, left:left+14] = (67, 94, 126)
    image[y-40:y, x-20:x+20] = texture
    image[y-40:y-34, x-20:x+20] = (40, 184, 242)
    image[y-34:y-25, x-5:x+5] = (208, 235, 253)
    if segment == 1 and 180 <= i < 215:
        image[145:200, 74:99] = (160, 122, 80)
    return image
