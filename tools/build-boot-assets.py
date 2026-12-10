#!/usr/bin/env python3
"""Build original boot artwork from Penumbra's wallpaper and palette.
Needs Pillow, rsvg-convert (librsvg) and the Inter font, as the wallpapers do."""
from pathlib import Path
from PIL import Image, ImageMath
import math
import random
import subprocess

root = Path(__file__).resolve().parents[1]
grub, ply, limine, refind = root / 'boot/grub', root / 'boot/plymouth', root / 'boot/limine', root / 'boot/refind'
catnip = root / 'boot/catnip'
for directory in (grub / 'icons', limine, refind / 'icons', catnip / 'icons'):
    directory.mkdir(parents=True, exist_ok=True)


def render(svg, path):
    subprocess.run(['rsvg-convert', '-o', str(path)], input=svg.encode(), check=True)


def svg(width, height, body, defs=''):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}"><defs>{defs}</defs>{body}</svg>')


# The wallpaper's sky, rim light and planet shading, reused by every scene below.
RIM = ('<stop stop-color="#2b1547"/><stop offset=".37" stop-color="#7c3cc7"/>'
       '<stop offset=".65" stop-color="#dabaff"/><stop offset=".8" stop-color="#8651c0"/>'
       '<stop offset="1" stop-color="#1d102a"/>')
PLANET = ('<radialGradient id="planet" cx="74%" cy="26%" r="75%"><stop stop-color="#41245c"/>'
          '<stop offset=".3" stop-color="#1b102b"/><stop offset=".75" stop-color="#08080e"/>'
          '<stop offset="1" stop-color="#08070c"/></radialGradient>')
EDGE = '#07070b'


def sky(cx, cy):
    # Fades to EDGE before every border, so a centred image meets the backdrop seamlessly.
    return (f'<radialGradient id="sky" cx="{cx}" cy="{cy}" r=".5" fx="{cx}" fy="{cy}">'
            '<stop stop-color="#1d0f2d"/><stop offset=".45" stop-color="#0f0a17"/>'
            f'<stop offset=".92" stop-color="{EDGE}"/></radialGradient>')


def stars(points):
    return ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#c8a2ef" opacity="{o}"/>' for x, y, r, o in points)


def planet(cx, cy, r, rx, ry, tilt, glow=1.0, ring_width=None, behind='', before=''):
    """Planet with a tilted ring; `behind` is drawn between the far half of the ring and the
    planet, `before` over everything."""
    rw = ring_width or max(2, r / 40)
    back = f'M {-rx} 0 A {rx} {ry} 0 0 1 {rx} 0'
    front = f'M {rx} 0 A {rx} {ry} 0 0 1 {-rx} 0'
    def ring(path):
        return (f'<g transform="translate({cx} {cy}) rotate({tilt})">'
                f'<path d="{path}" fill="none" stroke="#a66ce9" stroke-width="{rw * 3}" filter="url(#ringglow)" opacity="{.5 * glow}"/>'
                f'<path d="{path}" fill="none" stroke="url(#rim)" stroke-width="{rw}" stroke-linecap="round"/>'
                f'<path d="{path}" fill="none" stroke="url(#rim)" stroke-width="{rw / 4}" opacity=".4" transform="scale({1 + 11 / 615} {1 + 11 / 188})"/>'
                '</g>')
    return (ring(back) + behind
            + f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#planet)" stroke="#362047" stroke-width="1"/>'
            # Atmosphere: a thin violet limb, brightest towards the light.
            + f'<circle cx="{cx}" cy="{cy}" r="{r - 0.5}" fill="none" stroke="url(#limb)" stroke-width="{max(1, r / 50)}"/>'
            + ring(front) + before)


def planet_defs(rx, ry, glow_blur):
    return (f'<linearGradient id="rim" gradientUnits="userSpaceOnUse" x1="{-rx}" y1="{ry}" x2="{rx}" y2="{-ry}">{RIM}</linearGradient>'
            '<linearGradient id="limb" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#7c3cc7" stop-opacity="0"/>'
            '<stop offset=".7" stop-color="#9b6ae0" stop-opacity=".18"/><stop offset="1" stop-color="#dabaff" stop-opacity=".4"/></linearGradient>'
            f'{PLANET}<filter id="ringglow" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="{glow_blur}"/></filter>'
            f'<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{glow_blur * 6}"/></filter>')


# ── Minimal OS & Utility Glyphs (24x24 viewBox) ──────────────────────────────
def icon_power(color='#f3eaff'):
    return (f'<path d="M12 3.5v7.5" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
            f'<path d="M7.0 5.8a8 8 0 1 0 10.0 0" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>')


def icon_reboot(color='#f3eaff'):
    return (f'<path d="M18.6 8.4A7.6 7.6 0 1 0 19.6 12" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
            f'<path d="M14.8 4.4h4.4v4.4" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')


def icon_firmware(color='#f3eaff'):
    pins = ''.join(
        f'<path d="M{p} 2.6v3.2M{p} 18.2v3.2M2.6 {p}h3.2M18.2 {p}h3.2" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
        for p in (8.5, 12, 15.5)
    )
    return (pins
            + f'<rect x="5.8" y="5.8" width="12.4" height="12.4" rx="2" fill="none" stroke="{color}" stroke-width="1.8"/>'
            + f'<rect x="8.8" y="8.8" width="6.4" height="6.4" rx="1" fill="none" stroke="{color}" stroke-width="1.4" opacity=".85"/>')


def icon_arch(color='#f3eaff'):
    return (f'<path fill="{color}" d="M12 2C11.1 4.2 10.5 5.6 9.5 7.7C10.1 8.4 10.9 9.1 12.1 9.9'
            'C10.8 9.4 9.9 8.8 9.2 8.2C7.9 10.9 5.9 14.9 2.2 21.6C5.3 19.8 7.7 18.7 10.0 18.3'
            'C9.9 17.7 9.8 17.0 9.8 16.3C9.8 14.0 10.9 12.1 12.2 12.1C13.5 12.1 14.6 14.0 14.6 16.3'
            'C14.6 17.0 14.5 17.7 14.4 18.3C16.7 18.7 19.1 19.8 21.8 21.6C21.2 20.5 20.6 19.3 20.0 18.3'
            'C19.1 17.6 18.2 16.8 16.3 15.9C17.6 16.2 18.5 16.7 19.2 17.2C15.6 10.3 15.2 9.4 12 2Z"/>')


