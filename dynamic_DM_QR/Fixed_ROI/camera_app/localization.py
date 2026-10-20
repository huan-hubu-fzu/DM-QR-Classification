from config import ROI_FRACTION


def fixed_roi(frame):
    h, w = frame.shape[:2]
    size = int(min(h, w) * ROI_FRACTION)
    x, y = (w-size)//2, (h-size)//2
    return (x, y, size, size), frame[y:y+size, x:x+size].copy()
