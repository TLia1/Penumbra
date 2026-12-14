#!/usr/bin/env python3
"""Draw the pictures of Penumbra's Mrrp login screen: totality, seen across the lake from between
two peaks, in three parts that line up on one 2560×1600 canvas.

wallpaper.png  the sky, the mountains and the lake, without the eclipse
corona.png     the light around the moon and its lane on the water, as a white mask
limb.png       the hot edge of the moon's disc, as a white mask

The theme (system/etc/mrrp/themes/penumbra/theme.slint) tints the masks, so the light can brighten
while you type and turn rose when a password is refused. It draws the moon itself, at SUN with
radius R: change those in both places. Needs rsvg-convert and Pillow.

--keep-svg FILE also writes the landscape's SVG, to look at on its own.
"""
import argparse
import io
import math
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops, ImageFilter, ImageMath

sys.dont_write_bytecode = True
from landscape import f, face, fbm, filled, path, poly, profile, gullies, rng, tree, treeline  # noqa: E402

W, H = 2560, 1600
WATER = 1000
SUN = (1280, 500)
R = 195
PEAKS = (500, 2030)
REACH = 745             # How far from the centre the corona still has any light.

THEME = Path(__file__).resolve().parents[1] / 'system/etc/mrrp/themes/penumbra'


# ── The corona ──────────────────────────────────────────────────────────────

# Long equatorial streamers, short polar plumes: angle (0 is up, clockwise), width in degrees and
# how far the light reaches, as a share of the moon's radius.
STREAMERS = [(74, 13, .95), (101, 10, .62), (254, 13, .9), (281, 10, .58), (50, 9, .42), (128, 9, .36),
             (228, 9, .36), (306, 9, .42), (14, 8, .26), (166, 8, .24), (196, 8, .22), (344, 8, .26)]


def around(a, b):
    """The angle between two directions, in degrees."""
    return abs((a - b + 180) % 360 - 180)


def light_by_angle(steps=2880):
    """For each direction: how far the light reaches, and how bright its threads are."""
    broad, fine = fbm(301, 3), fbm(302, 4)
    reach, threads = [], []
    for i in range(steps):
        angle = 360 * i / steps
        # Blended over the last degrees, so the noise meets itself at the top.
        t = max(0, (angle - 330) / 30)
        wave = (1 - t) * broad(angle / 9) + t * broad((angle - 360) / 9 + 1024)
        hair = (1 - t) * fine(angle / 1.5) + t * fine((angle - 360) / 1.5 + 1024)
        lobes = sum(length * math.exp(-(around(angle, at) / width) ** 2) for at, width, length in STREAMERS)
        reach.append(.2 + .06 * wave + .62 * lobes)
        threads.append(hair)
    return reach, threads


def corona():
    """The corona and the moon's bright edge, as two masks around the middle of a square."""
    side = 2 * REACH
    reach, threads = light_by_angle()
    steps = len(reach)
    glow, limb = bytearray(side * side), bytearray(side * side)
    dither = rng.random
    for y in range(side):
        dy = y + .5 - REACH
        for x in range(side):
            dx = x + .5 - REACH
            r = math.hypot(dx, dy) / R
            if r > REACH / R or r < .9:
                continue
            at = (math.degrees(math.atan2(dx, -dy)) % 360) / 360 * steps
            i = int(at) % steps
            part = at - int(at)
            j = (i + 1) % steps
            far = reach[i] + (reach[j] - reach[i]) * part
            hair = threads[i] + (threads[j] - threads[i]) * part
            # Below the moon's edge there is light too: its disc lies on top, and may move aside.
            out = max(0, r - 1)
            edge = 1 - max(0, r * R - REACH * .4) / (REACH * .6)
            streamers = math.exp(-out / far) * (1 + .42 * hair * min(1, out * 2.2))
            halo = .33 * math.exp(-out / .95)
            value = (.74 * streamers + halo) * max(0, edge) ** 1.5
            glow[y * side + x] = max(0, min(255, int(value * 255 + dither())))
            hot = math.exp(-out / .035) * .95 + .32 * math.exp(-out / .13)
            limb[y * side + x] = max(0, min(255, int(hot * 255 * max(0, edge) + dither())))
    return [Image.frombytes('L', (side, side), bytes(part)) for part in (glow, limb)]


