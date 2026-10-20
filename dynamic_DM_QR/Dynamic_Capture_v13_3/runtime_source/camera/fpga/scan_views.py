"""Deterministic camera views; no barcode detector or classification runs here."""
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class ScanView:
    name: str
    x0: int
    y0: int
    x1: int
    y1: int
    scale: float

    def crop(self, frame):
        return frame[self.y0:self.y1, self.x0:self.x1]

    def metadata(self):
        return asdict(self)


def _center_square(width, height, size, name):
    size = min(size, width, height)
    x0, y0 = (width-size)//2, (height-size)//2
    # Conservative gain: the smaller of horizontal and vertical gains.
    return ScanView(name, x0, y0, x0+size, y0+size,
                    min(width/size, height/size))


def make_scan_plan(frame_shape):
    """Center-first pyramid followed by complete overlapping detail coverage.

    All coordinates depend only on frame dimensions, never on image content.
    Therefore this adapter improves sampling resolution but does not locate a code.
    """
    height, width = frame_shape[:2]
    plan = [ScanView('full', 0, 0, width, height, 1.0)]
    for size, name in ((320, 'center_1p5x'), (224, 'center_2p14x'),
                       (176, 'center_2p73x')):
        view = _center_square(width, height, size, name)
        if (view.x0, view.y0, view.x1, view.y1) not in {
                (v.x0, v.y0, v.x1, v.y1) for v in plan}:
            plan.append(view)

    tile = min(256, width, height)
    # Half-tile stride gives overlap, so codes crossing a tile boundary are not lost.
    xs = list(range(0, max(1, width-tile+1), max(1, tile//2)))
    ys = list(range(0, max(1, height-tile+1), max(1, tile//2)))
    if not xs or xs[-1] != width-tile:
        xs.append(max(0, width-tile))
    if not ys or ys[-1] != height-tile:
        ys.append(max(0, height-tile))
    centers = ((width-tile)/2, (height-tile)/2)
    coordinates = [(x, y) for y in ys for x in xs]
    coordinates.sort(key=lambda p: abs(p[0]-centers[0])+abs(p[1]-centers[1]))
    occupied = {(v.x0, v.y0, v.x1, v.y1) for v in plan}
    for index, (x0, y0) in enumerate(coordinates):
        box = (x0, y0, x0+tile, y0+tile)
        if box not in occupied:
            plan.append(ScanView(f'detail_{index:02d}', *box,
                                 min(width/tile, height/tile)))
    return plan


def map_box_to_frame(box_128, view, frame_shape):
    height, width = frame_shape[:2]
    x0, y0, x1, y1 = box_128
    view_w, view_h = view.x1-view.x0, view.y1-view.y0
    mapped = [view.x0 + int(x0*view_w/128),
              view.y0 + int(y0*view_h/128),
              view.x0 + int((x1+1)*view_w/128)-1,
              view.y0 + int((y1+1)*view_h/128)-1]
    return [max(0, min(width-1, mapped[0])), max(0, min(height-1, mapped[1])),
            max(0, min(width-1, mapped[2])), max(0, min(height-1, mapped[3]))]
