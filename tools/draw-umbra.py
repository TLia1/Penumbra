#!/usr/bin/env python3
"""Draw assets/wallpaper-umbra.svg: totality over a black alpine lake, in Penumbra's own colours.

The scene is generated (ridges, trees and ripples come from seeded noise), so edit this file and
run it again rather than editing the SVG; then run tools/build-wallpapers.py wallpaper-umbra to
render the stills and split the animated layers. Every top-level `layer-*` group becomes one
layer in UmbraScene.qml, drawn in document order.
"""
import math
import random
from pathlib import Path

W, H = 2560, 1600
WATER = 1000            # The far bank; UmbraScene.qml and WallpaperMusic.qml use it too.
SUN = (1856, 372)       # The eclipse; UmbraScene.qml and penumbra-wallpaper use it too.
R = 82                  # Radius of the eclipsing moon.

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


PEAKS = (712, 1572, 2262)


def face(edge, peak, side, spread, drop, seed, wobble=26):
    """A whole face of a summit: from the ragged arête falling away from PEAK, out along the ridge to
    the saddle before the next summit (or the edge of the picture), and down to the far bank.

    Its shading fades with height alone, over DROP pixels below the summit, so the only edges it
    shows are the arête and the skyline. DROP stops at the saddle: neighbouring faces meet where
    both have faded out. Returns the outline, the summit's height and the drop."""
    r = random.Random(seed)
    bend = fbm(seed + 500, 3)
    summit = interp(edge, peak)
    beyond = [p for p in PEAKS if (p - peak) * side > 0]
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
    bottom = WATER + 12
    return poly(top + [(top[-1][0], bottom), (fold[-1][0], bottom)] + fold[::-1]), summit, drop


# ── Geometry ────────────────────────────────────────────────────────────────

# Far range: low and hazy, lit from behind by the totality glow along the horizon.
range_ctrl = [(-20, 790), (140, 750), (300, 705), (420, 728), (560, 700), (760, 670), (900, 690),
              (1040, 652), (1150, 614), (1230, 646), (1312, 604), (1420, 652), (1520, 690), (1700, 700),
              (1840, 745), (1990, 700), (2160, 672), (2330, 690), (2470, 716), (2590, 735)]
range_edge = profile(range_ctrl, 11, 16, 1 / 34, peaks=[1150, 1312])

# Main ridge: a tall summit on the left, a saddle under the clock, two peaks either side of the
# notch where the eclipse hangs.
ridge_ctrl = [(-20, 760), (110, 700), (250, 650), (400, 575), (540, 515), (650, 470), (712, 438),
              (780, 488), (860, 540), (960, 600), (1060, 660), (1160, 710), (1260, 738), (1350, 724),
              (1430, 680), (1500, 618), (1572, 556), (1640, 598), (1720, 660), (1800, 720),
              (1860, 760), (1930, 732), (2010, 690), (2100, 640), (2190, 598), (2262, 572),
              (2340, 616), (2440, 660), (2590, 690)]
ridge_edge = profile(ridge_ctrl, 23, 9, 1 / 48, peaks=[712, 1572, 2262])

# Forested foothills reaching down to the far bank, leaving the valley mouth open.
foot_left_ctrl = [(-20, 850), (200, 862), (420, 884), (640, 912), (860, 940), (1060, 968),
                  (1240, 990), (1400, 1004)]
foot_right_ctrl = [(1980, 1004), (2120, 978), (2280, 948), (2420, 918), (2590, 900)]
foot_left = profile(foot_left_ctrl, 31, 7, 1 / 40)
# Forest climbing the lower slopes of the ridge, under the mist.
timber = profile([(-20, 806), (300, 786), (600, 778), (900, 796), (1200, 806), (1500, 794), (1800, 818),
                  (2100, 794), (2400, 774), (2590, 784)], 29, 12, 1 / 45)
foot_right = profile(foot_right_ctrl, 37, 7, 1 / 40)

# Shores across the water, and the near banks the viewer stands on.
shore_left_top = profile([(-20, 1030), (160, 1032), (360, 1046), (560, 1064), (700, 1078)], 41, 3, 1 / 30)
shore_left_water = [(700, 1084), (560, 1082), (380, 1076), (160, 1072), (-20, 1074)]
shore_right_top = profile([(1940, 1050), (2080, 1036), (2250, 1022), (2420, 1010), (2590, 1006)], 43, 3, 1 / 30)
shore_right_water = [(2590, 1052), (2420, 1054), (2250, 1058), (2080, 1060), (1940, 1056)]