def lane():
    """The corona's light on the water: a column under it, broken up by ripples."""
    glow = bytearray(W * H)
    for y in range(WATER, H):
        column = math.exp(-((y - WATER - 170) / 250) ** 2)
        bank = math.exp(-(y - WATER) / 16)
        for x in range(W):
            dx = x + .5 - SUN[0]
            value = 72 * column * math.exp(-(dx / 235) ** 2) + 44 * bank * math.exp(-(dx / 330) ** 2)
            if value > .05:
                glow[y * W + x] = int(value + rng.random())
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           f'<defs><clipPath id="below"><rect y="{WATER}" width="{W}" height="{H - WATER}"/></clipPath></defs>',
           f'<rect width="{W}" height="{H}"/><g clip-path="url(#below)">']
    for _ in range(760):
        depth = rng.random() ** 1.5
        y = WATER + 5 + (H - WATER) * depth
        spread = 130 + 330 * depth
        x = rng.gauss(SUN[0], spread * .62)
        length = (10 + 74 * depth) * rng.uniform(.4, 1.4)
        near = math.exp(-((x - SUN[0]) / spread) ** 2)
        svg.append(path(f'M{x - length / 2:.1f} {y:.1f} l{length:.1f} 0', stroke='white', stroke_width=f'{.9 + 1.5 * depth:.2f}',
                        opacity=f'{(.05 + .5 * near) * rng.uniform(.35, 1) * (1 - .55 * depth):.3f}', stroke_linecap='round'))
    svg.append('</g></svg>')
    return ImageChops.screen(Image.frombytes('L', (W, H), bytes(glow)), render('\n'.join(svg)).convert('L'))


# ── The landscape ───────────────────────────────────────────────────────────

