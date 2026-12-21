#!/usr/bin/env python3
"""Draw the pictures of Penumbra's boot splash for Mlem, and Catnip's last frame before it.

boot/catnip/handoff.png, handoff@2x.png
    The ringed planet in its halo, opaque on the backdrop colour. Catnip leaves it in the middle
    of the screen when it starts the kernel (display.handoff = "image"), and Mlem takes the same
    frame over, pixel for pixel. Its edges are exactly BACKDROP, so no box shows round it.
boot/mlem/planet.png
    The same picture with transparency, for when the screen held something else: the firmware's
    logo, or nothing. Mlem scales it for each screen ([images] in theme.toml).
boot/mlem/wordmark.png, lock.png
    The name under the planet, and the lock over a passphrase.

The theme (boot/mlem/theme.slint) draws everything that moves over the planet: the moonlet and its
orbit, the ring's light and the prompt. It finds the planet by the numbers below: change them in
both places. Needs rsvg-convert, Pillow and the Inter font.
"""
import argparse
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageMath

ROOT = Path(__file__).resolve().parents[1]
CATNIP, MLEM = ROOT / 'boot/catnip', ROOT / 'boot/mlem'

# The 1x picture and the planet in it, in its pixels. theme.slint has the same numbers.
W, H = 512, 384
R = 62                      # the planet's radius
RING = (2.2, .48)           # the ring's radii, as multiples of R: the wallpaper's planet
TILT = -17                  # the ring's plane, in degrees
LIGHT = (.62, -.78)         # towards the sun: up and to the right
BACKDROP = (7, 7, 11)       # #07070b, Penumbra's shade; Catnip's [handoff] colour and Mlem's backdrop


def render(svg, size=None):
    """An SVG as an RGBA picture."""
    data = subprocess.run(['rsvg-convert'], input=svg.encode(), capture_output=True, check=True).stdout
    from io import BytesIO
    image = Image.open(BytesIO(data)).convert('RGBA')
    return image if size is None or image.size == size else image.resize(size, Image.LANCZOS)


def svg(width, height, body, defs='', scale=1):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width * scale}" height="{height * scale}" '
            f'viewBox="0 0 {width} {height}"><defs>{defs}</defs>{body}</svg>')


# ── The halo ──────────────────────────────────────────────────────────────────