# ── Document ────────────────────────────────────────────────────────────────

out = []
w = out.append
w(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
w('<defs>')
w(f'<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#040307"/><stop offset=".22" stop-color="#07060c"/>'
  '<stop offset=".42" stop-color="#0d0a17"/><stop offset=".53" stop-color="#151025"/><stop offset=".6" stop-color="#22163a"/>'
  '<stop offset=".64" stop-color="#2c1b44"/><stop offset=".72" stop-color="#170f27"/><stop offset="1" stop-color="#08070d"/></linearGradient>')
# Totality: the sky is dark overhead but the horizon glows all round, lit from outside the shadow.
w('<radialGradient id="twilight"><stop stop-color="#b04a8f" stop-opacity=".34"/><stop offset=".45" stop-color="#7a3a9c" stop-opacity=".16"/>'
  '<stop offset="1" stop-color="#4b2a7a" stop-opacity="0"/></radialGradient>')
w('<radialGradient id="afterglow"><stop stop-color="#8b5cf6" stop-opacity=".30"/><stop offset=".5" stop-color="#6d28d9" stop-opacity=".1"/>'
  '<stop offset="1" stop-color="#6d28d9" stop-opacity="0"/></radialGradient>')
w('<radialGradient id="halo"><stop stop-color="#e2d2ff"/><stop offset=".12" stop-color="#c4a5ff" stop-opacity=".55"/>'
  '<stop offset=".3" stop-color="#9b6fe6" stop-opacity=".22"/><stop offset=".62" stop-color="#6d28d9" stop-opacity=".07"/>'
  '<stop offset="1" stop-color="#6d28d9" stop-opacity="0"/></radialGradient>')
w('<linearGradient id="streamer" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#efe4ff"/><stop offset=".35" stop-color="#c4a5ff" stop-opacity=".5"/>'
  '<stop offset="1" stop-color="#9b6fe6" stop-opacity="0"/></linearGradient>')
w('<linearGradient id="streamer-rose" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#ffe0ef"/><stop offset=".35" stop-color="#e48ac0" stop-opacity=".45"/>'
  '<stop offset="1" stop-color="#b04a8f" stop-opacity="0"/></linearGradient>')
w('<radialGradient id="body" cx="38%" cy="70%" r="75%"><stop stop-color="#151021"/><stop offset=".6" stop-color="#09070f"/><stop offset="1" stop-color="#050408"/></radialGradient>')
# Light that reaches the land from the eclipse: summits and treetops nearest it catch a rim.
w(f'<radialGradient id="rim" gradientUnits="userSpaceOnUse" cx="{SUN[0]}" cy="{SUN[1]}" r="1500">'
  '<stop stop-color="#efe4ff" stop-opacity=".95"/><stop offset=".2" stop-color="#c4a5ff" stop-opacity=".7"/>'
  '<stop offset=".55" stop-color="#9b6fe6" stop-opacity=".32"/><stop offset="1" stop-color="#6d28d9" stop-opacity=".1"/></radialGradient>')
w(f'<radialGradient id="sheen" gradientUnits="userSpaceOnUse" cx="{SUN[0]}" cy="{SUN[1]}" r="1100">'
  '<stop stop-color="#3b2c62" stop-opacity=".9"/><stop offset=".45" stop-color="#271c44" stop-opacity=".5"/>'
  '<stop offset="1" stop-color="#1a1330" stop-opacity="0"/></radialGradient>')
w('<linearGradient id="far" x2="0" y2="1"><stop stop-color="#231938"/><stop offset=".5" stop-color="#1a132b"/><stop offset="1" stop-color="#130e21"/></linearGradient>')
w('<linearGradient id="ridge" x2="0" y2="1"><stop stop-color="#130f1f"/><stop offset=".55" stop-color="#0e0b18"/><stop offset="1" stop-color="#0b0913"/></linearGradient>')
w('<linearGradient id="hill" x2="0" y2="1"><stop stop-color="#0b0912"/><stop offset="1" stop-color="#08070e"/></linearGradient>')
w('<radialGradient id="mist"><stop stop-color="#5b3fa8" stop-opacity=".55"/><stop offset=".5" stop-color="#4b2f7a" stop-opacity=".22"/>'
  '<stop offset="1" stop-color="#3b2563" stop-opacity="0"/></radialGradient>')
w(f'<linearGradient id="water" x2="0" y2="1"><stop stop-color="#20163a"/><stop offset=".08" stop-color="#1a1230"/>'
  '<stop offset=".35" stop-color="#110c20"/><stop offset=".75" stop-color="#0a0813"/><stop offset="1" stop-color="#06050a"/></linearGradient>')
w('<radialGradient id="lane"><stop stop-color="#c4a5ff" stop-opacity=".30"/><stop offset=".4" stop-color="#8b5cf6" stop-opacity=".12"/>'
  '<stop offset="1" stop-color="#6d28d9" stop-opacity="0"/></radialGradient>')
w('<linearGradient id="reflection-fade" x2="0" y2="1"><stop stop-color="white" stop-opacity=".55"/><stop offset=".55" stop-color="white" stop-opacity=".12"/>'
  '<stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>')
w(f'<mask id="reflection-mask" maskUnits="userSpaceOnUse" x="0" y="{WATER}" width="{W}" height="{H - WATER}">'
  f'<rect y="{WATER}" width="{W}" height="{H - WATER}" fill="url(#reflection-fade)"/></mask>')
w(f'<clipPath id="below"><rect y="{WATER}" width="{W}" height="{H - WATER}"/></clipPath>')
w('<linearGradient id="bank" x2="0" y2="1"><stop stop-color="#0a0812"/><stop offset="1" stop-color="#040307"/></linearGradient>')
w('<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="80"/></filter>')
w('<filter id="wisp" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>')
w('<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>')
w('<filter id="haze" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="12"/></filter>')
w('</defs>')

# Backdrop: the sky and the glow of totality all along the horizon.
w(f'<rect width="{W}" height="{H}" fill="url(#sky)"/>')
w(f'<ellipse cx="760" cy="{WATER - 40}" rx="1300" ry="300" fill="url(#twilight)"/>')
w(f'<ellipse cx="2050" cy="{WATER - 60}" rx="900" ry="260" fill="url(#twilight)" opacity=".7"/>')
w(f'<ellipse cx="{SUN[0]}" cy="{SUN[1] + 260}" rx="1000" ry="560" fill="url(#afterglow)"/>')

# Stars: QML draws these so they can twinkle; the still image keeps them as circles.
w('<g id="layer-stars" fill="#ddd0f5">')
glints = {17, 54, 88, 121}
for i in range(138):
    x = rng.uniform(10, W - 10)
    y = (WATER - 260) * rng.random() ** 1.25 + 12
    near = math.hypot(x - SUN[0], y - SUN[1])
    if near < R + 40:
        continue
    fade = (1 - y / (WATER - 180)) ** .6 * min(1, (near - R) / 340)
    r = rng.uniform(.6, 2.1)
    opacity = max(.05, min(.75, rng.uniform(.18, .72) * fade))
    glint = ' class="glint"' if i in glints else ''
    w(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}" opacity="{opacity:.2f}"{glint}/>')
w('</g>')

# A faint band of the galaxy, slanting down the left of the sky.
w('<g id="layer-nebula" transform="rotate(22 760 420)">')
w('<ellipse cx="760" cy="420" rx="900" ry="150" fill="#6e2cb9" opacity=".09" filter="url(#soft)"/>')
w('<ellipse cx="470" cy="400" rx="440" ry="100" fill="#b04a8f" opacity=".06" filter="url(#soft)"/>')
w('<ellipse cx="1080" cy="440" rx="380" ry="90" fill="#5b3fa8" opacity=".07" filter="url(#soft)"/>')
w('</g>')

w(f'<circle id="layer-halo" cx="{SUN[0]}" cy="{SUN[1]}" r="620" fill="url(#halo)" opacity=".5"/>')

# Thin cloud, lit lavender where it crosses the glow of the corona.
w('<g id="layer-veil">')
for cx, cy, span, lit in [(980, 300, 520, .05), (1460, 418, 620, .08), (2200, 470, 560, .09), (1700, 250, 420, .07),
                          (420, 210, 460, .045), (2380, 300, 360, .06), (1130, 520, 400, .05)]:
    for k in range(3):
        s = span * (1 - .18 * k)
        x0 = cx - s / 2 + k * span * .06
        y0 = cy + k * 4
        w(path(f'M{f(x0)} {f(y0)} q{f(s * .35)} {f(-7 + k * 2)} {f(s * .6)} {f(-3.5 + k)} t{f(s * .4)} 1 '
               f'q{f(-s * .45)} {f(-1.6)} {f(-s)} {f(2.4)} Z', fill='#a58be0', opacity=f'{lit * (1 - .2 * k):.3f}'))
w('</g>')

# The corona: long equatorial streamers, shorter polar plumes.
def streamer(angle, length, width, opacity, gradient):
    L, s = length, width
    return (f'<path d="M{f(-s)} 0C{f(-s * .35)} {f(-L * .3)} {f(-s * .07)} {f(-L * .7)} 0 {f(-L)}'
            f'C{f(s * .07)} {f(-L * .7)} {f(s * .35)} {f(-L * .3)} {f(s)} 0Z" '
            f'transform="rotate({angle}) translate(0 {f(-R * .9)})" fill="url(#{gradient})" opacity="{opacity}"/>')


w(f'<g id="layer-corona" transform="translate({SUN[0]} {SUN[1]})" filter="url(#wisp)">')
for angle, length, width, opacity in [(72, 290, 22, .55), (100, 190, 19, .34), (252, 270, 22, .5), (282, 170, 17, .32),
                                      (14, 120, 16, .28), (42, 150, 18, .26), (165, 130, 16, .26), (205, 110, 14, .22),
                                      (320, 135, 16, .24), (348, 100, 13, .2), (128, 95, 12, .2), (228, 90, 12, .18)]:
    w(streamer(angle, length, width, opacity, 'streamer'))
w('</g>')
w(f'<g id="layer-wisps" transform="translate({SUN[0]} {SUN[1]})" filter="url(#wisp)">')
for angle, length, width, opacity in [(60, 210, 16, .32), (240, 200, 16, .32), (128, 120, 13, .24), (300, 110, 13, .22),
                                      (190, 85, 11, .2), (20, 80, 11, .18)]:
    w(streamer(angle, length, width, opacity, 'streamer-rose'))
w('</g>')

w(f'<circle id="layer-body" cx="{SUN[0]}" cy="{SUN[1]}" r="{R}" fill="url(#body)"/>')
w('<g id="layer-limb">')
w(f'<circle cx="{SUN[0]}" cy="{SUN[1]}" r="{R + 9}" fill="none" stroke="#cdb4ff" stroke-width="24" filter="url(#haze)" opacity=".45"/>')
w(f'<circle cx="{SUN[0]}" cy="{SUN[1]}" r="{R + .5}" fill="none" stroke="#d9c4ff" stroke-width="7" filter="url(#glow)" opacity=".7"/>')
w(f'<circle cx="{SUN[0]}" cy="{SUN[1]}" r="{R + .2}" fill="none" stroke="#f4ecff" stroke-width="1.6" opacity=".9"/>')
w('</g>')
bead = (SUN[0] - R * .74, SUN[1] + R * .67)
w('<g id="layer-bead">')
w(f'<ellipse cx="{bead[0]:.1f}" cy="{bead[1]:.1f}" rx="78" ry="1" fill="#f6e8ff" opacity=".45"/>')
w(f'<ellipse cx="{bead[0]:.1f}" cy="{bead[1]:.1f}" rx="1" ry="26" fill="#f6e8ff" opacity=".3"/>')
w(f'<circle cx="{bead[0]:.1f}" cy="{bead[1]:.1f}" r="17" fill="#f3d6ff" filter="url(#glow)" opacity=".85"/>')
w(f'<circle cx="{bead[0]:.1f}" cy="{bead[1]:.1f}" r="3.6" fill="#ffffff"/>')
w('</g>')

# Far range, faint behind the main ridge.
w('<g id="layer-range">')
w(path(filled(range_edge, WATER + 12), 'url(#far)'))
w(path(poly(range_edge, False), stroke='url(#rim)', stroke_width='1.2', opacity='.35'))
w('</g>')

# Main ridge: silhouettes, a sheen on the faces turned to the eclipse, rim light, couloirs.
w('<g id="layer-ridge">')
w(path(filled(ridge_edge, WATER + 12), 'url(#ridge)'))
# The eclipse lights the faces turned to it; the others fall into shadow. Both fade downhill, and
# the couloirs scored into each face fade with it.
faces = [(712, 1, True, 230, 300, 18, 170), (712, -1, False, 250, 330, 22, 210),
         (1572, 1, True, 170, 230, 12, 130), (1572, -1, False, 180, 240, 14, 150),
         (2262, -1, True, 220, 230, 16, 180), (2262, 1, False, 150, 190, 10, 130)]
tones = {True: '<stop stop-color="#2b2146" stop-opacity=".85"/><stop offset=".55" stop-color="#211934" stop-opacity=".4"/>'
               '<stop offset="1" stop-color="#1a1429" stop-opacity="0"/>',
         False: '<stop stop-color="#040307" stop-opacity=".7"/><stop offset=".6" stop-color="#05040a" stop-opacity=".3"/>'
                '<stop offset="1" stop-color="#05040a" stop-opacity="0"/>'}
outlines = []
w('<defs>')
for i, (peak, side, lit, spread, drop, count, reach) in enumerate(faces):
    outline, summit, drop = face(ridge_edge, peak, side, spread, drop, i + 1)
    outlines.append(outline)
    span = f'gradientUnits="userSpaceOnUse" x1="0" y1="{f(summit)}" x2="0" y2="{f(summit + drop)}"'
    w(f'<linearGradient id="face-{i}" {span}>{tones[lit]}</linearGradient>')
    w(f'<linearGradient id="face-fade-{i}" {span}><stop stop-color="white"/><stop offset=".5" stop-color="white" stop-opacity=".85"/>'
      '<stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>')
    w(f'<mask id="face-mask-{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
      f'<rect width="{W}" height="{H}" fill="url(#face-fade-{i})"/></mask>')
w('</defs>')
for i, outline in enumerate(outlines):
    w(path(outline, f'url(#face-{i})'))
w(path(filled(ridge_edge, WATER + 12), 'url(#sheen)', opacity='.55'))
for i, (peak, side, lit, spread, drop, count, reach) in enumerate(faces):
    w(f'<g mask="url(#face-mask-{i})">')
    out.extend(gullies(ridge_edge, peak, side, count, reach, '#06050a', .6, i + 11))
    # Snow in the couloirs catches the light only on the faces turned to the eclipse.
    out.extend(gullies(ridge_edge, peak, side, count // 2, reach, '#5a4890', .26 if lit else .1, i + 111))
    w('</g>')
w(path(filled(timber, WATER + 12), '#0c0a14'))
for d in treeline(timber, 6, 15, 0, .9):
    w(path(d, '#0c0a14'))
w(path(poly(timber, False), stroke='url(#rim)', stroke_width='.8', opacity='.12'))
w(path(poly(ridge_edge, False), stroke='url(#rim)', stroke_width='1.6', opacity='.75', stroke_linejoin='round'))
w('</g>')

w('<g id="layer-mist">')
for cx, cy, rx, ry, o in [(620, 905, 760, 60, .8), (1180, 948, 620, 44, .9), (1760, 968, 520, 40, .85),
                          (2260, 930, 560, 52, .7), (300, 960, 460, 40, .7)]:
    w(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#mist)" opacity="{o}"/>')
w('</g>')

w('<g id="layer-foothills" fill="#0b0912">')
w(path(filled(foot_left, WATER + 12), 'url(#hill)'))
w(path(filled(foot_right, WATER + 12), 'url(#hill)'))
for edge, every, height in [(foot_left, 8, 30), (foot_right, 8, 30)]:
    for d in treeline(edge, every, height, 0, .85):
        w(path(d, '#0b0912'))
w(path(poly(foot_left, False), stroke='url(#rim)', stroke_width='1', opacity='.25'))
w(path(poly(foot_right, False), stroke='url(#rim)', stroke_width='1', opacity='.3'))
w('</g>')


def mirrored(d_list, fill, opacity):
    inner = ''.join(path(d, fill) for d in d_list)
    return (f'<g clip-path="url(#below)"><g mask="url(#reflection-mask)"><g transform="translate(0 {2 * WATER}) scale(1 -1)" '
            f'opacity="{opacity}">{inner}</g></g></g>')


# The lake: the mountains upside down in it, the lane of light under the eclipse, ripples.
w('<g id="layer-lake">')
w(f'<rect y="{WATER}" width="{W}" height="{H - WATER}" fill="url(#water)"/>')
w(mirrored([filled(range_edge, WATER + 12)], '#1f1734', '.9'))
w(mirrored([filled(ridge_edge, WATER + 12)], '#0d0a17', '.95'))
w(mirrored([filled(foot_left, WATER + 12), filled(foot_right, WATER + 12)], '#09080f', '.95'))
w(f'<g clip-path="url(#below)"><ellipse cx="{SUN[0]}" cy="{WATER + 260}" rx="260" ry="420" fill="url(#lane)"/>'
  f'<ellipse cx="{SUN[0]}" cy="{WATER + 10}" rx="420" ry="40" fill="url(#lane)" opacity=".8"/></g>')
for _ in range(900):
    y = WATER + 6 + (H - WATER) * rng.random() ** 1.7
    depth = (y - WATER) / (H - WATER)
    x = rng.uniform(-20, W + 20)
    length = (8 + 60 * depth) * rng.uniform(.4, 1.4)
    lane = math.exp(-((x - SUN[0]) / (120 + 260 * depth)) ** 2)
    if rng.random() < .35 + .6 * lane:
        colour, op = '#c9b2ff', (.05 + .32 * lane) * rng.uniform(.5, 1)
    else:
        colour, op = '#04030a', .25 * rng.uniform(.4, 1)
    w(path(f'M{x:.1f} {y:.1f} l{length:.1f} 0', stroke=colour, stroke_width=f'{.8 + 1.2 * depth:.2f}',
           opacity=f'{op:.3f}', stroke_linecap='round'))
w('</g>')

# Shores across the water, with their trees and reflections.
w('<g id="layer-shores">')
for top, water in [(shore_left_top, shore_left_water), (shore_right_top, shore_right_water)]:
    trees = treeline(top, 9, 58, 0, .9)
    w(mirrored([poly(top + water)] + trees, '#0a0812', '.4').replace(f'translate(0 {2 * WATER})',
      f'translate(0 {2 * water[0][1] - 2})'))
    w(path(poly(top + water), '#08070d'))
    for d in trees:
        w(path(d, '#08070d'))
    w(path(poly(top, False), stroke='url(#rim)', stroke_width='.9', opacity='.22'))
    w(path(poly(water[::-1], False), stroke='#2a1f45', stroke_width='1.2', opacity='.5'))
w('</g>')

# The near banks, a frame of black pines and reeds along the water.
left_bank = profile([(-20, 1238), (160, 1262), (380, 1300), (580, 1340), (760, 1384), (900, 1424),
                     (980, 1468), (1030, 1540), (1056, 1610)], 51, 3, 1 / 25, step=6)
right_bank = profile([(1660, 1610), (1680, 1520), (1730, 1468), (1880, 1420), (2060, 1372), (2240, 1320),
                      (2420, 1282), (2590, 1262)], 53, 3, 1 / 25, step=6)
w('<g id="layer-headland">')
w(path(poly(left_bank + [(left_bank[-1][0], 1610), (-20, 1610)]), 'url(#bank)'))
w(path(poly(right_bank + [(2590, 1610)]), 'url(#bank)'))
w(path(poly(left_bank[:-8], False), stroke='url(#rim)', stroke_width='1.4', opacity='.32'))
w(path(poly(right_bank[8:], False), stroke='url(#rim)', stroke_width='1.4', opacity='.4'))
for bank, side in [(left_bank, 1), (right_bank, -1)]:
    for x, y in bank[::2]:
        if y > 1500:
            continue
        for _ in range(rng.randint(0, 2)):
            h = rng.uniform(10, 34)
            lean = rng.uniform(-6, 6) + side * 3
            bx = x + rng.uniform(-3, 3)
            w(path(f'M{bx:.1f} {y + 3:.1f} q{lean * .3:.1f} {-h * .6:.1f} {lean:.1f} {-h:.1f}', stroke='#06050a',
                   stroke_width=f'{rng.uniform(.9, 1.8):.1f}', stroke_linecap='round'))
for x, base, h in [(18, 1330, 560), (66, 1300, 420), (108, 1290, 300), (2470, 1330, 470), (2524, 1316, 590),
                   (2420, 1300, 300)]:
    w(path(tree(x, base, h, h * .17, rng.uniform(-.4, .4)), '#040307'))
w('</g>')

w('<g id="wordmark">')
w('<path d="M2354 150h56" stroke="#b69af7" stroke-width="2"/>')
w('<text x="2410" y="200" text-anchor="end" font-family="Inter, sans-serif" font-size="20" letter-spacing="9" fill="#c9b8e6">PENUMBRA</text>')
w('<text x="2410" y="234" text-anchor="end" font-family="Inter, sans-serif" font-size="12" letter-spacing="3" fill="#625775">AFTER THE LIGHT.</text>')
w('</g>')
w('</svg>')

target = Path(__file__).resolve().parents[1] / 'assets/wallpaper-umbra.svg'
target.write_text('\n'.join(out) + '\n')
print(f'wrote {target} ({target.stat().st_size // 1024} KiB)')