def icon_windows(color='#f3eaff'):
    return (f'<rect x="3" y="3" width="8.2" height="8.2" rx="1.1" fill="{color}"/>'
            f'<rect x="12.8" y="3" width="8.2" height="8.2" rx="1.1" fill="{color}"/>'
            f'<rect x="3" y="12.8" width="8.2" height="8.2" rx="1.1" fill="{color}"/>'
            f'<rect x="12.8" y="12.8" width="8.2" height="8.2" rx="1.1" fill="{color}"/>')


def icon_linux(color='#f3eaff'):
    # Minimalist orbital planet glyph for generic Linux / kernel entries.
    return (f'<circle cx="12" cy="12" r="5.6" fill="none" stroke="{color}" stroke-width="2"/>'
            f'<ellipse cx="12" cy="12" rx="10.2" ry="3.4" transform="rotate(-26 12 12)" fill="none" stroke="{color}" stroke-width="1.8"/>')


def icon_recovery(color='#f3eaff'):
    return (f'<path d="M12 3l7.5 3.4v5.2c0 5-3.2 8.8-7.5 10.4C7.7 20.4 4.5 16.6 4.5 11.6V6.4L12 3z" '
            f'fill="none" stroke="{color}" stroke-width="1.9" stroke-linejoin="round"/>'
            f'<path d="M12 8.5v7M8.5 12h7" stroke="{color}" stroke-width="1.9" stroke-linecap="round"/>')


def icon_terminal(color='#f3eaff'):
    return (f'<rect x="3" y="4.5" width="18" height="15" rx="2.5" fill="none" stroke="{color}" stroke-width="1.9"/>'
            f'<path d="M7 9.5l3.2 2.8L7 15.1M12.2 15.1h4.5" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>')


def render_icon(glyph_body, size, path, pad=0.18):
    inner = size * (1 - 2 * pad)
    offset = size * pad
    scale = inner / 24.0
    body = f'<g transform="translate({offset:.2f} {offset:.2f}) scale({scale:.4f})">{glyph_body}</g>'
    render(svg(size, size, body), path)


def corner_controls(x, y_start, step=72, scale=1.45, color='#e4dced', opacity=0.78):
    """Vertical trio of minimal Power, Reboot and UEFI Firmware icons in the bottom-left corner."""
    items = [icon_power(color), icon_reboot(color), icon_firmware(color)]
    return ''.join(
        f'<g transform="translate({x} {y_start + i * step}) scale({scale})" opacity="{opacity}">{glyph}</g>'
        for i, glyph in enumerate(items)
    )


def orbital_scene(width, height, cx, cy, r, with_corner_icons=True):
    rx, ry = r * 615 / 370, r * 188 / 370
    sx, sy = cx / width, cy / height
    star_list = [
        (int(width * .85), int(height * .28), 2, .55),
        (int(width * .29), int(height * .76), 1.5, .4),
        (int(width * .78), int(height * .80), 1.5, .3),
        (int(width * .22), int(height * .23), 1.2, .3),
        (int(width * .58), int(height * .21), 1.2, .25),
    ]
    controls = corner_controls(64, height - 248, step=72, scale=1.42) if with_corner_icons else ''
    return svg(
        width, height,
        f'<rect width="{width}" height="{height}" fill="url(#sky)"/>'
        f'<ellipse cx="{cx + 12}" cy="{cy + 18}" rx="{r * 1.5}" ry="{r * 1.3}" fill="#6e2cb9" opacity=".12" filter="url(#soft)"/>'
        f'<g transform="translate({cx} {cy}) rotate(-28)" fill="none" stroke="#7e4ab4" stroke-width="1">'
        f'<ellipse rx="{rx * 1.17}" ry="{ry * 1.3}" opacity=".14"/><ellipse rx="{rx * 1.27}" ry="{ry * 1.54}" opacity=".07"/></g>'
        + planet(cx, cy, r, rx, ry, -28, ring_width=2.4)
        + stars(star_list)
        + controls,
        sky(f'{sx:.2f}', f'{sy:.2f}') + planet_defs(rx, ry, 9),
    )


def selection_card_svg(size, radius, inset, bar_inset, bar_height):
    """Frosted translucent rounded card with a glowing violet bottom underline."""
    w = size - 2 * inset
    bar_y = size - inset - bar_height / 2 - 1
    defs = ('<filter id="barglow" x="-20%" y="-200%" width="140%" height="500%">'
            '<feGaussianBlur stdDeviation="2.5"/></filter>')
    body = (f'<rect x="{inset}" y="{inset}" width="{w}" height="{w}" rx="{radius}" '
            'fill="#140f22" fill-opacity=".68" stroke="#b69af7" stroke-opacity=".16" stroke-width="1"/>'
            f'<line x1="{bar_inset}" y1="{bar_y}" x2="{size - bar_inset}" y2="{bar_y}" '
            f'stroke="#a66ce9" stroke-width="{bar_height * 1.8:.1f}" stroke-linecap="round" opacity=".55" filter="url(#barglow)"/>'
            f'<line x1="{bar_inset}" y1="{bar_y}" x2="{size - bar_inset}" y2="{bar_y}" '
            f'stroke="#b69af7" stroke-width="{bar_height}" stroke-linecap="round"/>')
    return svg(size, size, body, defs)


# ── GRUB ─────────────────────────────────────────────────────────────────────
# Clean orbital background with the minimal bottom-left Power / Reboot / Firmware icons.
render(orbital_scene(1920, 1080, 1180, 520, 175, with_corner_icons=True), grub / 'background.png')

