"""Pieces of a generated alpine landscape, shared by draw-umbra.py and build-mrrp-theme.py.

Everything random comes from `rng` or an explicit seed, so a scene is the same every time it is
drawn, as long as its script calls these in the same order.
"""
import math
import random

rng = random.Random(1729)


def f(v):
    return f'{v:.1f}'.rstrip('0').rstrip('.') if abs(v - round(v)) > 1e-6 else str(int(round(v)))


def noise(seed):
    r = random.Random(seed)
    values = [r.uniform(-1, 1) for _ in range(1024)]

    def at(x):
        i = math.floor(x)
        t = x - i
        t = t * t * (3 - 2 * t)
        a, b = values[i % 1024], values[(i + 1) % 1024]
        return a + (b - a) * t
    return at


def fbm(seed, octaves=5):
    layers = [noise(seed * 97 + k) for k in range(octaves)]

    def at(x):
        total, amp, freq, norm = 0, 1, 1, 0
        for n in layers:
            total += amp * n(x * freq)
            norm += amp
            amp *= .52
            freq *= 2.13
        return total / norm
    return at


def interp(points, x):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1] if x > points[-1][0] else points[0][1]


def profile(ctrl, seed, amp, scale=1 / 70, step=5, peaks=(), jitter=1.2):
    """A jagged ridgeline through CTRL; noise fades near PEAKS so the summits stay sharp."""
    n = fbm(seed)
    out = []
    x = ctrl[0][0]
    while x <= ctrl[-1][0] + 1e-6:
        calm = min([1] + [min(1, abs(x - p) / 55) for p in peaks])
        y = interp(ctrl, x) + amp * calm * n(x * scale) + rng.uniform(-jitter, jitter) * calm
        out.append((x, y))
        x += step
    return out


def poly(points, close=True):
    d = 'M' + ' '.join(f'{f(x)},{f(y)}' for x, y in points)
    return d + ('Z' if close else '')


def filled(points, bottom):
    return poly(points + [(points[-1][0], bottom), (points[0][0], bottom)])


def tree(x, y, h, w, sway=0.0):
    """A conifer silhouette standing at (x, y): tiers of branches, narrow at the tip."""
    tiers = max(3, int(h / 6))
    left, right = [], []
    for i in range(tiers + 1):
        t = i / tiers
        ty = y - h + h * t
        reach = w * (0.15 + 0.85 * t) * (0.8 + 0.3 * rng.random())
        lean = sway * (1 - t) * h * .08
        left.append((x + lean - reach, ty + h / tiers * .35))
        left.append((x + lean - reach * .45, ty))
        right.append((x + lean + reach, ty + h / tiers * .35))
        right.append((x + lean + reach * .45, ty))
    pts = [(x + sway * h * .08, y - h - h * .06)] + right + [(x + w * .12, y + 2), (x - w * .12, y + 2)] + left[::-1]
    return poly(pts)


def treeline(edge, every, height, width, density=1.0, start=None, end=None):
    out = []
    x = start if start is not None else edge[0][0]
    end = end if end is not None else edge[-1][0]
    while x < end:
        if rng.random() < density:
            h = height * (0.55 + 0.6 * rng.random())
            out.append(tree(x, interp(edge, x) + 3, h, h * (0.18 + 0.08 * rng.random()), rng.uniform(-1, 1)))
        x += every * (0.6 + 0.8 * rng.random())
    return out


def path(d, fill='none', **attrs):
    extra = ''.join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def gullies(edge, peak, side, count, reach, colour, opacity, seed):
    """Couloirs running down a face from the ridge: the texture of snow and rock in starlight."""
    r = random.Random(seed)
    out = []
    for _ in range(count):
        x0 = peak + side * r.uniform(8, reach)
        y0 = interp(edge, x0) + r.uniform(2, 10)
        length = r.uniform(40, 150)
        pts = [(x0, y0)]
        x, y = x0, y0
        for _ in range(int(length / 7)):
            x += side * r.uniform(1.2, 4.5)
            y += r.uniform(5, 8)
            pts.append((x, y))
        # Each couloir narrows to nothing downhill rather than stopping on a rounded end.
        half = r.uniform(.8, 1.9) / 2
        widths = [half * (1 - (i / (len(pts) - 1)) ** 1.4) + .05 for i in range(len(pts))]
        outline = [(x - w, y) for (x, y), w in zip(pts, widths)] + [(x + w, y) for (x, y), w in zip(pts[::-1], widths[::-1])]
        out.append(path(poly(outline), colour, opacity=f'{opacity * r.uniform(.5, 1.1):.2f}'))
    return out


def face(edge, peaks, water, peak, side, spread, drop, seed, wobble=26):
    """A whole face of a summit: from the ragged arête falling away from PEAK, out along the ridge to
    the saddle before the next of PEAKS (or the edge of the picture), and down to the far bank at WATER.

    Its shading fades with height alone, over DROP pixels below the summit, so the only edges it
    shows are the arête and the skyline. DROP stops at the saddle: neighbouring faces meet where
    both have faded out. Returns the outline, the summit's height and the drop."""
    r = random.Random(seed)
    bend = fbm(seed + 500, 3)
    summit = interp(edge, peak)
    beyond = [p for p in peaks if (p - peak) * side > 0]
    top = [(x, y) for x, y in edge if (x - peak) * side >= 0]
    if side < 0:
        top.reverse()
    if beyond:
        nxt = min(beyond, key=lambda p: abs(p - peak))
        top = [(x, y) for x, y in top if (nxt - x) * side > 0]
        top = top[:max(range(len(top)), key=lambda i: top[i][1]) + 1]
        drop = min(drop, top[-1][1] - summit)
    fold = []
    steps = 28
    for i in range(steps + 1):
        t = i / steps
        fold.append((peak + side * spread * (.1 * t + .32 * t * t) + wobble * bend(t * 4 + seed) * t + r.uniform(-2.5, 2.5),
                     summit + drop * t))
    bottom = water + 12
    return poly(top + [(top[-1][0], bottom), (fold[-1][0], bottom)] + fold[::-1]), summit, drop