def landscape():
    out = []
    w = out.append

    # Far range: low and hazy, across the valley mouth where the light comes through.
    range_edge = profile([(-20, 760), (300, 720), (640, 742), (820, 790), (960, 812), (1070, 786), (1160, 814),
                          (1290, 852), (1410, 820), (1520, 780), (1620, 806), (1780, 776), (2100, 730), (2590, 748)],
                         12, 15, 1 / 34, peaks=[1070, 1520])
    # Main ridge: a summit on either side, and the valley between them under the eclipse.
    ridge_edge = profile([(-20, 720), (90, 668), (210, 612), (330, 548), (430, 486), (500, 436), (566, 492),
                          (640, 560), (726, 640), (820, 716), (930, 790), (1050, 850), (1180, 894), (1300, 912),
                          (1420, 898), (1530, 858), (1640, 796), (1740, 720), (1830, 648), (1930, 566), (2030, 494),
                          (2100, 548), (2190, 596), (2300, 640), (2430, 690), (2590, 716)],
                         24, 9, 1 / 48, peaks=PEAKS)
    timber = profile([(-20, 800), (260, 792), (560, 806), (820, 846), (1040, 900), (1260, 936), (1480, 916),
                      (1720, 860), (1980, 812), (2300, 792), (2590, 786)], 30, 11, 1 / 45)
    foot_left = profile([(-20, 858), (220, 872), (460, 896), (700, 928), (900, 962), (1060, 988), (1180, 1004)], 33, 7, 1 / 40)
    foot_right = profile([(1420, 1004), (1560, 984), (1760, 952), (1990, 918), (2260, 886), (2590, 866)], 38, 7, 1 / 40)

    w(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs>')
    w('<linearGradient id="far" x2="0" y2="1"><stop stop-color="#33244f"/><stop offset=".6" stop-color="#221838"/><stop offset="1" stop-color="#181128"/></linearGradient>')
    w('<linearGradient id="ridge" x2="0" y2="1"><stop stop-color="#15101f"/><stop offset=".5" stop-color="#0f0c19"/><stop offset="1" stop-color="#0c0a14"/></linearGradient>')
    w('<linearGradient id="hill" x2="0" y2="1"><stop stop-color="#0c0a14"/><stop offset="1" stop-color="#08070e"/></linearGradient>')
    w('<linearGradient id="bank" x2="0" y2="1"><stop stop-color="#0a0812"/><stop offset="1" stop-color="#040307"/></linearGradient>')
    w('<radialGradient id="mist"><stop stop-color="#6a49bd" stop-opacity=".55"/><stop offset=".5" stop-color="#4f3285" stop-opacity=".22"/>'
      '<stop offset="1" stop-color="#3b2563" stop-opacity="0"/></radialGradient>')
    # What the eclipse lights: the rims and the faces turned to it.
    w(f'<radialGradient id="rim" gradientUnits="userSpaceOnUse" cx="{SUN[0]}" cy="{SUN[1]}" r="1350">'
      '<stop stop-color="#f1e8ff"/><stop offset=".3" stop-color="#cbb0ff" stop-opacity=".85"/>'
      '<stop offset=".62" stop-color="#9b6fe6" stop-opacity=".4"/><stop offset="1" stop-color="#6d28d9" stop-opacity=".08"/></radialGradient>')
    w(f'<radialGradient id="sheen" gradientUnits="userSpaceOnUse" cx="{SUN[0]}" cy="{SUN[1]}" r="1050">'
      '<stop stop-color="#513b86" stop-opacity=".9"/><stop offset=".5" stop-color="#2c2050" stop-opacity=".5"/>'
      '<stop offset="1" stop-color="#1a1330" stop-opacity="0"/></radialGradient>')
    w('<linearGradient id="water" x2="0" y2="1"><stop stop-color="#2a1c4a"/><stop offset=".09" stop-color="#1e1538"/>'
      '<stop offset=".38" stop-color="#130e24"/><stop offset=".75" stop-color="#0b0915"/><stop offset="1" stop-color="#06050a"/></linearGradient>')
    w(f'<linearGradient id="reflection-fade" x2="0" y2="1"><stop stop-color="white" stop-opacity=".6"/><stop offset=".55" stop-color="white" stop-opacity=".14"/>'
      '<stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>')
    w(f'<mask id="reflection-mask" maskUnits="userSpaceOnUse" x="0" y="{WATER}" width="{W}" height="{H - WATER}">'
      f'<rect y="{WATER}" width="{W}" height="{H - WATER}" fill="url(#reflection-fade)"/></mask>')
    w(f'<clipPath id="below"><rect y="{WATER}" width="{W}" height="{H - WATER}"/></clipPath></defs>')

    # The sky comes from sky(); these are the stars in it, none where the corona is.
    w('<g fill="#ddd0f5">')
    for _ in range(210):
        x, y = rng.uniform(8, W - 8), 700 * rng.random() ** 1.2 + 8
        near = math.hypot(x - SUN[0], y - SUN[1])
        if near < R * 1.9:
            continue
        fade = (1 - y / 800) ** .6 * min(1, (near - R * 1.9) / 260)
        w(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(.6, 2):.2f}" opacity="{max(.04, rng.uniform(.18, .8) * fade):.2f}"/>')
    w('</g>')
    # Thin cloud, lit where it crosses the glow.
    for cx, cy, span, lit in [(620, 250, 520, .07), (1010, 690, 560, .11), (1640, 660, 620, .12), (1990, 300, 560, .07),
                              (300, 400, 420, .05), (2320, 430, 420, .05), (1380, 744, 520, .12)]:
        for k in range(3):
            s = span * (1 - .18 * k)
            x0, y0 = cx - s / 2 + k * span * .06, cy + k * 4
            w(path(f'M{f(x0)} {f(y0)} q{f(s * .35)} {f(-7 + k * 2)} {f(s * .6)} {f(-3.5 + k)} t{f(s * .4)} 1 '
                   f'q{f(-s * .45)} {f(-1.6)} {f(-s)} {f(2.4)} Z', fill='#b59bea', opacity=f'{lit * (1 - .2 * k):.3f}'))

    w(path(filled(range_edge, WATER + 12), 'url(#far)'))
    w(path(poly(range_edge, False), stroke='url(#rim)', stroke_width='1.3', opacity='.5'))

    w(path(filled(ridge_edge, WATER + 12), 'url(#ridge)'))
    faces = [(PEAKS[0], 1, True, 250, 400, 24, 280), (PEAKS[0], -1, False, 250, 320, 20, 220),
             (PEAKS[1], -1, True, 250, 380, 24, 280), (PEAKS[1], 1, False, 230, 220, 16, 200)]
    tones = {True: '<stop stop-color="#453370" stop-opacity=".95"/><stop offset=".5" stop-color="#2b2048" stop-opacity=".5"/>'
                   '<stop offset="1" stop-color="#1a1429" stop-opacity="0"/>',
             False: '<stop stop-color="#040307" stop-opacity=".75"/><stop offset=".6" stop-color="#05040a" stop-opacity=".35"/>'
                    '<stop offset="1" stop-color="#05040a" stop-opacity="0"/>'}
    outlines = []
    w('<defs>')
    for i, (peak, side, lit, spread, drop, count, reach) in enumerate(faces):
        outline, summit, drop = face(ridge_edge, PEAKS, WATER, peak, side, spread, drop, i + 1)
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
    w(path(filled(ridge_edge, WATER + 12), 'url(#sheen)', opacity='.5'))
    for i, (peak, side, lit, spread, drop, count, reach) in enumerate(faces):
        w(f'<g mask="url(#face-mask-{i})">')
        out.extend(gullies(ridge_edge, peak, side, count, reach, '#07060c', .6, i + 21))
        out.extend(gullies(ridge_edge, peak, side, count // 2, reach, '#8a70c8', .3 if lit else .1, i + 121))
        w('</g>')
    w(path(poly(ridge_edge, False), stroke='url(#rim)', stroke_width='2', opacity='.9', stroke_linejoin='round'))

    for cx, cy, rx, ry, o in [(1280, 922, 640, 52, 1), (760, 890, 560, 46, .6), (1840, 886, 560, 46, .6)]:
        w(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#mist)" opacity="{o}"/>')
    w(path(filled(timber, WATER + 12), '#0d0b16'))
    for d in treeline(timber, 6, 16, 0, .9):
        w(path(d, '#0d0b16'))
    w(path(poly(timber, False), stroke='url(#rim)', stroke_width='.9', opacity='.2'))
    for cx, cy, rx, ry, o in [(1290, 972, 700, 36, 1), (560, 930, 620, 46, .75), (2060, 922, 620, 46, .75)]:
        w(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#mist)" opacity="{o}"/>')
    for edge in (foot_left, foot_right):
        w(path(filled(edge, WATER + 12), 'url(#hill)'))
        for d in treeline(edge, 8, 32, 0, .86):
            w(path(d, '#0b0912'))
        w(path(poly(edge, False), stroke='url(#rim)', stroke_width='1', opacity='.35'))

    # The lake: the mountains upside down in it, and ripples. The lane of light is the corona's.
    w(f'<rect y="{WATER}" width="{W}" height="{H - WATER}" fill="url(#water)"/>')
    for edges, fill, opacity in [((range_edge,), '#281c45', '.9'), ((ridge_edge,), '#0f0b1b', '.9'), ((foot_left, foot_right), '#09080f', '.95')]:
        inner = ''.join(path(filled(edge, WATER + 12), fill) for edge in edges)
        w(f'<g clip-path="url(#below)"><g mask="url(#reflection-mask)"><g transform="translate(0 {2 * WATER}) scale(1 -1)" '
          f'opacity="{opacity}">{inner}</g></g></g>')
    for _ in range(760):
        y = WATER + 6 + (H - WATER) * rng.random() ** 1.7
        depth = (y - WATER) / (H - WATER)
        length = (8 + 60 * depth) * rng.uniform(.4, 1.4)
        light = rng.random() < .4
        w(path(f'M{rng.uniform(-20, W + 20):.1f} {y:.1f} l{length:.1f} 0', stroke='#c9b2ff' if light else '#04030a',
               stroke_width=f'{.8 + 1.2 * depth:.2f}', opacity=f'{(.07 if light else .25) * rng.uniform(.4, 1):.3f}', stroke_linecap='round'))

    # The near banks and their pines frame the water, and leave its middle to the password.
    left_bank = profile([(-20, 1236), (140, 1266), (330, 1318), (500, 1372), (640, 1432), (740, 1500), (800, 1610)], 52, 3, 1 / 25, step=6)
    right_bank = profile([(1780, 1610), (1840, 1506), (1940, 1438), (2090, 1374), (2260, 1318), (2430, 1270), (2590, 1240)], 54, 3, 1 / 25, step=6)
    w(path(poly(left_bank + [(left_bank[-1][0], 1610), (-20, 1610)]), 'url(#bank)'))
    w(path(poly(right_bank + [(2590, 1610)]), 'url(#bank)'))
    w(path(poly(left_bank[:-8], False), stroke='url(#rim)', stroke_width='1.5', opacity='.4'))
    w(path(poly(right_bank[8:], False), stroke='url(#rim)', stroke_width='1.5', opacity='.4'))
    for bank, side in [(left_bank, 1), (right_bank, -1)]:
        for x, y in bank[::2]:
            if y > 1480:
                continue
            for _ in range(rng.randint(0, 2)):
                h, lean = rng.uniform(10, 32), rng.uniform(-6, 6) + side * 3
                w(path(f'M{x:.1f} {y + 3:.1f} q{lean * .3:.1f} {-h * .6:.1f} {lean:.1f} {-h:.1f}', stroke='#06050a',
                       stroke_width=f'{rng.uniform(.9, 1.8):.1f}', stroke_linecap='round'))
    for x, base, h in [(24, 1340, 620), (84, 1310, 470), (146, 1300, 320), (206, 1306, 220),
                       (2372, 1310, 240), (2424, 1306, 350), (2482, 1320, 500), (2540, 1340, 640)]:
        w(path(tree(x, base, h, h * .17, rng.uniform(-.4, .4)), '#040307'))
    w('</svg>')
    return '\n'.join(out)


def sky():
    """The sky, in floating point and dithered: such dark gradients show bands otherwise."""
    down = Image.new('F', (1, H))
    stops = [(0, (4, 3, 8)), (.2, (8, 6, 14)), (.36, (15, 11, 27)), (.48, (30, 20, 52)), (.57, (56, 34, 88)), (.63, (84, 48, 112)), (1, (30, 20, 50))]
    glow = Image.new('F', (W // 8, H // 8))
    # Light from outside the shadow all along the horizon, and the corona's own above the valley.
    values = []
    for y in range(H // 8):
        for x in range(W // 8):
            dx, dy = x * 8 + 4 - SUN[0], y * 8 + 4
            air = math.exp(-((dx / 900) ** 2 + ((dy - SUN[1] - 60) / 520) ** 2))
            valley = math.exp(-((dx / 620) ** 2 + ((dy - 900) / 210) ** 2))
            values.append(air * 34 + valley * 62)
    glow.putdata(values)
    glow = glow.resize((W, H), Image.Resampling.BICUBIC)
    channels = []
    for channel, tint in enumerate((.82, .5, 1.25)):
        values = []
        for y in range(H):
            t = y / H
            for (a, low), (b, high) in zip(stops, stops[1:]):
                if a <= t <= b:
                    k = (t - a) / (b - a)
                    values.append(low[channel] + (high[channel] - low[channel]) * k)
                    break
        down.putdata(values)
        noise = Image.effect_noise((W, H), 58).convert('F')   # About half a step either way.
        channels.append(ImageMath.lambda_eval(
            lambda part: part['convert'](part['sky'] + part['glow'] * tint + part['noise'] / 128 - .5, 'L'),
            sky=down.resize((W, H)), glow=glow, noise=noise))
    return Image.merge('RGB', channels)


# ── Output ──────────────────────────────────────────────────────────────────

def render(svg):
    png = subprocess.run(['rsvg-convert', '--unlimited'], input=svg.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png))


def mask(image):
    """White, as opaque as the picture is bright."""
    white = Image.new('LA', image.size, 255)
    white.putalpha(image)
    return white


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--keep-svg', type=Path, metavar='FILE')
    parser.add_argument('--out', type=Path, default=THEME, metavar='FOLDER')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    svg = landscape()
    if args.keep_svg:
        args.keep_svg.write_text(svg)
    picture = sky()
    picture.paste(land := render(svg), mask=land.getchannel('A'))
    picture.save(args.out / 'wallpaper.png', optimize=True)

    glow, limb = corona()
    corner = (SUN[0] - REACH, SUN[1] - REACH)
    full = Image.new('L', (W, H))
    full.paste(glow, corner)
    # The mountains stand in front of the light: whatever the landscape covers hides it.
    covered = land.getchannel('A').filter(ImageFilter.GaussianBlur(.6))
    full = ImageChops.multiply(full, ImageChops.invert(covered))
    full = ImageChops.lighter(full, lane())
    mask(full).save(args.out / 'corona.png', optimize=True)
    edge = Image.new('L', (W, H))
    edge.paste(limb, corner)
    mask(edge).save(args.out / 'limb.png', optimize=True)
    for name in ('wallpaper', 'corona', 'limb'):
        file = args.out / f'{name}.png'
        print(f'wrote {file} ({file.stat().st_size // 1024} KiB)')


if __name__ == '__main__':
    main()