# Frosted rounded nine-slice selection box with glowing bottom underline.
card_path = grub / '_select_card.png'
render(selection_card_svg(size=64, radius=10, inset=1, bar_inset=10, bar_height=2.5), card_path)
card = Image.open(card_path).convert('RGBA')
card_path.unlink()
slices = {
    'nw': (0, 0, 12, 12),
    'n': (12, 0, 52, 12),
    'ne': (52, 0, 64, 12),
    'w': (0, 12, 12, 52),
    'c': (12, 12, 52, 52),
    'e': (52, 12, 64, 52),
    'sw': (0, 52, 12, 64),
    's': (12, 52, 52, 64),
    'se': (52, 52, 64, 64),
}
for name, box in slices.items():
    card.crop(box).save(grub / f'select_{name}.png')

# GRUB menu entry icons matched by `--class` (48x48 crisp white/lavender glyphs).
GRUB_ICONS = {
    'arch': icon_arch(),
    'archlinux': icon_arch(),
    'cachyos': icon_arch(),
    'endeavouros': icon_arch(),
    'manjaro': icon_arch(),
    'windows': icon_windows(),
    'windows11': icon_windows(),
    'windows10': icon_windows(),
    'gnu-linux': icon_linux(),
    'linux': icon_linux(),
    'os': icon_linux(),
    'ubuntu': icon_linux(),
    'debian': icon_linux(),
    'fedora': icon_linux(),
    'nixos': icon_linux(),
    'recovery': icon_recovery(),
    'memtest': icon_terminal(),
    'shutdown': icon_power(),
    'halt': icon_power(),
    'poweroff': icon_power(),
    'restart': icon_reboot(),
    'reboot': icon_reboot(),
    'uefi': icon_firmware(),
    'efi': icon_firmware(),
    'fwsetup': icon_firmware(),
}
for name, glyph in GRUB_ICONS.items():
    render_icon(glyph, 48, grub / 'icons' / f'{name}.png', pad=0.14)

# ── Limine ───────────────────────────────────────────────────────────────────
# Shown with `wallpaper_style: centered` on an EDGE backdrop: never stretched, so the planet
# stays round at any aspect ratio. Includes the minimal bottom-left utility icon strip.
render(orbital_scene(1920, 1080, 1300, 540, 155, with_corner_icons=True), limine / 'background.png')

# ── rEFInd ───────────────────────────────────────────────────────────────────
# Horizontal centered OS icon layout matching the reference screenshot:
# - 128x128 crisp white OS badges
# - 144x144 frosted rounded selection card with glowing violet underline
# - 48x48 minimal Shutdown, Reboot and UEFI Firmware icons
render(orbital_scene(1920, 1080, 960, 480, 180, with_corner_icons=False), refind / 'background.png')
render(selection_card_svg(size=144, radius=16, inset=4, bar_inset=22, bar_height=3.0), refind / 'selection_big.png')
render(selection_card_svg(size=64, radius=12, inset=4, bar_inset=14, bar_height=2.2), refind / 'selection_small.png')

REFIND_OS_ICONS = {
    'os_arch': icon_arch(),
    'os_cachyos': icon_arch(),
    'os_endeavouros': icon_arch(),
    'os_manjaro': icon_arch(),
    'os_win': icon_windows(),
    'os_win8': icon_windows(),
    'os_windows': icon_windows(),
    'os_linux': icon_linux(),
    'os_unknown': icon_linux(),
    'os_ubuntu': icon_linux(),
    'os_debian': icon_linux(),
    'os_fedora': icon_linux(),
    'os_nixos': icon_linux(),
}
for name, glyph in REFIND_OS_ICONS.items():
    render_icon(glyph, 128, refind / 'icons' / f'{name}.png', pad=0.20)

REFIND_TOOL_ICONS = {
    'func_shutdown': icon_power('#e4dced'),
    'func_reset': icon_reboot('#e4dced'),
    'func_firmware': icon_firmware('#e4dced'),
    'func_exit': icon_power('#e4dced'),
    'func_shell': icon_terminal('#e4dced'),
    'func_about': icon_linux('#e4dced'),
    'func_hidden': icon_recovery('#e4dced'),
    'tool_shell': icon_terminal('#e4dced'),
    'tool_memtest': icon_recovery('#e4dced'),
    'tool_fwupdate': icon_firmware('#e4dced'),
}
for name, glyph in REFIND_TOOL_ICONS.items():
    render_icon(glyph, 48, refind / 'icons' / f'{name}.png', pad=0.16)

# ── Catnip ───────────────────────────────────────────────────────────────────
# Catnip draws the menu itself, from boot/catnip/theme.toml: the OS icons in a glass
# dock at the centre of the screen, the selected title and the tools under them. The
# artwork is the sky behind them: the ringed planet up to the right, clear of the dock
# on screens from 1366x768 up, and the limb of a nearer planet under the countdown.

# Icons are glyphs on a 64-unit grid, rendered at 256 pixels for Catnip to scale down:
# light marks with a violet glow. The generic ones are two-tone, pictures rather than
# marks, so they never pass for a distribution's logo.
CATNIP_INK = 'url(#ink)'
CATNIP_MID = '#9a82e0'
CATNIP_DEEP = '#4d3a7d'
CATNIP_WARM = '#e5c89a'        # amber: Tux's beak and feet
CATNIP_ICON_DEFS = (
    '<linearGradient id="ink" gradientUnits="userSpaceOnUse" x1="0" y1="6" x2="0" y2="58">'
    '<stop stop-color="#ffffff"/><stop offset="1" stop-color="#d4c1ff"/></linearGradient>'
    # The glow stays outside the glyph: closing it first (dilate, then erode) fills the
    # gaps between its parts, so the glow never tints them.
    '<filter id="halo" x="-30%" y="-30%" width="160%" height="160%">'
    '<feMorphology in="SourceAlpha" operator="dilate" radius="2" result="fat"/>'
    '<feMorphology in="fat" operator="erode" radius="2" result="solid"/>'
    '<feGaussianBlur in="solid" stdDeviation="3.2" result="blur"/>'
    '<feFlood flood-color="#8b5cf6" flood-opacity=".5"/><feComposite in2="blur" operator="in"/>'
    '<feComposite in2="solid" operator="out"/></filter>')