def smoothstep(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def gauss(dx, dy, sx, sy):
    return math.exp(-.5 * ((dx / sx) ** 2 + (dy / sy) ** 2))


def halo(x, y):
    """The light added to the backdrop at a point of the 1x picture, as floating-point sRGB,
    and how much of it may be dithered."""
    dx, dy = x - W / 2, y - H / 2
    d = math.hypot(dx, dy)
    r = g = b = 0.0
    if d > 1:
        # The planet's glow, brighter on its lit side, as on the wallpaper.
        lit = .55 + .45 * (dx / d * LIGHT[0] + dy / d * LIGHT[1])
        out = max(0, d - R)
        k = .2 * lit * math.exp(-out / (R * .45)) + .05 * math.exp(-out / (R * 1.6))
        r, g, b = r + 139 * k, g + 82 * k, b + 217 * k
    # Haze along the ring's plane.
    t = math.radians(TILT)
    u, v = dx * math.cos(t) + dy * math.sin(t), -dx * math.sin(t) + dy * math.cos(t)
    k = .055 * gauss(u, v, R * 2.3, R * .55)
    r, g, b = r + 110 * k, g + 44 * k, b + 185 * k
    # Gone before every edge, so the picture meets the backdrop without a seam.
    window = 1 - smoothstep(.5, .96, math.hypot(dx / (W / 2), dy / (H / 2)))
    return (r * window, g * window, b * window), min(1, window * 4)


def halo_layers(scale):
    """The halo as four floating-point layers of the picture at `scale`: red, green, blue and
    how much noise each pixel may take. Computed at a quarter of the size and enlarged:
    the light has no edge that would show it."""
    w, h = W * scale // 4, H * scale // 4
    values = ([], [], [], [])
    for j in range(h):
        for i in range(w):
            (r, g, b), dither = halo((i + .5) * W / w, (j + .5) * H / h)
            for layer, value in zip(values, (r, g, b, dither)):
                layer.append(value)
    layers = []
    for data in values:
        layer = Image.new('F', (w, h))
        layer.putdata(data)
        layers.append(layer.resize((W * scale, H * scale), Image.BICUBIC))
    return layers


# ── The planet ────────────────────────────────────────────────────────────────

def planet_svg(scale):
    cx, cy = W / 2, H / 2
    rx, ry = R * RING[0], R * RING[1]

    def ring(front):
        # The whole ring goes behind the planet, then its near half again in front.
        clip = ' clip-path="url(#near)"' if front else ''
        return (f'<g transform="translate({cx} {cy}) rotate({TILT})"{clip}>'
                f'<ellipse rx="{rx}" ry="{ry}" fill="none" stroke="#a66ce9" stroke-width="6" opacity=".45" filter="url(#ringglow)"/>'
                f'<ellipse rx="{rx * .93:.2f}" ry="{ry * .93:.2f}" fill="none" stroke="url(#ring)" stroke-width="7" opacity=".13"/>'
                f'<ellipse rx="{rx * .855:.2f}" ry="{ry * .855:.2f}" fill="none" stroke="url(#ring)" stroke-width=".9" opacity=".35"/>'
                f'<ellipse rx="{rx}" ry="{ry}" fill="none" stroke="url(#ring)" stroke-width="2"/>'
                f'<ellipse rx="{rx * 1.045:.2f}" ry="{ry * 1.045:.2f}" fill="none" stroke="url(#ring)" stroke-width=".8" opacity=".45"/></g>')

    # Cloud bands across the disc, along the ring's plane.
    bands = ''.join(f'<rect x="{-R * 1.2:.1f}" y="{R * y:.1f}" width="{R * 2.4:.1f}" height="{R * h:.1f}" fill="{c}" opacity="{o}"/>'
                    for y, h, c, o in ((-.62, .1, '#b28cf0', .08), (-.36, .16, '#000', .18), (-.12, .06, '#c7a6ff', .07),
                                       (.1, .2, '#000', .14), (.38, .08, '#9a74e0', .06), (.56, .14, '#000', .16)))
    body = (ring(False)
            + f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#body)"/>'
            + f'<g clip-path="url(#disc)"><g transform="translate({cx} {cy}) rotate({TILT})">'
            + f'<g filter="url(#bandblur)">{bands}</g>'
            # The ring's shadow, just under its near half.
            + f'<ellipse cy="{R * .07:.1f}" rx="{rx * .98:.1f}" ry="{ry * .98:.1f}" fill="none" stroke="#040307" '
              'stroke-width="6" opacity=".5" clip-path="url(#near)"/></g>'
            + f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#night)"/></g>'
            # The lit limb, and the thin atmosphere over it.
            + f'<circle cx="{cx}" cy="{cy}" r="{R - .6}" fill="none" stroke="url(#limb)" stroke-width="1.6"/>'
            + f'<circle cx="{cx}" cy="{cy}" r="{R + 1.2}" fill="none" stroke="url(#limb)" stroke-width="4" opacity=".35" filter="url(#ringglow)"/>'
            + ring(True))
    defs = (f'<clipPath id="disc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
            f'<clipPath id="near"><rect x="{-rx * 1.3:.1f}" y="0" width="{rx * 2.6:.1f}" height="{ry * 2:.1f}"/></clipPath>'
            f'<linearGradient id="ring" gradientUnits="userSpaceOnUse" x1="{-rx:.1f}" y1="0" x2="{rx:.1f}" y2="0">'
            '<stop stop-color="#3a1f5e"/><stop offset=".35" stop-color="#7c3cc7"/><stop offset=".72" stop-color="#e6d2ff"/>'
            '<stop offset=".88" stop-color="#b68af0"/><stop offset="1" stop-color="#5a3192"/></linearGradient>'
            '<radialGradient id="body" cx=".72" cy=".2" r=".95"><stop stop-color="#5a3484"/><stop offset=".28" stop-color="#2a1844"/>'
            '<stop offset=".62" stop-color="#110c1c"/><stop offset="1" stop-color="#08070d"/></radialGradient>'
            '<radialGradient id="night" cx=".18" cy=".86" r=".9"><stop stop-color="#040307" stop-opacity=".85"/>'
            '<stop offset=".55" stop-color="#040307" stop-opacity=".35"/><stop offset="1" stop-color="#040307" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="limb" x1=".1" y1=".95" x2=".85" y2=".05"><stop stop-color="#7c3cc7" stop-opacity="0"/>'
            '<stop offset=".55" stop-color="#9b6ae0" stop-opacity=".25"/><stop offset="1" stop-color="#f0e4ff" stop-opacity=".95"/></linearGradient>'
            '<filter id="ringglow" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="3.4"/></filter>'
            '<filter id="bandblur" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="2"/></filter>')
    return svg(W, H, body, defs, scale)


def compose(scale):
    """(opaque RGB on the backdrop, the same with transparency instead) at `scale`."""
    size = (W * scale, H * scale)
    light = halo_layers(scale)
    shapes = render(planet_svg(scale), size)
    *colour, alpha = (band.convert('F') for band in shapes.split())
    noise = Image.effect_noise(size, 32)

    # Opaque: the backdrop, its light, the planet over both; then about two thirds of a level of
    # noise before rounding, but none where the halo has ended. effect_noise draws from the C
    # library's unseeded rand(), so rebuilding gives the same files.
    opaque = [ImageMath.lambda_eval(
        lambda e: e['convert']((e['bg'] + e['l']) * (1 - e['a'] / 255) + e['c'] * e['a'] / 255
                               + (e['n'] - 128) / 48 * e['d'] + .5, 'L'),
        bg=bg, l=l, c=c, a=alpha, n=noise, d=light[3]) for bg, l, c in zip(BACKDROP, light[:3], colour)]

    # Transparent: the light becomes a colour and an alpha that give the same over the backdrop,
    # and the planet goes over it.
    def light_alpha(e):
        return e['max'](e['max'](e['r'] / (255 - BACKDROP[0]), e['g'] / (255 - BACKDROP[1])), e['b'] / (255 - BACKDROP[2]))
    la = ImageMath.lambda_eval(lambda e: e['min'](light_alpha(e), 1.0), r=light[0], g=light[1], b=light[2])
    out_alpha = ImageMath.lambda_eval(lambda e: e['a'] / 255 + e['la'] * (1 - e['a'] / 255), a=alpha, la=la)
    clear = []
    for bg, l, c in zip(BACKDROP, light[:3], colour):
        # Where the light has alpha la, its colour is bg + l / la.
        clear.append(ImageMath.lambda_eval(
            lambda e: e['convert']((e['c'] * e['a'] / 255
                                    + (e['bg'] * e['la'] + e['l']) * (1 - e['a'] / 255))
                                   / e['max'](e['oa'], 1e-6) + (e['n'] - 128) / 64 * e['d'] + .5, 'L'),
            c=c, a=alpha, bg=bg, la=la, l=l, oa=out_alpha, n=noise, d=light[3]))
    clear.append(ImageMath.lambda_eval(lambda e: e['convert'](e['oa'] * 255 + .5, 'L'), oa=out_alpha))
    return Image.merge('RGB', opaque), Image.merge('RGBA', clear)


# ── Small pictures ────────────────────────────────────────────────────────────

def wordmark(scale):
    # As Plymouth's watermark. Letter spacing trails the last glyph too: shift by half of it.
    width, size, spacing = 360, 15, 7
    mid = width / 2
    body = (f'<path d="M{mid - 22} 2h44" stroke="#ad83e2" stroke-width="2"/>'
            f'<text x="{mid + spacing / 2}" y="{14 + size * 1.6}" text-anchor="middle" font-family="Inter" font-size="{size}" '
            f'letter-spacing="{spacing}" fill="#b8a4cf">PENUMBRA</text>'
            f'<text x="{mid + 1.25}" y="{14 + size * 1.6 + 22}" text-anchor="middle" font-family="Inter" font-size="{size * .6:.1f}" '
            f'letter-spacing="2.5" fill="#635570">A QUIETER ORBIT.</text>')
    return render(svg(width, 72, body, scale=scale))


def lock(scale):
    body = ('<path d="M9 12.5V9a5 5 0 0 1 10 0v3.5" fill="none" stroke="#b69af7" stroke-width="2.2" stroke-linecap="round"/>'
            '<rect x="5.5" y="12" width="17" height="13" rx="3.4" fill="#b69af7"/><circle cx="14" cy="17.6" r="1.8" fill="#100d18"/>'
            '<path d="M14 18.6v2.8" stroke="#100d18" stroke-width="1.6" stroke-linecap="round"/>')
    return render(svg(28, 28, body, scale=scale))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.parse_args()
    MLEM.mkdir(parents=True, exist_ok=True)
    opaque, _ = compose(1)
    opaque.save(CATNIP / 'handoff.png', optimize=True)
    opaque, clear = compose(2)
    opaque.save(CATNIP / 'handoff@2x.png', optimize=True)
    # Mlem makes it the size of each screen from the larger one.
    clear.save(MLEM / 'planet.png', optimize=True)
    wordmark(3).save(MLEM / 'wordmark.png', optimize=True)
    lock(3).save(MLEM / 'lock.png', optimize=True)
    # The edges must be the backdrop exactly, or Catnip's frame shows a box round the picture.
    for name in ('handoff.png', 'handoff@2x.png'):
        picture = Image.open(CATNIP / name)
        w, h = picture.size
        edge = {picture.getpixel((x, y)) for x in range(w) for y in (0, h - 1)}
        edge |= {picture.getpixel((x, y)) for y in range(h) for x in (0, w - 1)}
        if edge != {BACKDROP}:
            raise SystemExit(f'{name}: its edge is not the backdrop: {sorted(edge)[:4]}')


if __name__ == '__main__':
    main()
