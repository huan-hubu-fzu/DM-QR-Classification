"""Bounded integer reference for the V11 QR proposal rules, not RTL simulation."""
from itertools import combinations


def scan_runs(values):
    runs = [0] * 5
    color = False
    for pos, black in enumerate(list(values) + [False]):
        if pos == 0:
            color, runs = black, [1, 0, 0, 0, 0]
        elif black == color:
            runs[0] += 1
        else:
            total = sum(runs)
            if (color and 7 <= total <= 112 and min(runs) > 0
                    and all(total <= runs[i] * 14 <= total * 3 for i in (0, 1, 3, 4))
                    and total * 4 <= runs[2] * 14 <= total * 8):
                yield pos-runs[0]-runs[1]-(runs[2]+1)//2, (total+3)//7
            runs, color = [1] + runs[:4], black


def locate(gray):
    lo, hi = min(map(min, gray)), max(map(max, gray))
    if hi-lo < 12:
        return None
    threshold = (lo+hi)//2
    clusters = []
    for y, row in enumerate(gray):
        for x, m in scan_runs([v < threshold for v in row]):
            for cl in clusters:
                if cl['m'] <= m*2 and m <= cl['m']*2 and abs(x-cl['x']) <= m and abs(y-cl['last']) <= m*2:
                    cl['last'], cl['h'] = y, min(15, cl['h']+1)
                    break
            else:
                if len(clusters) < 12:
                    clusters.append(dict(x=x, y=y, first=y, last=y, m=m, h=1, v=0))
    for x in range(len(gray[0])):
        for y, m in scan_runs([row[x] < threshold for row in gray]):
            for cl in clusters:
                if (cl['m'] <= m*2 and m <= cl['m']*2 and abs(x-cl['x']) <= m*2
                        and cl['first']-m*2 <= y <= cl['last']+m*2):
                    cl['y'], cl['v'] = y, min(15, cl['v']+1)
                    break
    best = None
    for a in range(len(clusters)):
        for b, c in combinations(range(len(clusters)), 2):
            if a in (b, c):
                continue
            pts = [clusters[k] for k in (a, b, c)]
            m = max(p['m'] for p in pts)
            if any(p['h'] < 2 or p['v'] < 2 for p in pts) or m > 2*min(p['m'] for p in pts):
                continue
            ux, uy = pts[1]['x']-pts[0]['x'], pts[1]['y']-pts[0]['y']
            vx, vy = pts[2]['x']-pts[0]['x'], pts[2]['y']-pts[0]['y']
            lu, lv = ux*ux+uy*uy, vx*vx+vy*vy
            if not (min(lu, lv) >= 64*m*m and lu <= 4*lv and lv <= 4*lu and abs(ux*vx+uy*vy) <= (lu+lv)//4):
                continue
            xs = [p['x'] for p in pts] + [pts[1]['x']+pts[2]['x']-pts[0]['x']]
            ys = [p['y'] for p in pts] + [pts[1]['y']+pts[2]['y']-pts[0]['y']]
            score = 512+4*sum(p['h']+p['v'] for p in pts)
            box = (max(0, min(xs)-4*m), max(0, min(ys)-4*m),
                   min(127, max(xs)+4*m), min(127, max(ys)+4*m))
            if best is None or score > best['score']:
                best = dict(box=box, score=score)
    return best