def catnip_icon(glyph, path, scale=1.0, glow=True):
    """Renders a glyph from the 64 grid at 256 pixels, scaled about its centre."""
    shape = f'<g id="glyph" transform="translate(32 32) scale({scale}) translate(-32 -32)">{glyph}</g>'
    halo = '<use href="#glyph" filter="url(#halo)"/>' if glow else ''
    render(svg(256, 256, f'<g transform="scale(4)">{halo}<use href="#glyph"/></g>', CATNIP_ICON_DEFS + shape), path)


def poly(points):
    return 'M' + ' L'.join(f'{x:.2f} {y:.2f}' for x, y in points) + 'Z'


def glyph_arch():
    # The Arch glyph the other loaders use, from the 24 grid.
    return f'<g transform="translate(32 32.6) scale(2.55) translate(-12 -11.8)">{icon_arch(CATNIP_INK)}</g>'


def glyph_windows():
    side, gap = 22.5, 3
    x0 = 32 - side - gap / 2
    return ''.join(f'<rect x="{x0 + i * (side + gap)}" y="{x0 + j * (side + gap)}" width="{side}" height="{side}" '
                   f'rx="2.2" fill="{CATNIP_INK}"/>' for i in (0, 1) for j in (0, 1))


def glyph_ubuntu():
    # A ring broken in three, a friend beside each break, the ring notched round it.
    ring, width, orbit, dot, clearance = 14.4, 6.6, 23.4, 5.4, 1.9
    cuts = ''.join(f'<line x1="32" y1="32" x2="{32 + 40 * math.cos(math.radians(a)):.2f}" '
                   f'y2="{32 + 40 * math.sin(math.radians(a)):.2f}" stroke="#000" stroke-width="3.2"/>'
                   for a in (0, 120, 240))
    friends = [(32 + orbit * math.cos(math.radians(a)), 32 + orbit * math.sin(math.radians(a))) for a in (-60, 60, 180)]
    notches = ''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{dot + clearance}" fill="#000"/>' for x, y in friends)
    return (f'<mask id="ring" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64">'
            f'<rect width="64" height="64" fill="#fff"/>{cuts}{notches}</mask>'
            f'<circle cx="32" cy="32" r="{ring}" fill="none" stroke="{CATNIP_INK}" stroke-width="{width}" mask="url(#ring)"/>'
            + ''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{dot}" fill="{CATNIP_INK}"/>' for x, y in friends))


def glyph_fedora():
    # The speech bubble with its square corner, the infinity f cut out of it.
    bubble = 'M32 6A26 26 0 1 1 32 58H9.5Q6 58 6 54.5V32A26 26 0 0 1 32 6Z'
    f = 'M43.5 25.2V24.2A8.2 8.2 0 0 0 27.1 24.2V41.6A6.4 6.4 0 1 1 20.7 35.2H37.6'
    return (f'<mask id="f" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><path d="{bubble}" fill="#fff"/>'
            f'<path d="{f}" fill="none" stroke="#000" stroke-width="5.4" stroke-linecap="round" stroke-linejoin="round"/></mask>'
            f'<path d="{bubble}" fill="{CATNIP_INK}" mask="url(#f)"/>')


def glyph_nixos():
    # Six lambdas on a triangular lattice. One, about the centre: a leg six units thick
    # running down-right at sixty degrees, and a short arm leaving it up-right.
    lam = [(-2.31, -24), (11.55, 0), (15.01, -6), (10.97, -13), (15.67, -21.14), (14, -24),
           (10.39, -24), (7.51, -19), (4.62, -24)]
    d = poly((32 + x, 32 + y) for x, y in lam)
    return ''.join(f'<path transform="rotate({k * 60} 32 32)" d="{d}" fill="{CATNIP_INK}" stroke="{CATNIP_INK}" '
                   'stroke-width=".6" stroke-linejoin="round"/>' for k in range(6))


def glyph_manjaro():
    return (f'<path fill="{CATNIP_INK}" d="M8 10.4Q8 8 10.4 8H39V22H22.5V56H10.4Q8 56 8 53.6Z"/>'
            f'<rect x="25.5" y="25" width="13.5" height="31" fill="{CATNIP_INK}"/>'
            f'<path fill="{CATNIP_INK}" d="M42.5 8H53.6Q56 8 56 10.4V53.6Q56 56 53.6 56H42.5Z"/>')


def glyph_endeavouros():
    # The sail, and the sliver of the one beside it.
    sail = 'M37.4 7.3Q38.3 6.5 39.2 7.4C49.6 18.8 67.5 46 51 53.8C38 56.6 20.5 56.4 5.2 54.2Z'
    return f'<path fill="{CATNIP_INK}" d="{sail}"/><path fill="{CATNIP_INK}" d="M33.1 9Q15.5 29 2 48L4.9 50Z"/>'


def glyph_debian():
    # The swirl: a log spiral turning clockwise inwards, its stroke swelling from a fine
    # tail over the outer sweep, then tapering to a round tip.
    cx, cy, steps = 33.5, 31.5, 160
    start, sweep = math.radians(118), math.radians(455)
    outer, inner = [], []
    for i in range(steps + 1):
        u = i / steps
        a = start + sweep * u
        r = 25 * (7.2 / 25) ** (u ** .85)
        w = max(.6, 8.2 * math.sin(math.pi / 2 * min(1, u / .42)) ** 1.6 * (1 - .62 * max(0, (u - .42) / .58) ** 1.1))
        outer.append((cx + (r + w / 2) * math.cos(a), cy + (r + w / 2) * math.sin(a)))
        inner.append((cx + (r - w / 2) * math.cos(a), cy + (r - w / 2) * math.sin(a)))
    (x1, y1), (x2, y2) = outer[-1], inner[-1]
    return (f'<path fill="{CATNIP_INK}" d="{poly(outer + inner[::-1])}"/>'
            f'<circle cx="{(x1 + x2) / 2:.2f}" cy="{(y1 + y2) / 2:.2f}" r="{math.dist((x1, y1), (x2, y2)) / 2:.2f}" fill="{CATNIP_INK}"/>')


def glyph_tux():
    # Any Linux without an icon of its own.
    body = ('M32 5.5C24.2 5.5 20.4 11.4 20.4 19.2C20.4 23.6 19.4 26.4 16.6 30.4C12.6 36 10.2 42 11.4 48'
            'C12.4 52.6 16.6 55.4 21.4 54.8H42.6C47.4 55.4 51.6 52.6 52.6 48C53.8 42 51.4 36 47.4 30.4'
            'C44.6 26.4 43.6 23.6 43.6 19.2C43.6 11.4 39.8 5.5 32 5.5Z')
    return (f'<path d="{body}" fill="{CATNIP_DEEP}"/>'
            f'<path d="{body}" fill="none" stroke="{CATNIP_MID}" stroke-width="1.4" opacity=".9"/>'
            f'<ellipse cx="32" cy="40.5" rx="11.6" ry="13.2" fill="{CATNIP_INK}"/>'
            f'<ellipse cx="27.6" cy="17.6" rx="3.4" ry="4.4" fill="{CATNIP_INK}"/>'
            f'<ellipse cx="36.4" cy="17.6" rx="3.4" ry="4.4" fill="{CATNIP_INK}"/>'
            '<circle cx="28.3" cy="18.6" r="1.6" fill="#1a1228"/><circle cx="35.7" cy="18.6" r="1.6" fill="#1a1228"/>'
            f'<path d="M26.4 24.4Q32 21.4 37.6 24.4Q35 28.6 32 28.8Q29 28.6 26.4 24.4Z" fill="{CATNIP_WARM}"/>'
            f'<ellipse cx="21.6" cy="55.2" rx="7.6" ry="3.6" fill="{CATNIP_WARM}"/>'
            f'<ellipse cx="42.4" cy="55.2" rx="7.6" ry="3.6" fill="{CATNIP_WARM}"/>')


def glyph_box():
    # Any other EFI application: an isometric box, its faces in three tones.
    c, r, h = 32, 25, math.sqrt(3) / 2 * 25
    faces = (([(c, c - r), (c + h, c - r / 2), (c, c), (c - h, c - r / 2)], CATNIP_INK),
             ([(c - h, c - r / 2), (c, c), (c, c + r), (c - h, c + r / 2)], CATNIP_MID),
             ([(c, c), (c + h, c - r / 2), (c + h, c + r / 2), (c, c + r)], CATNIP_DEEP))
    out = ''
    for points, fill in faces:
        mx, my = sum(p[0] for p in points) / 4, sum(p[1] for p in points) / 4
        inset = [(mx + (x - mx) * .886, my + (y - my) * .886) for x, y in points]
        out += f'<path d="{poly(inset)}" fill="{fill}" stroke="{fill}" stroke-width="2.4" stroke-linejoin="round"/>'
    return out


def glyph_terminal():
    return (f'<rect x="7" y="11" width="50" height="42" rx="7" fill="{CATNIP_DEEP}"/>'
            f'<rect x="7" y="11" width="50" height="42" rx="7" fill="none" stroke="{CATNIP_MID}" stroke-width="1.4"/>'
            + glyph_line('M17 25l8.5 7.5L17 40', 4.6) + glyph_line('M30.5 40H45', 4.6))


def glyph_line(d, width=4.8):
    return (f'<path d="{d}" fill="none" stroke="{CATNIP_INK}" stroke-width="{width}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def glyph_power():
    return glyph_line('M32 9V30') + glyph_line('M19.6 16.4A19.5 19.5 0 1 0 44.4 16.4')


def glyph_reboot():
    return glyph_line('M50.2 26.6A19.5 19.5 0 1 1 44.6 15.8') + glyph_line('M47.6 6.8V17.6H36.8')


def glyph_chip():
    pins = ''.join(glyph_line(f'M{p} 6.5V13M{p} 51V57.5M6.5 {p}H13M51 {p}H57.5', 4.2) for p in (24, 32, 40))
    return (pins + f'<rect x="14.5" y="14.5" width="35" height="35" rx="7" fill="none" stroke="{CATNIP_INK}" stroke-width="4.8"/>'
            f'<rect x="25" y="25" width="14" height="14" rx="3" fill="{CATNIP_INK}"/>')


# The background is laid out on a 1920x1080 design and rendered larger, sharp at 1440p.
# The smooth light (sky, haze, glows) is computed in floating point and dithered once,
# after the sharp shapes (stars, planets) are laid over it, so no gradient shows bands.
CATNIP_SIZE = (2560, 1440)
CATNIP_PLANET = (1500, 234, 94)        # the ringed planet: centre and radius
CATNIP_TILT = -17                      # its ring plane, in degrees
CATNIP_RING = (2.2, .46)               # the ring's radii, as multiples of the planet's
CATNIP_HORIZON = (960, 896, 3600)      # the near planet's limb: centre x, top y, radius
CATNIP_LIGHT = (.62, -.78)             # towards the light, up and to the right


def gauss(dx, dy, sx, sy):
    return math.exp(-.5 * ((dx / sx) ** 2 + (dy / sy) ** 2))


def catnip_light(x, y):
    """The smooth light at a point of the design, as floating-point sRGB."""
    t = y / 1080
    # The sky: near black, a little lighter towards the horizon.
    r, g, b = 8 + 3 * t, 6 + 3 * t, 11 + 5 * t
    # Haze: violet round the planet, rose above it, indigo low on the left, a lift behind the dock.
    for cx, cy, sx, sy, amount, (cr, cg, cb) in ((1480, 260, 560, 380, .12, (110, 44, 185)),
                                                 (1250, 110, 300, 200, .05, (150, 70, 170)),
                                                 (300, 720, 640, 330, .08, (50, 44, 125)),
                                                 (960, 540, 760, 250, .04, (70, 40, 110))):
        k = amount * gauss(x - cx, y - cy, sx, sy)
        r, g, b = r + cr * k, g + cg * k, b + cb * k
    # The planet's glow, brighter on its lit side.
    px, py, pr = CATNIP_PLANET
    d = math.hypot(x - px, y - py)
    if d > 1:
        lit = .55 + .45 * ((x - px) / d * CATNIP_LIGHT[0] + (y - py) / d * CATNIP_LIGHT[1])
        k = .2 * lit * math.exp(-max(0, d - pr) / (pr * .45)) + .045 * math.exp(-max(0, d - pr) / (pr * 1.8))
        r, g, b = r + 139 * k, g + 82 * k, b + 217 * k
    # The horizon: a thin bright band of atmosphere over the limb and a wide haze above it,
    # brightest a little right of centre, under the light; faint under the surface.
    hx, top, radius = CATNIP_HORIZON
    s = math.hypot(x - hx, y - (top + radius)) - radius
    along = .3 + .7 * gauss(x - 1130, 0, 620, 1)
    band, haze = (math.exp(-s / 14), math.exp(-s / 95)) if s >= 0 else (math.exp(s / 6), .6 * math.exp(s / 60))
    k1, k2 = .5 * along * band, .12 * along * haze
    r, g, b = r + 182 * k1 + 92 * k2, g + 137 * k1 + 42 * k2, b + 255 * k1 + 168 * k2
    # A vignette.
    v = math.hypot((x - 960) / 1000, (y - 520) / 640)
    dim = 1 - .38 * min(1, max(0, (v - .55) / .6)) ** 1.5
    return r * dim, g * dim, b * dim


def catnip_sky(width, height):
    """The smooth light as three floating-point channels: computed at a quarter of the
    size, where it costs seconds rather than minutes, and enlarged without rounding."""
    w, h = width // 4, height // 4
    channels = ([], [], [])
    for j in range(h):
        for i in range(w):
            for channel, value in zip(channels, catnip_light((i + .5) * 1920 / w, (j + .5) * 1080 / h)):
                channel.append(value)
    layers = []
    for values in channels:
        layer = Image.new('F', (w, h))
        layer.putdata(values)
        layers.append(layer.resize((width, height), Image.BICUBIC))
    return layers


def catnip_stars():
    rng = random.Random(1987)
    px, py, pr = CATNIP_PLANET
    hx, top, radius = CATNIP_HORIZON
    colours = ('#ffffff', '#f1e9ff', '#ddc9ff', '#c8a2ef', '#b8bdf5')
    dots, glows = [], []
    while len(dots) < 300:
        x, y = rng.uniform(0, 1920), rng.uniform(0, 1080)
        if math.hypot(x - hx, y - (top + radius)) - radius < 8 or math.hypot(x - px, y - py) < pr + 3:
            continue                    # under the horizon, or behind the planet
        if abs(x - 960) < 640 and 330 < y < 800 and rng.random() < .7:
            continue                    # fewer behind the dock and the title
        r, o, c = .45 + 1.15 * rng.random() ** 4, .2 + .7 * rng.random() ** 1.5, rng.choice(colours)
        dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}" fill="{c}" opacity="{o:.2f}"/>')
        if r > 1.05:
            glows.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 3.2:.2f}" fill="{c}" opacity="{o * .22:.2f}"/>')
    sparkles = ''.join(f'<g transform="translate({x} {y}) scale({s})"><circle r="7" fill="#d9c4ff" opacity=".18" '
                       'filter="url(#starglow)"/><path d="M-13 0H13M0 -13V13" stroke="url(#spark)"/><circle r="1.7" fill="#fff"/></g>'
                       for x, y, s in ((248, 196, 1), (1764, 584, .8), (642, 92, .7), (1116, 210, .55)))
    return f'<g filter="url(#starglow)">{"".join(glows)}</g>{"".join(dots)}{sparkles}'


def catnip_planet():
    px, py, pr = CATNIP_PLANET
    rx, ry = pr * CATNIP_RING[0], pr * CATNIP_RING[1]

    def ring(front):
        # The whole ring goes behind the planet, then its near half again in front.
        clip = ' clip-path="url(#near)"' if front else ''
        return (f'<g transform="translate({px} {py}) rotate({CATNIP_TILT})"{clip}>'
                f'<ellipse rx="{rx}" ry="{ry}" fill="none" stroke="#a66ce9" stroke-width="7" opacity=".45" filter="url(#ringglow)"/>'
                f'<ellipse rx="{rx * .93:.1f}" ry="{ry * .93:.1f}" fill="none" stroke="url(#ring)" stroke-width="9" opacity=".13"/>'
                f'<ellipse rx="{rx * .855:.1f}" ry="{ry * .855:.1f}" fill="none" stroke="url(#ring)" stroke-width="1" opacity=".35"/>'
                f'<ellipse rx="{rx}" ry="{ry}" fill="none" stroke="url(#ring)" stroke-width="2.4"/>'
                f'<ellipse rx="{rx * 1.045:.1f}" ry="{ry * 1.045:.1f}" fill="none" stroke="url(#ring)" stroke-width=".9" opacity=".45"/></g>')

    # Cloud bands, light and dark, across the disc along the ring plane.
    bands = ''.join(f'<rect x="{-pr * 1.2:.1f}" y="{pr * y:.1f}" width="{pr * 2.4:.1f}" height="{pr * h:.1f}" fill="{c}" opacity="{o}"/>'
                    for y, h, c, o in ((-.62, .1, '#b28cf0', .08), (-.36, .16, '#000', .18), (-.12, .06, '#c7a6ff', .07),
                                       (.1, .2, '#000', .14), (.38, .08, '#9a74e0', .06), (.56, .14, '#000', .16)))
    return (ring(False)
            + f'<circle cx="{px}" cy="{py}" r="{pr}" fill="url(#body)"/>'
            + f'<g clip-path="url(#disc)"><g transform="translate({px} {py}) rotate({CATNIP_TILT})">'
            + f'<g filter="url(#bandblur)">{bands}</g>'
            # The ring's shadow, just under its near half.
            + f'<ellipse cy="{pr * .07:.1f}" rx="{rx * .98:.1f}" ry="{ry * .98:.1f}" fill="none" stroke="#040307" '
              'stroke-width="7" opacity=".5" clip-path="url(#near)"/></g>'
            + f'<circle cx="{px}" cy="{py}" r="{pr}" fill="url(#night)"/></g>'
            # The lit limb, and the thin atmosphere over it.
            + f'<circle cx="{px}" cy="{py}" r="{pr - .6}" fill="none" stroke="url(#limb)" stroke-width="2"/>'
            + f'<circle cx="{px}" cy="{py}" r="{pr + 1.5}" fill="none" stroke="url(#limb)" stroke-width="5" opacity=".35" filter="url(#ringglow)"/>'
            + ring(True)
            # A small moon.
            + '<circle cx="1286" cy="124" r="6" fill="url(#moon)"/>'
            + '<circle cx="1286" cy="124" r="11" fill="#cdb4fb" opacity=".1" filter="url(#starglow)"/>')


def catnip_horizon():
    hx, top, radius = CATNIP_HORIZON
    cy = top + radius
    return (f'<circle cx="{hx}" cy="{cy}" r="{radius}" fill="#050408" opacity=".93"/>'
            f'<circle cx="{hx}" cy="{cy}" r="{radius}" fill="none" stroke="url(#limbline)" stroke-width="5" opacity=".35" filter="url(#starglow)"/>'
            f'<circle cx="{hx}" cy="{cy}" r="{radius}" fill="none" stroke="url(#limbline)" stroke-width="1.3"/>')


def catnip_defs():
    px, py, pr = CATNIP_PLANET
    rx, ry = pr * CATNIP_RING[0], pr * CATNIP_RING[1]
    return (f'<clipPath id="disc"><circle cx="{px}" cy="{py}" r="{pr}"/></clipPath>'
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
            '<radialGradient id="moon" cx=".7" cy=".3" r=".8"><stop stop-color="#f3ebff"/><stop offset=".5" stop-color="#9c84c9"/>'
            '<stop offset="1" stop-color="#2a2038"/></radialGradient>'
            '<linearGradient id="spark"><stop stop-color="#e9dcff" stop-opacity="0"/><stop offset=".5" stop-color="#e9dcff" stop-opacity=".8"/>'
            '<stop offset="1" stop-color="#e9dcff" stop-opacity="0"/></linearGradient>'
            '<linearGradient id="limbline" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1920" y2="0">'
            '<stop stop-color="#7c3cc7" stop-opacity="0"/><stop offset=".3" stop-color="#9b6ae0" stop-opacity=".45"/>'
            '<stop offset=".6" stop-color="#eadcff" stop-opacity=".95"/><stop offset=".85" stop-color="#9b6ae0" stop-opacity=".4"/>'
            '<stop offset="1" stop-color="#7c3cc7" stop-opacity="0"/></linearGradient>'
            '<filter id="ringglow" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="4"/></filter>'
            '<filter id="bandblur" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="2.4"/></filter>'
            '<filter id="starglow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2.2"/></filter>')


def catnip_background(path):
    width, height = CATNIP_SIZE
    sky = catnip_sky(width, height)
    shapes = path.with_name('_shapes.png')
    body = f'<g transform="scale({width / 1920})">{catnip_stars()}{catnip_planet()}{catnip_horizon()}</g>'
    render(svg(width, height, body, catnip_defs()), shapes)
    *colour, alpha = (band.convert('F') for band in Image.open(shapes).convert('RGBA').split())
    shapes.unlink()
    # Composite, then add about two thirds of a level of noise before rounding to eight
    # bits. effect_noise draws from the C library's unseeded rand(), the same sequence
    # on every run, so rebuilding gives the same file.
    channels = [ImageMath.lambda_eval(
        lambda e: e['convert'](e['sky'] * (1 - e['a'] / 255) + e['c'] * e['a'] / 255 + (e['n'] - 128) / 48 + .5, 'L'),
        sky=light, c=shape, a=alpha, n=Image.effect_noise((width, height), 32)) for light, shape in zip(sky, colour)]
    Image.merge('RGB', channels).save(path, optimize=True)


catnip_background(catnip / 'background.png')

# Catnip finds icons by os-release ID (then ID_LIKE), then generic-linux or generic-efi;
# its tools are fw-setup, reboot, shutdown and shell. CachyOS draws as Arch. Each glyph's
# scale evens out how large the marks look side by side.
CATNIP_ICONS = {
    'arch': (glyph_arch, 1), 'cachyos': (glyph_arch, 1), 'endeavouros': (glyph_endeavouros, 1),
    'manjaro': (glyph_manjaro, .86), 'debian': (glyph_debian, 1), 'fedora': (glyph_fedora, .92),
    'ubuntu': (glyph_ubuntu, .94), 'nixos': (glyph_nixos, .94), 'windows': (glyph_windows, .84),
    'generic-linux': (glyph_tux, 1), 'generic-efi': (glyph_box, .9),
}
for name, (glyph, scale) in CATNIP_ICONS.items():
    catnip_icon(glyph(), catnip / 'icons' / f'{name}.png', scale)
for name, glyph in {'fw-setup': glyph_chip, 'reboot': glyph_reboot, 'shutdown': glyph_power, 'shell': glyph_terminal}.items():
    catnip_icon(glyph(), catnip / 'icons' / f'{name}.png', .9, glow=False)

# ── Plymouth ─────────────────────────────────────────────────────────────────
# Throbber: the wallpaper's planet in miniature, with a moonlet riding the ring and a ring
# glow that breathes. 30 fps (Plymouth's rate), one orbit every four seconds. The soft halo
# lives in the background: in every frame it would cost the initramfs megabytes.
FW, FH, FRAMES = 320, 200, 120
pr = 60
prx, pry = pr * 2.05, pr * .62
tilt = -28
for path in list(ply.glob('throbber-*.png')) + list(ply.glob('animation-*.png')) + [ply / 'keymap-render.png']:
    path.unlink(missing_ok=True)
for frame in range(FRAMES):
    phase = frame / FRAMES
    breathe = .5 + .5 * math.sin(2 * math.pi * phase)
    def moon(part):
        dots = []
        for i in range(16, -1, -1):
            t = 2 * math.pi * phase - i * .045
            if (math.sin(t) > 0) != (part == 'front'):
                continue
            x, y = prx * math.cos(t), pry * math.sin(t)
            depth = 1 if part == 'front' else .55
            if i == 0:
                dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="6" fill="#dac5ff" opacity="{.45 * depth:.2f}" filter="url(#moonglow)"/>'
                            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.8" fill="#f6efff" opacity="{depth:.2f}"/>')
            else:
                dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{2.2 - i * .08:.2f}" fill="#cdb4fb" opacity="{.42 * (1 - i / 17) * depth:.2f}"/>')
        return f'<g transform="translate({FW / 2} {FH / 2}) rotate({tilt})">{"".join(dots)}</g>'
    body = planet(FW / 2, FH / 2, pr, prx, pry, tilt, glow=.8 + .4 * breathe, ring_width=2,
                  behind=moon('back'), before=moon('front'))
    path = ply / f'throbber-{frame + 1:04}.png'
    render(svg(FW, FH, body, planet_defs(prx, pry, 3)
               + '<filter id="moonglow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2.5"/></filter>'),
           path)
    # Every frame goes into the initramfs; a 256-colour palette keeps them a third the size,
    # indistinguishable on this artwork. Plymouth expands palette PNGs when it loads them.
    if Image.core.HAVE_LIBIMAGEQUANT:
        Image.open(path).quantize(256, method=Image.Quantize.LIBIMAGEQUANT).save(path, optimize=True)

# Background: the wallpaper's sky, centred on the planet. Plymouth stretches it to the screen,
# so it holds nothing that would show the distortion.
render(svg(1280, 800, '<rect width="1280" height="800" fill="url(#sky)"/>'
           '<ellipse cx="644" cy="358" rx="150" ry="125" fill="#6e2cb9" opacity=".2" filter="url(#wide)"/>',
           sky(.5, .44).replace('r=".5"', 'r=".62"')
           + '<filter id="wide" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="45"/></filter>'),
       ply / 'background.png')


def wordmark(width, title, subtitle, size, spacing):
    # Letter spacing trails the last glyph too; shift by half of it to centre the word.
    mid = width / 2
    return (f'<path d="M{mid - 22} 2h44" stroke="#ad83e2" stroke-width="2"/>'
            f'<text x="{mid + spacing / 2}" y="{14 + size * 1.6}" text-anchor="middle" font-family="Inter" font-size="{size}" '
            f'letter-spacing="{spacing}" fill="#b8a4cf">{title}</text>'
            f'<text x="{mid + 1.25}" y="{14 + size * 1.6 + 22}" text-anchor="middle" font-family="Inter" font-size="{size * .6:.1f}" '
            f'letter-spacing="2.5" fill="#635570">{subtitle}</text>')


render(svg(360, 72, wordmark(360, 'PENUMBRA', 'A QUIETER ORBIT.', 15, 7)), ply / 'watermark.png')

# Password dialog: a frosted card like the shell's, holding the lock and the field.
render(svg(420, 88, '<rect x=".5" y=".5" width="419" height="87" rx="20" fill="#100d18" fill-opacity=".88" '
           'stroke="#b69af7" stroke-opacity=".22"/><path d="M190 1h40" stroke="#ad83e2" stroke-opacity=".7" stroke-width="2"/>'),
       ply / 'box.png')
render(svg(324, 44, '<rect x="1" y="1" width="322" height="42" rx="13" fill="#1a1424" stroke="#b69af7" '
           'stroke-opacity=".6" stroke-width="1.5"/>'), ply / 'entry.png')
render(svg(18, 18, '<circle cx="9" cy="9" r="4" fill="#dac5ff"/>'), ply / 'bullet.png')
# The field follows the lock directly, so its right-hand gap is part of the image.
render(svg(52, 44, '<path d="M14 19v-5a8 8 0 0 1 16 0v5" fill="none" stroke="#b69af7" stroke-width="3" stroke-linecap="round"/>'
           '<rect x="9" y="18" width="26" height="20" rx="5" fill="#b69af7"/><circle cx="22" cy="27" r="2.6" fill="#100d18"/>'
           '<path d="M22 28.5v4" stroke="#100d18" stroke-width="2" stroke-linecap="round"/>'), ply / 'lock.png')
render(svg(24, 24, '<path d="M12 3l9 9h-5v5H8v-5H3z" fill="none" stroke="#b69af7" stroke-width="2" stroke-linejoin="round"/>'
           '<path d="M8 20.5h8" stroke="#b69af7" stroke-width="2" stroke-linecap="round"/>'), ply / 'capslock.png')
# keymap-render.png must match the layout table compiled into Plymouth; the installer copies
# the packaged one next to this icon.
render(svg(32, 22, '<rect x="1" y="1" width="30" height="20" rx="4" fill="none" stroke="#b69af7" stroke-width="1.5"/>'
           + ''.join(f'<rect x="{x}" y="{y}" width="3" height="3" rx=".8" fill="#b69af7"/>' for x in range(6, 26, 5) for y in (6, 11))
           + '<rect x="9" y="15.5" width="14" height="2.5" rx="1" fill="#b69af7"/>'), ply / 'keyboard.png')
