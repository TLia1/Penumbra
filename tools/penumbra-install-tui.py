#!/usr/bin/env python3
"""Full-screen interface for tools/penumbra-install.sh: it collects the installation settings.

It changes nothing on disk. penumbra-install runs it as root on the Arch ISO, reads the settings it
writes (one KEY=VALUE per line), checks each one again, downloads the sources and asks for the
typed disk-erasure confirmation itself. Only the standard library is used: the stock ArchISO has
Python and ncurses, but no dialog program.

Preview it anywhere, without root and without touching a disk:

    python3 tools/penumbra-install-tui.py --demo
"""
import argparse
from collections import namedtuple
import curses
import grp
import json
import locale
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import textwrap
import time

EXIT_QUIT = 3
MIN_W, MIN_H = 64, 18
GIB = 1024 ** 3
MIN_ROOT_GIB = 32  # Plus the 1 GiB EFI partition; penumbra-install checks the same.

# The keys penumbra-install reads, in order. Values never contain a newline.
SETTING_KEYS = ('DISK', 'ROOT_FS', 'SNAPSHOTS', 'SWAP_MODE', 'SWAP_GIB', 'KERNEL', 'BOOTLOADER', 'SPLASH',
                'GPU_NVIDIA_DRIVER', 'GPU_VIDEO_ACCEL', 'SOF_FIRMWARE', 'PRINTING',
                'TIMEZONE', 'LOCALE', 'KEYMAP', 'LAYOUT', 'HOSTNAME', 'DESKTOP_USER',
                'SUDO_USER_ENABLED', 'LOGIN_SHELL', 'GREETER', 'FILE_MANAGER', 'EDITOR_CONFIG',
                'EXTRA_PACKAGES', 'PENUMBRA_REF', 'PAWTH_REF', 'CATNIP_REF', 'MRRP_REF', 'MLEM_REF')

# ─── Validation (penumbra-install's validate_settings checks the same rules again) ──

HOSTNAME_RE = re.compile(r'[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?')
USER_RE = re.compile(r'[a-z_][a-z0-9_-]{0,30}')
LOCALE_RE = re.compile(r'[a-z]{2,3}_[A-Z]{2}\.UTF-8')
KEYMAP_RE = re.compile(r'[a-zA-Z0-9_-]+')
LAYOUT_RE = re.compile(r'[a-z0-9_]+(,[a-z0-9_]+)*')
# What a release's tag looks like, as v1.0.0; main is a branch.
RELEASE_RE = re.compile(r'v?\d+(\.\d+)*')
# Penumbra's Mrrp theme hands over from Mlem, which Mrrp releases before this one cannot.
MRRP_FOR_THEME = 'v1.1.0'
REF_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,199}')
COMMIT_RE = re.compile(r'[0-9a-f]{40}')
PACKAGE_RE = re.compile(r'[a-z0-9@_+][a-z0-9@._+-]{0,99}')


def hostname_error(value):
    if not HOSTNAME_RE.fullmatch(value):
        return 'Use 1-63 letters, digits or hyphens, without a hyphen at either end.'
    return None


def username_error(value, system_names=()):
    if not USER_RE.fullmatch(value):
        return 'Use up to 31 lowercase letters, digits, - or _, starting with a letter or _.'
    if value == 'root' or value in system_names:
        return f'{value} is already a system account or group. Choose another name.'
    return None


def ref_error(value, commit_ok):
    """None for a branch or tag name git accepts (or a full commit id when commit_ok)."""
    if COMMIT_RE.fullmatch(value):
        return None if commit_ok else 'This project needs a branch or tag name, not a commit id.'
    if (not REF_RE.fullmatch(value) or '..' in value or '//' in value
            or value.endswith(('/', '.', '.lock'))):
        return 'Not a valid branch or tag name.'
    return None


def package_list_error(words):
    bad = [word for word in words if not PACKAGE_RE.fullmatch(word)]
    if bad:
        return 'Not a package name: ' + ' '.join(bad)
    if len(words) > 200:
        return 'Choose at most 200 packages.'
    return None


def swap_error(text, disk_size=None):
    if not re.fullmatch(r'[1-9][0-9]{0,3}', text):
        return 'Use a whole number of GiB between 1 and 9999.'
    if disk_size and int(text) > max_swap_gib(disk_size):
        return f'At most {max_swap_gib(disk_size)} GiB on this disk: root needs {MIN_ROOT_GIB} GiB.'
    return None


def max_swap_gib(disk_size):
    """Largest swap partition that leaves the EFI partition and 32 GiB of root (strictly more)."""
    return max(0, (disk_size - 1) // GIB - MIN_ROOT_GIB - 1)


def disk_fits(disk_size, swap_gib):
    return disk_size > (swap_gib + MIN_ROOT_GIB + 1) * GIB


def dedupe(words):
    seen, result = set(), []
    for word in words:
        if word not in seen:
            seen.add(word)
            result.append(word)
    return result


def version_key(name):
    """Sort v0.10.0 after v0.9.0."""
    return [(0, int(part), '') if part.isdigit() else (1, 0, part) for part in re.split(r'(\d+)', name) if part]


def guess_layout(keymap, layouts=None):
    """The desktop layout matching a console keymap, as install.sh derives it: de-latin1 → de."""
    base = keymap.split('-')[0]
    base = {'uk': 'gb', 'sv': 'se', 'fr_CH': 'ch', 'de_CH': 'ch', 'cf': 'ca', 'dvorak': 'us',
            'colemak': 'us'}.get(base, base)
    if not re.fullmatch(r'[a-z]+', base) or (layouts and base not in layouts):
        return None
    return base


def human_size(size):
    if size >= 1024 ** 4:
        return f'{size / 1024 ** 4:.1f} TiB'
    return f'{size / GIB:.1f} GiB'


def serialize(values):
    lines = []
    for key in SETTING_KEYS:
        value = str(values[key])
        if '\n' in value or '\r' in value:
            raise ValueError(f'{key} contains a line break')
        lines.append(f'{key}={value}\n')
    return ''.join(lines)


# ─── Choices ─────────────────────────────────────────────────────────────────

Option = namedtuple('Option', 'key label desc disabled', defaults=('', None))
Disk = namedtuple('Disk', 'path size model tran removable children problem')
Project = namedtuple('Project', 'key name url release commit_ok')

BOOTLOADERS = [
    Option('refind', 'rEFInd',
           'The packaged Arch boot manager: a graphical menu of large icons. Penumbra theme, a '
           'splash entry and a console recovery entry. Upgrades of the refind package need '
           'its EFI files copied again (see docs/archiso.md).'),
    Option('grub', 'GRUB',
           'The most widely used Linux boot loader, from the repositories. The menu is generated '
           'by grub-mkconfig, with the Penumbra theme, an advanced submenu and a console recovery '
           'entry. After a grub package upgrade, run grub-install again as Arch recommends.'),
    Option('limine', 'Limine',
           'A small, fast boot loader configured by one text file, /boot/limine/limine.conf. '
           'Penumbra wallpaper and colours, splash and console recovery entries. A pacman hook '
           'keeps its EFI files up to date.'),
    Option('catnip', 'Catnip (built from source)',
           'A boot manager themed by text files, with a command-line editor, and boot entries for '
           'btrfs snapshots when snapshots are on. Built on the new system from source: it '
           'downloads a pinned Rust toolchain, which adds time and about 1.5 GiB.'),
]
SPLASHES = [
    Option('plymouth', 'Plymouth',
           'The usual Linux boot splash, from the repositories, with the Penumbra theme: the planet '
           'and its ring while the system starts.'),
    Option('mlem', 'Mlem (built from source)',
           'A boot splash of its own for Penumbra that takes Plymouth\'s place: a moonlet orbits the '
           'planet while the system starts. After Catnip it goes on from the boot menu\'s last picture, '
           'and Mrrp fades in from its last frame. It is young, so know how to boot without it '
           '(mlem.enable=0 on the kernel command line). Built on the new system from source: it '
           'downloads a pinned Rust toolchain, which adds time and disk space.'),
    Option('none', 'None',
           'No splash: the kernel\'s and the services\' messages stay hidden unless something goes wrong.'),
]
FILESYSTEMS = [
    Option('ext4', 'ext4', 'The simple, mature default. One filesystem for the whole system; no snapshots.'),
    Option('btrfs', 'Btrfs',
           'Copy-on-write with transparent zstd compression, in subvolumes: @ for /, @home, @log '
           '(/var/log), @pkg (the pacman cache) and @snapshots. Lets snapper take snapshots of '
           'the system, kept apart from your home folder.'),
]
SWAP_MODES = [
    Option('partition', 'Swap partition', 'A partition of the size you choose, after the EFI partition.'),
    Option('zram', 'zram (compressed, in memory)',
           'Swap compressed in RAM, half its size up to 8 GiB, through zram-generator. Uses no '
           'disk space; the whole disk goes to the root filesystem. No hibernation.'),
    Option('none', 'No swap', 'Nothing. Memory-hungry programs are stopped when RAM runs out.'),
]
KERNELS = [
    Option('linux', 'linux', 'The latest stable kernel, updated within days of each release.'),
    Option('linux-lts', 'linux-lts', 'The long-term support kernel: fewer changes, older hardware support.'),
    Option('linux-zen', 'linux-zen', 'Stable kernel tuned for desktop responsiveness by the Zen team.'),
]
SHELLS = [
    Option('fish', 'fish', 'Penumbra\'s shell, with its prompt, colours and abbreviations.'),
    Option('bash', 'bash', 'Keep Bash as the login shell. fish stays installed for the terminal.'),
]
GREETERS = [
    Option('sddm', 'SDDM',
           'The login screen of many desktops, from the repositories, with the Penumbra theme: a '
           'clock and a password card over the wallpaper. The tried and tested choice.'),
    Option('mrrp', 'Mrrp (built from source)',
           'A small display manager with a login screen of its own for Penumbra: the clock stands in '
           'an eclipse that answers while you type and opens into the desktop. It is young, so '
           'know how to reach a text console (Ctrl+Alt+F3). Built on the new system from '
           'source: it downloads a pinned Rust toolchain, which adds time and disk space.'),
]
FILE_MANAGERS = [
    Option('pawth', 'Pawth (built from source)',
           'Penumbra\'s companion file manager, themed to match, with drives, phones and network '
           'shares. Built from source as your user (Rust): allow some extra time.'),
    Option('dolphin', 'Dolphin',
           'KDE\'s file manager from the repositories: split views, tabs, a terminal panel. No '
           'build step. Installs with archlinux-xdg-menu so "Open with" lists your apps.'),
]
NVIDIA_DRIVERS = [
    Option('open', 'NVIDIA open kernel driver (Turing or newer ONLY)',
           'For GTX 16, RTX 20, 30, 40 and 50 series and supported newer or workstation models. '
           'Installs nvidia-open-dkms, kernel headers, NVIDIA utilities and PRIME support '
           '(prime-run). Maxwell and Pascal cards (GTX 900/1000) cannot use it.'),
    Option('nouveau', 'Nouveau (open source, also for older cards)',
           'The kernel and Mesa driver, with NVK Vulkan. Works with older NVIDIA cards, with '
           'performance and Wayland support depending on the card. Legacy proprietary drivers '
           '(AUR) are not installed by this installer.'),
]

# Penumbra colours an installed app the first time it sets up your account (apps/ in the
# repository). btop, cava, Firefox, Kitty and fish are installed and themed anyway.
PACKAGE_GROUPS = [
    ('Themed by Penumbra', [
        ('bat', 'bat', 'cat with syntax highlighting, in Penumbra colours'),
        ('git-delta', 'delta', 'syntax-highlighting pager for git diffs'),
        ('lazygit', 'lazygit', 'terminal interface for git'),
        ('yazi', 'yazi', 'terminal file manager with previews'),
        ('mpv', 'mpv', 'video player'),
        ('zathura zathura-pdf-mupdf', 'zathura', 'keyboard-driven PDF viewer'),
        ('code', 'Code - OSS', 'open-source build of VS Code, with the Penumbra theme extension'),
    ]),
    ('Internet and office', [
        ('chromium', 'Chromium', 'web browser'),
        ('thunderbird', 'Thunderbird', 'mail and calendar'),
        ('libreoffice-fresh', 'LibreOffice', 'office suite'),
        ('telegram-desktop', 'Telegram', 'messaging'),
        ('discord', 'Discord', 'voice and text chat'),
    ]),
    ('Media and graphics', [
        ('vlc', 'VLC', 'media player'),
        ('obs-studio', 'OBS Studio', 'screen recording and streaming'),
        ('gimp', 'GIMP', 'image editor'),
        ('inkscape', 'Inkscape', 'vector graphics'),
    ]),
    ('Gaming', [
        ('steam', 'Steam', 'games (32-bit graphics drivers are already included)'),
        ('lutris', 'Lutris', 'game launcher for many stores and emulators'),
        ('wine', 'Wine', 'Windows programs'),
        ('gamemode', 'GameMode', 'performance mode while a game runs'),
        ('mangohud', 'MangoHud', 'frame rate and hardware overlay'),
    ]),
    ('Utilities and fonts', [
        ('keepassxc', 'KeePassXC', 'password manager'),
        ('ffmpegthumbs kdegraphics-thumbnailers', 'Dolphin thumbnails', 'video, PDF and image previews in Dolphin'),
        ('noto-fonts-cjk', 'Noto CJK fonts', 'Chinese, Japanese and Korean text'),
        ('ttf-liberation', 'Liberation fonts', 'metric-compatible with Arial, Times and Courier'),
    ]),
]
PACKAGE_ITEMS = [key for _, items in PACKAGE_GROUPS for key, _, _ in items]


def yes_no(yes_label, yes_desc, no_label, no_desc):
    return [Option('yes', yes_label, yes_desc), Option('no', no_label, no_desc)]


# ─── The live system ─────────────────────────────────────────────────────────

class System:
    """What the interface reads from the live ISO, plus penumbra-install's read-only checks."""
    demo = False

    def __init__(self, installer):
        self.installer = installer

    @staticmethod
    def run(*args, timeout=60, env=None):
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env)

    def disks(self):
        result = self.run('lsblk', '-J', '-b', '-o',
                          'NAME,PATH,SIZE,MODEL,TRAN,RM,RO,TYPE,FSTYPE,LABEL,MOUNTPOINTS')
        disks = []
        for dev in json.loads(result.stdout or '{}').get('blockdevices', []):
            if dev.get('type') != 'disk' or re.match(r'(zram|loop|sr|fd)\d', dev.get('name', '')):
                continue
            children = [(child.get('path') or child.get('name', ''), int(child.get('size') or 0),
                         child.get('fstype') or '', child.get('label') or '')
                        for child in dev.get('children') or []]
            removable = str(dev.get('rm')).lower() in ('1', 'true')
            disks.append(Disk(dev['path'], int(dev.get('size') or 0), (dev.get('model') or '').strip(),
                              dev.get('tran') or '', removable, children, self.check_disk(dev['path'])))
        return disks

    def check_disk(self, path):
        """None when penumbra-install accepts the disk, else its reason."""
        result = self.run(self.installer, '--check-disk', path)
        if result.returncode == 0:
            return None
        lines = (result.stderr or result.stdout).strip().splitlines() or ['This disk cannot be used.']
        return lines[-1].removeprefix('Error: ')

    def check_theme(self, project, ref):
        """None when that Penumbra revision has a theme for Mrrp or Mlem (project), else the reason."""
        result = self.run(self.installer, f'--check-{project.lower()}-theme', ref, timeout=120)
        if result.returncode == 0:
            return None
        lines = (result.stderr or result.stdout).strip().splitlines() or [f'Could not look for the {project} theme.']
        return lines[-1].removeprefix('Error: ')

    def check_packages(self, names):
        """(True, '') or (False, why): the names are looked up in the Arch repositories."""
        result = self.run(self.installer, '--check-packages', *names, timeout=300)
        return result.returncode == 0, (result.stderr or result.stdout).strip()

    def timezones(self):
        try:
            zones = self.run('timedatectl', 'list-timezones', '--no-pager').stdout.split()
        except OSError:
            zones = []
        if not zones:
            root = Path('/usr/share/zoneinfo')
            zones = sorted(str(p.relative_to(root)) for p in root.rglob('*')
                           if p.is_file() and '/' in str(p.relative_to(root))
                           and not str(p.relative_to(root)).startswith(('posix/', 'right/', 'Etc/')))
            zones.append('UTC')
        return zones

    def locales(self):
        """UTF-8 locales from /etc/locale.gen, or glibc's full list when that file was trimmed."""
        found = []
        for name in ('/etc/locale.gen', '/usr/share/i18n/SUPPORTED'):
            try:
                for line in Path(name).read_text().splitlines():
                    match = re.match(r'#?\s*([a-z]{2,3}_[A-Z]{2}\.UTF-8)\s+UTF-8\s*$', line)
                    if match:
                        found.append(match[1])
            except OSError:
                pass
        return sorted(dedupe(found)) or ['en_US.UTF-8']

    def keymaps(self):
        try:
            return self.run('localectl', 'list-keymaps', '--no-pager').stdout.split()
        except OSError:
            return []

    def layouts(self):
        """XKB layouts as (name, description), or [] when the ISO lacks xkeyboard-config."""
        layouts, section = [], None
        try:
            for line in Path('/usr/share/X11/xkb/rules/base.lst').read_text().splitlines():
                if line.startswith('!'):
                    section = line[1:].strip()
                elif section == 'layout' and line.strip():
                    name, _, description = line.strip().partition(' ')
                    layouts.append((name, description.strip()))
        except OSError:
            pass
        return layouts

    def graphics(self):
        try:
            return self.run('lspci', '-nn', '-d', '::03xx').stdout.strip().splitlines()
        except OSError:
            return []

    def online(self):
        try:
            return self.run('curl', '-fsSL', '--connect-timeout', '8', '--max-time', '20',
                            'https://archlinux.org/', '-o', '/dev/null', timeout=30).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def start_ntp(self):
        self.run('timedatectl', 'set-ntp', 'true')

    def clock_synced(self):
        result = self.run('timedatectl', 'show', '-p', 'NTPSynchronized', '--value')
        return result.stdout.strip() == 'yes'

    def load_keymap(self, keymap):
        try:
            self.run('loadkeys', keymap)
        except OSError:
            pass

    def wireless_devices(self):
        return sorted(p.parent.name for p in Path('/sys/class/net').glob('*/wireless'))

    def start_iwd(self):
        self.run('systemctl', 'start', 'iwd')

    def remote_refs(self, url):
        """(tags, branches) published at url."""
        env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0'}
        result = self.run('git', 'ls-remote', '--heads', '--tags', '--refs', url, timeout=40, env=env)
        if result.returncode != 0:
            raise OSError((result.stderr or 'git ls-remote failed').strip())
        tags, branches = [], []
        for line in result.stdout.splitlines():
            ref = line.partition('\t')[2]
            if ref.startswith('refs/tags/'):
                tags.append(ref.removeprefix('refs/tags/'))
            elif ref.startswith('refs/heads/'):
                branches.append(ref.removeprefix('refs/heads/'))
        return tags, branches

    def taken_names(self):
        return {entry.pw_name for entry in pwd.getpwall()} | {entry.gr_name for entry in grp.getgrall()}


class DemoSystem(System):
    """Invented disks and answers: --demo previews the interface on any machine."""
    demo = True

    def __init__(self):
        super().__init__(None)

    def disks(self):
        return [
            Disk('/dev/nvme0n1', 1024209543168, 'Samsung SSD 990 PRO 1TB', 'nvme', False,
                 [('/dev/nvme0n1p1', 314572800, 'vfat', 'SYSTEM'), ('/dev/nvme0n1p2', 1023000000000, 'ntfs', 'Windows')], None),
            Disk('/dev/sda', 256060514304, 'Crucial MX500', 'sata', False, [], None),
            Disk('/dev/sdb', 30752000000, 'SanDisk Ultra', 'usb', True,
                 [('/dev/sdb1', 1300000000, 'iso9660', 'ARCH_202612')],
                 'Disk or one of its children is mounted/in use (possibly the installer USB).'),
        ]

    def check_disk(self, path):
        return next(disk.problem for disk in self.disks() if disk.path == path)

    def check_theme(self, project, ref):
        # Penumbra's themes for Mrrp and Mlem came with v1.1.0.
        time.sleep(0.3)
        if RELEASE_RE.fullmatch(ref) and version_key(ref.removeprefix('v')) < version_key('1.1.0'):
            other = 'SDDM' if project == 'Mrrp' else 'Plymouth'
            return f'Penumbra {ref} has no theme for {project}. Choose a newer Penumbra revision, or {other}.'
        return None

    def check_packages(self, names):
        missing = [name for name in names if 'zz' in name]
        return (not missing, 'Not in the Arch repositories: ' + ' '.join(missing))

    def keymaps(self):
        return super().keymaps() or ['us', 'uk', 'fr', 'fr-latin9', 'de', 'de-latin1', 'es', 'it', 'dvorak']

    def graphics(self):
        return ['00:02.0 VGA compatible controller [0300]: Intel Corporation Raptor Lake-P [Iris Xe Graphics] [8086:a7a0]',
                '01:00.0 3D controller [0302]: NVIDIA Corporation AD107M [GeForce RTX 4060 Max-Q / Mobile] [10de:28e0]']

    def online(self):
        time.sleep(0.3)
        return True

    def start_ntp(self):
        pass

    def clock_synced(self):
        return True

    def load_keymap(self, keymap):
        pass

    def wireless_devices(self):
        return ['wlan0']

    def start_iwd(self):
        pass

    def taken_names(self):
        return {'root', 'bin', 'daemon', 'mail', 'ftp', 'http', 'nobody', 'dbus', 'wheel', 'users', 'audio', 'video'}

    def remote_refs(self, url):
        time.sleep(0.4)
        return ['v0.1.0', 'v0.2.0', 'v1.0.0', 'v1.1.0', 'v1.1.1'], ['main', 'mango-only', 'next']


# ─── Drawing ─────────────────────────────────────────────────────────────────

def wrap(text, width):
    lines = []
    for paragraph in text.split('\n'):
        if not paragraph.strip():
            lines.append('')
            continue
        indent = ' ' * (len(paragraph) - len(paragraph.lstrip(' ')))
        lines += textwrap.wrap(paragraph, max(10, width), subsequent_indent=indent) or ['']
    return lines


def scrolled(cursor, top, height, count):
    """The first visible row, keeping the cursor on screen."""
    if height <= 0:
        return 0
    top = min(top, cursor)
    if cursor >= top + height:
        top = cursor - height + 1
    return max(0, min(top, max(0, count - height)))


KEYS = {
    curses.KEY_UP: 'UP', curses.KEY_DOWN: 'DOWN', curses.KEY_LEFT: 'LEFT', curses.KEY_RIGHT: 'RIGHT',
    curses.KEY_PPAGE: 'PGUP', curses.KEY_NPAGE: 'PGDN', curses.KEY_HOME: 'HOME', curses.KEY_END: 'END',
    curses.KEY_ENTER: 'ENTER', curses.KEY_BACKSPACE: 'BACKSPACE', curses.KEY_DC: 'DELETE',
    curses.KEY_BTAB: 'BTAB', curses.KEY_F10: 'F10',
}


class Quit(Exception):
    pass


class UI:
    """Pages fill the screen; message, confirm and input boxes are drawn over the current page."""

    def __init__(self, screen, status=''):
        self.screen = screen
        self.status = status
        self.pages = []  # Draw functions of the open pages; boxes redraw the top one beneath them.
        screen.keypad(True)
        self.cursor(False)
        self.setup_colors()

    @staticmethod
    def cursor(visible):
        try:
            curses.curs_set(1 if visible else 0)
        except curses.error:
            pass

    def setup_colors(self):
        names = ('bar', 'accent', 'soft', 'dim', 'selected', 'warn', 'error', 'ok')
        self.attr = dict.fromkeys(names, curses.A_NORMAL)
        self.attr.update(bar=curses.A_REVERSE, selected=curses.A_REVERSE, accent=curses.A_BOLD,
                         warn=curses.A_BOLD, error=curses.A_BOLD, dim=curses.A_DIM)
        if not curses.has_colors():
            return
        curses.start_color()
        try:
            curses.use_default_colors()
            background = -1
        except curses.error:
            background = curses.COLOR_BLACK
        if curses.COLORS >= 256:
            pairs = {'bar': (16, 141), 'accent': (141, background), 'soft': (183, background),
                     'dim': (245, background), 'selected': (16, 183), 'warn': (215, background),
                     'error': (203, background), 'ok': (114, background)}
            dim_attr = 0
        else:
            pairs = {'bar': (curses.COLOR_BLACK, curses.COLOR_MAGENTA), 'accent': (curses.COLOR_MAGENTA, background),
                     'soft': (curses.COLOR_MAGENTA, background), 'dim': (curses.COLOR_WHITE, background),
                     'selected': (curses.COLOR_BLACK, curses.COLOR_WHITE), 'warn': (curses.COLOR_YELLOW, background),
                     'error': (curses.COLOR_RED, background), 'ok': (curses.COLOR_GREEN, background)}
            dim_attr = curses.A_DIM
        for number, (name, (fg, bg)) in enumerate(pairs.items(), 1):
            curses.init_pair(number, fg, bg)
            self.attr[name] = curses.color_pair(number)
        self.attr['dim'] |= dim_attr
        self.attr['accent'] |= curses.A_BOLD
        self.attr['bar'] |= curses.A_BOLD

    def size(self):
        return self.screen.getmaxyx()

    def put(self, y, x, text, attr=0, width=None):
        height, screen_width = self.size()
        if y < 0 or y >= height or x < 0 or x >= screen_width:
            return
        limit = screen_width - x if width is None else min(width, screen_width - x)
        try:
            self.screen.addstr(y, x, text[:max(0, limit)], attr)
        except curses.error:
            pass  # Writing the bottom-right cell moves the cursor off screen; the text is there.

    def fill(self, y, attr, x=0, width=None):
        self.put(y, x, ' ' * (self.size()[1] - x if width is None else width), attr)

    def box(self, y, x, height, width, title=''):
        border = self.attr['accent']
        for row in range(y + 1, y + height - 1):
            self.put(row, x + 1, ' ' * (width - 2))
        try:
            self.screen.attron(border)
            self.screen.hline(y, x + 1, curses.ACS_HLINE, width - 2)
            self.screen.hline(y + height - 1, x + 1, curses.ACS_HLINE, width - 2)
            self.screen.vline(y + 1, x, curses.ACS_VLINE, height - 2)
            self.screen.vline(y + 1, x + width - 1, curses.ACS_VLINE, height - 2)
            self.screen.addch(y, x, curses.ACS_ULCORNER)
            self.screen.addch(y, x + width - 1, curses.ACS_URCORNER)
            self.screen.addch(y + height - 1, x, curses.ACS_LLCORNER)
            self.screen.addch(y + height - 1, x + width - 1, curses.ACS_LRCORNER)
        except curses.error:
            pass
        finally:
            self.screen.attroff(border)
        if title:
            self.put(y, x + 2, f' {title} ', self.attr['accent'])

    def rule(self, y):
        try:
            self.screen.hline(y, 0, curses.ACS_HLINE, self.size()[1], self.attr['dim'])
        except curses.error:
            pass

    def frame(self, title='', hints=()):
        """Clear the screen and draw the title bar, the page title and the key hints."""
        self.screen.erase()
        height, width = self.size()
        self.fill(0, self.attr['bar'])
        self.put(0, 1, 'PENUMBRA', self.attr['bar'])
        self.put(0, 11, 'Arch Linux installer', self.attr['bar'] & ~curses.A_BOLD)
        if self.status and width > 50:
            self.put(0, width - len(self.status) - 2, self.status, self.attr['bar'] & ~curses.A_BOLD)
        if title:
            self.put(2, 2, title, self.attr['accent'])
        self.hints(hints)

    def hints(self, hints):
        height, width = self.size()
        x = 1
        for key, label in hints:
            if x + len(key) + len(label) + 3 > width:
                break
            self.put(height - 1, x, key, self.attr['soft'] | curses.A_BOLD)
            self.put(height - 1, x + len(key) + 1, label, self.attr['dim'])
            x += len(key) + len(label) + 4

    def redraw_page(self):
        if self.pages:
            self.pages[-1]()
        else:
            self.frame()

    def key(self):
        """The next key, as a name such as 'UP' or 'ENTER', or the typed character."""
        while True:
            height, width = self.size()
            if height < MIN_H or width < MIN_W:
                self.screen.erase()
                self.put(0, 0, f'Enlarge the terminal to {MIN_W}x{MIN_H} or more (now {width}x{height}).')
                self.screen.refresh()
            try:
                key = self.screen.get_wch()
            except curses.error:
                continue
            if key == curses.KEY_RESIZE:
                curses.update_lines_cols()
                height, width = self.size()
                if height >= MIN_H and width >= MIN_W:
                    return 'RESIZE'
                continue
            if height < MIN_H or width < MIN_W:
                continue
            if isinstance(key, int):
                if key in KEYS:
                    return KEYS[key]
                continue
            if key == '\x1b':
                return self.escape_sequence()
            special = {'\n': 'ENTER', '\r': 'ENTER', '\t': 'TAB', '\x7f': 'BACKSPACE',
                       '\x08': 'BACKSPACE', '\x15': 'CTRL_U', '\x01': 'HOME', '\x05': 'END'}
            if key in special:
                return special[key]
            if key.isprintable():
                return key

    def escape_sequence(self):
        """Esc alone, or an arrow key the terminal sent in the other cursor-key mode than its
        terminfo entry describes (ESC [ A instead of ESC O A, as some serial consoles do)."""
        names = {'A': 'UP', 'B': 'DOWN', 'C': 'RIGHT', 'D': 'LEFT', 'H': 'HOME', 'F': 'END'}
        self.screen.nodelay(True)
        try:
            follow = []
            for _ in range(2):
                try:
                    follow.append(self.screen.get_wch())
                except curses.error:
                    break
        finally:
            self.screen.nodelay(False)
        if len(follow) == 2 and follow[0] in ('[', 'O') and follow[1] in names:
            return names[follow[1]]
        for key in reversed(follow):
            try:
                curses.unget_wch(key) if isinstance(key, str) else curses.ungetch(key)
            except (curses.error, OverflowError):
                pass
        return 'ESC'

    # ── Boxes over the current page ──

    def message(self, title, text, kind='info'):
        """Show text until Enter or Esc; long text scrolls."""
        top = 0
        while True:
            self.redraw_page()
            height, width = self.size()
            box_w = min(76, width - 4)
            lines = wrap(text, box_w - 4)
            visible = min(len(lines), height - 8)
            box_h = visible + 4
            y, x = (height - box_h) // 2, (width - box_w) // 2
            self.box(y, x, box_h, box_w, title)
            attr = {'error': self.attr['error'], 'warn': self.attr['warn']}.get(kind, 0)
            top = max(0, min(top, len(lines) - visible))
            for row, line in enumerate(lines[top:top + visible]):
                self.put(y + 1 + row, x + 2, line, attr)
            more = ' Up/Down scroll ' if len(lines) > visible else ''
            self.put(y + box_h - 2, x + 2, more, self.attr['dim'])
            self.put(y + box_h - 2, x + box_w - 9, '[ OK ]', self.attr['selected'])
            self.screen.refresh()
            key = self.key()
            if key in ('ENTER', 'ESC', ' ', 'q'):
                return
            if key == 'UP':
                top -= 1
            elif key == 'DOWN':
                top += 1
            elif key == 'PGUP':
                top -= visible
            elif key == 'PGDN':
                top += visible

    def confirm(self, title, text, yes='Yes', no='No', default=False, kind='info'):
        choice = default
        while True:
            self.redraw_page()
            height, width = self.size()
            box_w = min(72, width - 4)
            lines = wrap(text, box_w - 4)[:height - 8]
            box_h = len(lines) + 5
            y, x = (height - box_h) // 2, (width - box_w) // 2
            self.box(y, x, box_h, box_w, title)
            attr = {'error': self.attr['error'], 'warn': self.attr['warn']}.get(kind, 0)
            for row, line in enumerate(lines):
                self.put(y + 1 + row, x + 2, line, attr)
            yes_label, no_label = f'[ {yes} ]', f'[ {no} ]'
            bx = x + box_w - len(yes_label) - len(no_label) - 4
            self.put(y + box_h - 2, bx, yes_label, self.attr['selected'] if choice else 0)
            self.put(y + box_h - 2, bx + len(yes_label) + 2, no_label, 0 if choice else self.attr['selected'])
            self.screen.refresh()
            key = self.key()
            if key in ('LEFT', 'RIGHT', 'TAB', 'BTAB', 'UP', 'DOWN'):
                choice = not choice
            elif key == 'ENTER':
                return choice
            elif key == 'ESC':
                return False
            elif key.lower() == yes[0].lower():
                return True
            elif key.lower() == no[0].lower():
                return False

    def busy(self, text):
        """Draw a waiting message; the caller then runs the slow step."""
        self.redraw_page()
        height, width = self.size()
        box_w = min(64, width - 4)
        lines = wrap(text, box_w - 4)
        y, x = (height - len(lines) - 2) // 2, (width - box_w) // 2
        self.box(y, x, len(lines) + 2, box_w)
        for row, line in enumerate(lines):
            self.put(y + 1 + row, x + 2, line)
        self.screen.refresh()

    def text_input(self, title, text, initial='', validate=None, max_length=400):
        """A one-line editor. Returns the value, or None for Esc."""
        value, position, error = initial, len(initial), ''
        try:
            while True:
                self.redraw_page()
                height, width = self.size()
                box_w = min(74, width - 4)
                lines = wrap(text, box_w - 4)[:max(1, height - 12)]
                errors = wrap(error, box_w - 4)[:3] if error else []
                box_h = len(lines) + len(errors) + 6
                y, x = (height - box_h) // 2, (width - box_w) // 2
                self.box(y, x, box_h, box_w, title)
                for row, line in enumerate(lines):
                    self.put(y + 1 + row, x + 2, line)
                field_y, field_x, field_w = y + len(lines) + 2, x + 2, box_w - 4
                start = max(0, position - field_w + 1)
                self.put(field_y, field_x, ' ' * field_w, self.attr['selected'])
                self.put(field_y, field_x, value[start:start + field_w], self.attr['selected'])
                for row, line in enumerate(errors):
                    self.put(field_y + 1 + row, x + 2, line, self.attr['error'])
                self.put(y + box_h - 2, x + 2, 'Enter accept   Esc cancel   Ctrl+U clear', self.attr['dim'])
                self.cursor(True)
                try:
                    self.screen.move(field_y, field_x + position - start)
                except curses.error:
                    pass
                self.screen.refresh()
                key = self.key()
                if key == 'ENTER':
                    value = value.strip()
                    position = min(position, len(value))
                    error = validate(value) if validate else None
                    if not error:
                        return value
                elif key == 'ESC':
                    return None
                elif key == 'BACKSPACE' and position:
                    value, position = value[:position - 1] + value[position:], position - 1
                elif key == 'DELETE':
                    value = value[:position] + value[position + 1:]
                elif key == 'LEFT':
                    position = max(0, position - 1)
                elif key == 'RIGHT':
                    position = min(len(value), position + 1)
                elif key == 'HOME':
                    position = 0
                elif key == 'END':
                    position = len(value)
                elif key == 'CTRL_U':
                    value, position = '', 0
                elif len(key) == 1 and len(value) < max_length:
                    value, position = value[:position] + key + value[position:], position + 1
                    error = ''
        finally:
            self.cursor(False)

    def external(self, args, banner=''):
        """Leave the interface to run an interactive program, then come back."""
        curses.def_prog_mode()
        curses.endwin()
        try:
            if banner:
                print(banner, flush=True)
            subprocess.call(args)
        except OSError as error:
            print(error)
            input('Press Enter to return to the installer.')
        finally:
            curses.reset_prog_mode()
            self.screen.clear()
            self.cursor(False)

    # ── Full pages ──

    def choose(self, title, options, current=None, intro='', radio=True):
        """Pick one option; each one's description shows below the list. None for Esc."""
        keys = [option.key for option in options]
        cursor = keys.index(current) if current in keys else 0
        top = 0

        def draw():
            nonlocal top
            self.frame(title, [('Up/Down', 'move'), ('Enter', 'choose'), ('Esc', 'back')])
            height, width = self.size()
            y = 4
            intro_lines = wrap(intro, width - 4)[:max(0, height - 14)] if intro else []
            for line in intro_lines:
                self.put(y, 2, line)
                y += 1
            if intro_lines:
                y += 1
            option = options[cursor]
            desc = wrap(option.desc + (f'\n\nUnavailable: {option.disabled}' if option.disabled else ''), width - 4)
            desc_h = max(2, min(len(desc), height - y - len(options) - 4, 9))
            list_h = max(1, height - y - desc_h - 3)
            top = scrolled(cursor, top, list_h, len(options))
            for row, index in enumerate(range(top, min(len(options), top + list_h))):
                item = options[index]
                mark = ('(*) ' if item.key == current else '( ) ') if radio else '  '
                attr = self.attr['dim'] if item.disabled else 0
                if index == cursor:
                    self.fill(y + row, self.attr['selected'], 1, width - 2)
                    attr = self.attr['selected']
                self.put(y + row, 2, f' {mark}{item.label}', attr, width - 4)
            self.rule(height - desc_h - 2)
            attr = self.attr['warn'] if option.disabled else self.attr['soft']
            for row, line in enumerate(desc[:desc_h]):
                self.put(height - desc_h - 1 + row, 2, line, attr)

        self.pages.append(draw)
        try:
            while True:
                draw()
                self.screen.refresh()
                key = self.key()
                if key in ('UP', 'k'):
                    cursor = (cursor - 1) % len(options)
                elif key in ('DOWN', 'j', 'TAB'):
                    cursor = (cursor + 1) % len(options)
                elif key in ('HOME', 'PGUP'):
                    cursor = 0
                elif key in ('END', 'PGDN'):
                    cursor = len(options) - 1
                elif key == 'ENTER':
                    if options[cursor].disabled:
                        self.message('Unavailable', options[cursor].disabled, 'warn')
                    else:
                        return options[cursor].key
                elif key == 'ESC':
                    return None
        finally:
            self.pages.pop()

    def pick(self, title, items, current=None, intro='', custom=None):
        """Search a long list: typing filters it. items are (key, label); custom is
        (label, function) for a first row that asks for a value instead. None for Esc."""
        query, cursor, top = '', 0, 0
        custom_row = (None, custom[0]) if custom else None

        def rows():
            words = query.lower().split()
            found = [item for item in items if all(w in item[0].lower() or w in item[1].lower() for w in words)]
            if words:
                # fr before dvorak-ca-fr: an exact name, then names starting with the search.
                first = words[0]
                found.sort(key=lambda item: (item[0].lower() != first, not item[0].lower().startswith(first)))
            return ([custom_row] if custom_row else []) + found

        visible = rows()
        for index, (key, _) in enumerate(visible):
            if key == current:
                cursor = index

        def draw():
            nonlocal top
            hints = [('Type', 'search'), ('Up/Down', 'move'), ('Enter', 'choose'), ('Esc', 'clear/back')]
            self.frame(title, hints)
            height, width = self.size()
            y = 3
            if intro:
                for line in wrap(intro, width - 4)[:3]:
                    self.put(y, 2, line, self.attr['dim'])
                    y += 1
            y += 1
            self.put(y, 2, 'Search: ', self.attr['accent'])
            self.put(y, 10, query + '_', self.attr['soft'])
            self.put(y, width - 16, f'{len(visible) - bool(custom_row):>5} matches', self.attr['dim'])
            y += 2
            list_h = height - y - 2
            top = scrolled(cursor, top, list_h, len(visible))
            for row, index in enumerate(range(top, min(len(visible), top + list_h))):
                key, label = visible[index]
                mark = '(*) ' if key == current and key is not None else '    '
                attr = self.attr['accent'] if key is None else 0
                if index == cursor:
                    self.fill(y + row, self.attr['selected'], 1, width - 2)
                    attr = self.attr['selected']
                self.put(y + row, 2, f' {mark}{label}', attr, width - 4)
            if not visible:
                self.put(y, 4, 'Nothing matches. Backspace edits the search.', self.attr['dim'])

        self.pages.append(draw)
        try:
            while True:
                draw()
                self.screen.refresh()
                key = self.key()
                if key == 'UP':
                    cursor = max(0, cursor - 1)
                elif key == 'DOWN':
                    cursor = min(len(visible) - 1, cursor + 1)
                elif key == 'PGUP':
                    cursor = max(0, cursor - (self.size()[0] - 10))
                elif key == 'PGDN':
                    cursor = min(len(visible) - 1, cursor + (self.size()[0] - 10))
                elif key == 'ENTER' and visible:
                    chosen = visible[cursor][0]
                    if chosen is None:
                        value = custom[1]()
                        if value is not None:
                            return value
                    else:
                        return chosen
                elif key == 'ESC':
                    if not query:
                        return None
                    query, cursor = '', 0
                elif key == 'BACKSPACE':
                    query, cursor = query[:-1], 0
                elif key == 'CTRL_U':
                    query, cursor = '', 0
                elif len(key) == 1:
                    query, cursor = query + key, 0
                else:
                    continue
                visible = rows()
                cursor = max(0, min(cursor, len(visible) - 1))
        finally:
            self.pages.pop()

    def checklist(self, title, intro, rows, selected):
        """Toggle items of `selected` in place. rows are ('header', text), ('item', key, label,
        desc) or ('action', key, label, desc). Returns an action's key, or None when done."""
        movable = [index for index, row in enumerate(rows) if row[0] != 'header']
        position, top = 0, 0

        def draw():
            nonlocal top
            hints = [('Space', 'toggle'), ('Enter', 'toggle/open'), ('Esc', 'done')]
            self.frame(f'{title}  ({sum(1 for row in rows if row[0] == "item" and row[1] in selected)} selected)', hints)
            height, width = self.size()
            y = 4
            for line in wrap(intro, width - 4)[:4]:
                self.put(y, 2, line, self.attr['dim'])
                y += 1
            y += 1
            list_h = height - y - 4
            cursor = movable[position]
            top = scrolled(cursor, top, list_h, len(rows))
            for row_y, index in enumerate(range(top, min(len(rows), top + list_h))):
                row = rows[index]
                if row[0] == 'header':
                    self.put(y + row_y, 2, row[1], self.attr['accent'])
                    continue
                kind, key, label, desc = row
                mark = ('[x] ' if key in selected else '[ ] ') if kind == 'item' else '  > '
                attr = 0
                if index == cursor:
                    self.fill(y + row_y, self.attr['selected'], 1, width - 2)
                    attr = self.attr['selected']
                self.put(y + row_y, 3, f'{mark}{label}', attr, 28)
                self.put(y + row_y, 32, desc, attr if index == cursor else self.attr['dim'], width - 34)
            self.rule(height - 3)
            if rows[cursor][0] == 'item':
                self.put(height - 2, 2, 'Packages: ' + rows[cursor][1], self.attr['soft'])

        self.pages.append(draw)
        try:
            while True:
                draw()
                self.screen.refresh()
                key = self.key()
                row = rows[movable[position]]
                if key in ('UP', 'k'):
                    position = max(0, position - 1)
                elif key in ('DOWN', 'j'):
                    position = min(len(movable) - 1, position + 1)
                elif key in ('HOME', 'PGUP'):
                    position = 0
                elif key in ('END', 'PGDN'):
                    position = len(movable) - 1
                elif key in (' ', 'ENTER') and row[0] == 'item':
                    selected.symmetric_difference_update({row[1]})
                elif key == 'ENTER' and row[0] == 'action':
                    return row[1]
                elif key in ('ESC', 'q', 'F10'):
                    return None
        finally:
            self.pages.pop()

    def text_page(self, title, lines, hints):
        """Scrollable text; lines are (text, attribute name). True for Enter, False for Esc."""
        top = 0

        def draw():
            nonlocal top
            self.frame(title, hints)
            height, width = self.size()
            view = height - 6
            top = max(0, min(top, len(lines) - view))
            for row, (text, attr) in enumerate(lines[top:top + view]):
                self.put(4 + row, 2, text, self.attr.get(attr, 0), width - 4)
            if len(lines) > view:
                self.put(height - 2, width - 22, f'Up/Down scroll {top + 1}-{min(len(lines), top + view)}/{len(lines)}', self.attr['dim'])

        self.pages.append(draw)
        try:
            while True:
                draw()
                self.screen.refresh()
                key = self.key()
                if key == 'ENTER':
                    return True
                if key == 'ESC':
                    return False
                if key == 'UP':
                    top -= 1
                elif key == 'DOWN':
                    top += 1
                elif key == 'PGUP':
                    top -= self.size()[0] - 7
                elif key == 'PGDN':
                    top += self.size()[0] - 7
        finally:
            self.pages.pop()


# ─── The installer's pages ───────────────────────────────────────────────────

Row = namedtuple('Row', 'kind key label value attention help', defaults=('', '', '', False, ''))


class App:
    def __init__(self, ui, system, args):
        self.ui, self.system, self.args = ui, system, args
        self.gpu = dict(intel=False, amd=False, nvidia=False)
        for part in (args.gpu or '').split(','):
            name, _, value = part.partition('=')
            if name in self.gpu:
                self.gpu[name] = value == '1'
        self.projects = {
            'PENUMBRA_REF': Project('PENUMBRA_REF', 'Penumbra', args.penumbra_url, args.release_tag, False),
            'PAWTH_REF': Project('PAWTH_REF', 'Pawth', args.pawth_url, args.pawth_tag, True),
            'CATNIP_REF': Project('CATNIP_REF', 'Catnip', args.catnip_url, args.catnip_tag, False),
            'MRRP_REF': Project('MRRP_REF', 'Mrrp', args.mrrp_url, args.mrrp_tag, False),
            'MLEM_REF': Project('MLEM_REF', 'Mlem', args.mlem_url, args.mlem_tag, False),
        }
        self.s = {
            'DISK': '', 'ROOT_FS': 'ext4', 'SNAPSHOTS': 'no', 'SWAP_MODE': 'partition', 'SWAP_GIB': '8',
            'KERNEL': 'linux', 'BOOTLOADER': 'refind', 'SPLASH': 'plymouth',
            'GPU_NVIDIA_DRIVER': '' if self.gpu['nvidia'] else 'none',
            'GPU_VIDEO_ACCEL': 'yes', 'SOF_FIRMWARE': 'yes', 'PRINTING': 'no',
            'TIMEZONE': 'UTC', 'LOCALE': 'en_US.UTF-8', 'KEYMAP': 'us', 'LAYOUT': 'us',
            'HOSTNAME': 'penumbra', 'DESKTOP_USER': '', 'SUDO_USER_ENABLED': 'yes',
            'LOGIN_SHELL': 'fish', 'GREETER': 'sddm', 'FILE_MANAGER': 'pawth', 'EDITOR_CONFIG': 'yes',
            'EXTRA_PACKAGES': '',
            'PENUMBRA_REF': args.penumbra_ref or args.release_tag,
            'PAWTH_REF': args.pawth_ref or args.pawth_tag,
            'CATNIP_REF': args.catnip_ref or args.catnip_tag,
            'MRRP_REF': args.mrrp_ref or args.mrrp_tag,
            'MLEM_REF': args.mlem_ref or args.mlem_tag,
        }
        self.disk = None
        self.layout_follows_keymap = True
        self.packages = set()
        self.custom_packages = []
        self.cache = {}
        self.cursor, self.top = 1, 0

    def cached(self, name, function):
        if name not in self.cache:
            self.cache[name] = function()
        return self.cache[name]

    # ── Values shown in the menu ──

    def extra_packages(self):
        names = [name for key in PACKAGE_ITEMS if key in self.packages for name in key.split()]
        return dedupe(names + self.custom_packages)

    def ref_label(self, key):
        project, ref = self.projects[key], self.s[key]
        if ref == project.release:
            return f'{"Release" if RELEASE_RE.fullmatch(ref) else "Branch"} {ref} (default)'
        if COMMIT_RE.fullmatch(ref):
            return f'Commit {ref[:10]}'
        return ref

    def disk_label(self):
        if not self.s['DISK']:
            return 'choose a disk'
        if self.disk:
            return f'{self.disk.path}  {human_size(self.disk.size)}  {self.disk.model}'.rstrip()
        return self.s['DISK']

    def gpu_label(self):
        names = [name for name, key in (('Intel', 'intel'), ('AMD', 'amd'), ('NVIDIA', 'nvidia')) if self.gpu[key]]
        return ', '.join(names) or 'no Intel, AMD or NVIDIA GPU'

    def snapshot_label(self):
        if self.s['ROOT_FS'] != 'btrfs':
            return 'needs btrfs'
        if self.s['SNAPSHOTS'] != 'yes':
            return 'off'
        return 'snapper + Catnip boot menu' if self.s['BOOTLOADER'] == 'catnip' else 'snapper (no boot menu)'

    def rows(self):
        s, label = self.s, lambda options, key: next((o.label for o in options if o.key == key), key)
        pawth_used, catnip_used = s['FILE_MANAGER'] == 'pawth', s['BOOTLOADER'] == 'catnip'
        mrrp_used, mlem_used = s['GREETER'] == 'mrrp', s['SPLASH'] == 'mlem'
        swap = {'partition': f'{s["SWAP_GIB"]} GiB partition', 'zram': 'zram (in memory)', 'none': 'none'}[s['SWAP_MODE']]
        on_off = lambda key, on='on', off='off': on if s[key] == 'yes' else off
        package_names = self.extra_packages()
        rows = [
            Row('section', label='Disk'),
            Row('item', 'DISK', 'Installation disk', self.disk_label(), not s['DISK'],
                'The whole disk is erased: every partition and operating system on it. You confirm '
                'by typing its name after the sources have been downloaded.'),
            Row('item', 'ROOT_FS', 'Root filesystem', 'Btrfs (zstd, subvolumes)' if s['ROOT_FS'] == 'btrfs' else 'ext4',
                help='ext4 is simple and mature. Btrfs adds compression, subvolumes and snapshots.'),
            Row('item', 'SNAPSHOTS', 'Snapshots', self.snapshot_label(),
                help='Snapper snapshots of / every hour and before and after each pacman transaction '
                     '(snap-pac). Catnip can boot them from its menu.'),
            Row('item', 'SWAP', 'Swap', swap,
                help='A swap partition of the size you choose, compressed swap in RAM (zram), or none.'),
            Row('section', label='System'),
            Row('item', 'KERNEL', 'Kernel', s['KERNEL'], help='linux, linux-lts or linux-zen, with matching NVIDIA modules when needed.'),
            Row('item', 'BOOTLOADER', 'Boot loader', label(BOOTLOADERS, s['BOOTLOADER']),
                help='rEFInd, GRUB, Limine or Catnip, each with the Penumbra theme and a console recovery entry.'),
            Row('item', 'SPLASH', 'Boot splash', label(SPLASHES, s['SPLASH']),
                help='What the screen shows between the boot menu and the login screen: Plymouth or Mlem, '
                     'with the Penumbra theme, or nothing.'),
            Row('item', 'TIMEZONE', 'Timezone', s['TIMEZONE'], help='The clock\'s timezone, such as Europe/Paris.'),
            Row('item', 'LOCALE', 'Language (locale)', s['LOCALE'], help='Language and formats for dates, numbers and messages.'),
            Row('item', 'KEYMAP', 'Console keyboard', s['KEYMAP'],
                help='The text console keymap, used for passwords at boot. Choosing one also switches this installer\'s keyboard.'),
            Row('item', 'HOSTNAME', 'Hostname', s['HOSTNAME'], help='The computer\'s name on the network.'),
            Row('section', label='Drivers and hardware'),
            Row('item', 'GPU_INFO', 'Detected graphics', self.gpu_label(),
                help='Display controllers found by the ISO. Mesa and Vulkan drivers, with their 32-bit libraries for Steam and Wine, follow the vendors.'),
        ]
        if self.gpu['nvidia']:
            rows.append(Row('item', 'GPU_NVIDIA_DRIVER', 'NVIDIA driver',
                            label(NVIDIA_DRIVERS, s['GPU_NVIDIA_DRIVER']).split(' (')[0] if s['GPU_NVIDIA_DRIVER'] else 'choose a driver',
                            not s['GPU_NVIDIA_DRIVER'],
                            'There is no automatic choice: the open driver needs a Turing or newer card.'))
        rows += [
            Row('item', 'GPU_VIDEO_ACCEL', 'Video decoding', on_off('GPU_VIDEO_ACCEL', 'hardware (VA-API)'),
                help='Hardware video decoding drivers, for smoother video with less power.'),
            Row('item', 'SOF_FIRMWARE', 'Audio firmware', on_off('SOF_FIRMWARE', 'sof-firmware'),
                help='Firmware most laptops from 2018 on need for their built-in speakers and microphones.'),
            Row('item', 'PRINTING', 'Printing', on_off('PRINTING', 'CUPS'), help='CUPS, a PDF printer and a printer settings app.'),
            Row('section', label='Account'),
            Row('item', 'DESKTOP_USER', 'Username', s['DESKTOP_USER'] or 'choose a name', not s['DESKTOP_USER'],
                'Your account. Its password and root\'s are asked during the installation, never stored.'),
            Row('item', 'SUDO_USER_ENABLED', 'Administrator (sudo)', on_off('SUDO_USER_ENABLED', 'yes, with password', 'no, root only'),
                help='Whether your account can run commands as root with sudo and its own password.'),
            Row('item', 'LOGIN_SHELL', 'Login shell', s['LOGIN_SHELL'], help='fish with Penumbra\'s prompt, or bash.'),
            Row('section', label='Desktop'),
            Row('item', 'LAYOUT', 'Desktop keyboard', s['LAYOUT'], help='The keyboard layout of the desktop and the login screen, such as fr or us,fr.'),
            Row('item', 'GREETER', 'Login screen', label(GREETERS, s['GREETER']),
                help='Where you sign in, with the Penumbra theme: SDDM or Mrrp.'),
            Row('item', 'FILE_MANAGER', 'File manager', label(FILE_MANAGERS, s['FILE_MANAGER']),
                help='Opened by Super+E and for folders: Pawth or Dolphin.'),
            Row('item', 'EDITOR_CONFIG', 'Neovim setup', on_off('EDITOR_CONFIG', 'Penumbra Neovim', 'not installed'),
                help='Penumbra\'s Neovim configuration, with language servers and plugins (penumbra-editor).'),
            Row('item', 'PACKAGES', 'Additional packages',
                f'{len(package_names)}: {" ".join(package_names)}' if package_names else 'none',
                help='Apps from the Arch repositories. Penumbra themes the ones it has colours for.'),
            Row('section', label='Sources'),
            Row('item', 'PENUMBRA_REF', 'Penumbra', self.ref_label('PENUMBRA_REF'),
                help=f'The desktop\'s revision: a release, a branch or a tag of {self.args.penumbra_url}'),
            Row('item', 'PAWTH_REF', 'Pawth', self.ref_label('PAWTH_REF') if pawth_used else 'not used (Dolphin)',
                help=f'The file manager\'s revision: a branch, a tag or a commit of {self.args.pawth_url}'),
            Row('item', 'CATNIP_REF', 'Catnip', self.ref_label('CATNIP_REF') if catnip_used else 'not used',
                help=f'The boot manager\'s revision: a branch or a tag of {self.args.catnip_url}'),
            Row('item', 'MRRP_REF', 'Mrrp', self.ref_label('MRRP_REF') if mrrp_used else 'not used (SDDM)',
                help=f'The login screen\'s revision: a branch or a tag of {self.args.mrrp_url}'),
            Row('item', 'MLEM_REF', 'Mlem', self.ref_label('MLEM_REF') if mlem_used else 'not used',
                help=f'The boot splash\'s revision: a branch or a tag of {self.args.mlem_url}'),
            Row('section'),
            Row('action', 'INSTALL', 'Review and install',
                help='Check the settings, then continue to the download and the disk-erasure confirmation.'),
            Row('action', 'QUIT', 'Quit without installing', help='Nothing has been changed on any disk.'),
        ]
        return rows

    # ── Main menu ──

    def draw_menu(self):
        rows = self.rows()
        self.ui.frame('', [('Up/Down', 'move'), ('Enter', 'change'), ('I', 'install'), ('Q', 'quit')])
        height, width = self.ui.size()
        list_top, help_h = 2, 3
        list_h = height - list_top - help_h - 2
        self.cursor = min(self.cursor, len(rows) - 1)
        self.top = scrolled(self.cursor, self.top, list_h, len(rows))
        if self.top == 1 and self.cursor < list_h:
            self.top = 0  # Keep the first section's title in view.
        value_x = min(28, width // 3)
        for row_y, index in enumerate(range(self.top, min(len(rows), self.top + list_h))):
            row, y = rows[index], list_top + row_y
            if row.kind == 'section':
                self.ui.put(y, 2, row.label, self.ui.attr['accent'])
                continue
            selected = index == self.cursor
            if selected:
                self.ui.fill(y, self.ui.attr['selected'], 1, width - 2)
            base = self.ui.attr['selected'] if selected else 0
            if row.kind == 'action':
                self.ui.put(y, 4, f'> {row.label}', base | (0 if selected else self.ui.attr['accent']))
                continue
            if row.attention:
                self.ui.put(y, 2, '!', base | (0 if selected else self.ui.attr['warn']) | curses.A_BOLD)
            self.ui.put(y, 4, row.label, base, value_x - 5)
            unused = row.value.startswith('not used') or row.value == 'needs btrfs'
            value_attr = base if selected else (self.ui.attr['warn'] if row.attention else
                                                self.ui.attr['dim'] if unused else self.ui.attr['soft'])
            self.ui.put(y, value_x, row.value, value_attr, width - value_x - 2)
        if self.top + list_h < len(rows):
            self.ui.put(list_top + list_h - 1, width - 4, 'v', self.ui.attr['dim'])
        if self.top > 0:
            self.ui.put(list_top, width - 4, '^', self.ui.attr['dim'])
        self.ui.rule(height - help_h - 2)
        for row_y, line in enumerate(wrap(rows[self.cursor].help, width - 4)[:help_h]):
            self.ui.put(height - help_h - 1 + row_y, 2, line, self.ui.attr['dim'])

    def run(self):
        self.ui.pages.append(self.draw_menu)
        self.connect()
        while True:
            rows = self.rows()
            selectable = [index for index, row in enumerate(rows) if row.kind != 'section']
            if self.cursor not in selectable:
                self.cursor = min(selectable, key=lambda index: abs(index - self.cursor))
            self.draw_menu()
            self.ui.screen.refresh()
            key = self.ui.key()
            position = selectable.index(self.cursor)
            if key in ('UP', 'k'):
                self.cursor = selectable[max(0, position - 1)]
            elif key in ('DOWN', 'j'):
                self.cursor = selectable[min(len(selectable) - 1, position + 1)]
            elif key == 'PGUP':
                self.cursor = selectable[max(0, position - 10)]
            elif key == 'PGDN':
                self.cursor = selectable[min(len(selectable) - 1, position + 10)]
            elif key == 'HOME':
                self.cursor = selectable[0]
            elif key == 'END':
                self.cursor = selectable[-1]
            elif key in ('i', 'I', 'F10'):
                result = self.install()
                if result:
                    return result
            elif key in ('q', 'Q', 'ESC'):
                self.quit()
            elif key == 'ENTER':
                row = rows[self.cursor]
                if row.key == 'INSTALL':
                    result = self.install()
                    if result:
                        return result
                elif row.key == 'QUIT':
                    self.quit()
                else:
                    getattr(self, 'edit_' + row.key.lower())()

    def quit(self):
        if self.ui.confirm('Quit', 'Leave the installer? Nothing has been changed on any disk.', 'Quit', 'Stay'):
            raise Quit

    # ── Network and clock ──

    def connect(self):
        while True:
            self.ui.busy('Checking the internet connection...')
            if self.system.online():
                break
            devices = self.system.wireless_devices()
            device = devices[0] if devices else 'wlan0'
            choice = self.ui.choose('No internet connection', [
                Option('wifi', 'Connect to Wi-Fi with iwctl',
                       f'Opens iwctl. Type, one line at a time:\n  station {device} scan\n'
                       f'  station {device} get-networks\n  station {device} connect YOUR_NETWORK\n  exit\n'
                       'iwctl asks for the Wi-Fi password itself. Wireless devices: '
                       + (', '.join(devices) or 'none found')),
                Option('shell', 'Open a shell', 'For other network or clock repairs. Type exit to come back.'),
                Option('retry', 'Retry', 'Check the connection again, for example after plugging in Ethernet.'),
                Option('quit', 'Quit', 'Leave the installer. Nothing has been changed.'),
            ], intro='There is no working HTTPS connection to archlinux.org: the network, the DNS or '
                     'the clock may be wrong. Plug in an Ethernet cable, or:', radio=False)
            if choice == 'wifi':
                self.system.start_iwd()
                self.ui.external(['iwctl'], f'iwctl: station {device} scan, station {device} get-networks, '
                                             f'station {device} connect YOUR_NETWORK, then exit.')
            elif choice == 'shell':
                self.ui.external(['bash', '--noprofile', '--norc'], 'Repair shell. Type exit to return to the installer.')
            elif choice in (None, 'quit'):
                self.quit()
        self.ui.status = 'DEMO - nothing will be installed' if self.system.demo else 'online'
        self.system.start_ntp()
        deadline = time.monotonic() + 20
        while not self.system.clock_synced():
            now = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())
            if time.monotonic() > deadline:
                if self.ui.confirm('Clock', f'The clock is not synchronized yet. UTC time now: {now}\n\n'
                                   'Package signatures and HTTPS need a correct clock. Is this time right?',
                                   'Continue', 'Wait'):
                    break
                deadline = time.monotonic() + 20
            self.ui.busy(f'Waiting for time synchronization... (UTC {now})')
            time.sleep(1)

    # ── Editors, one per menu row ──

    def edit_disk(self):
        self.ui.busy('Looking for disks...')
        disks = self.system.disks()
        if not disks:
            self.ui.message('No disks', 'No disk was found. Check the firmware storage settings (AHCI/RAID) and cables.', 'error')
            return
        options = []
        for disk in disks:
            contents = '\n'.join(f'  {path:<16} {human_size(size):>10}  {fstype or "unknown":<9} {label}'
                                 for path, size, fstype, label in disk.children) or '  no partitions'
            details = ', '.join(part for part in (disk.tran.upper(), 'removable' if disk.removable else '') if part)
            problem = disk.problem
            if not problem and not disk_fits(disk.size, 0):
                problem = f'Too small: Penumbra needs more than {MIN_ROOT_GIB + 1} GiB.'
            options.append(Option(disk.path, f'{disk.path:<14} {human_size(disk.size):>10}  {disk.model or "unknown model"}',
                                  f'{details or "Disk"}. Contents:\n{contents}\nAll of it will be erased.', problem))
        choice = self.ui.choose('Installation disk', options, self.s['DISK'],
                                'Penumbra erases the WHOLE disk you choose. Disks in use, such as the USB '
                                'stick running this installer, cannot be chosen.')
        if choice:
            self.s['DISK'] = choice
            self.disk = next(disk for disk in disks if disk.path == choice)
            if self.s['SWAP_MODE'] == 'partition' and swap_error(self.s['SWAP_GIB'], self.disk.size):
                self.s['SWAP_GIB'] = str(max(1, min(8, max_swap_gib(self.disk.size))))
                self.ui.message('Swap', f'The swap partition was set to {self.s["SWAP_GIB"]} GiB to fit this disk.', 'warn')

    def edit_root_fs(self):
        choice = self.ui.choose('Root filesystem', FILESYSTEMS, self.s['ROOT_FS'])
        if choice and choice != self.s['ROOT_FS']:
            self.s['ROOT_FS'] = choice
            self.s['SNAPSHOTS'] = 'yes' if choice == 'btrfs' else 'no'

    def edit_snapshots(self):
        if self.s['ROOT_FS'] != 'btrfs':
            self.ui.message('Snapshots', 'Snapshots need a Btrfs root filesystem. Choose Btrfs first.', 'warn')
            return
        catnip = self.s['BOOTLOADER'] == 'catnip'
        boot = ('Catnip lists them under its entry: press S to boot one, read-only, with an overlay '
                'that forgets every change at reboot; catnipctl rollback makes one the system again.'
                if catnip else 'Booting a snapshot from the menu needs Catnip; with this boot loader, '
                'restore files from /.snapshots or roll back from the ISO.')
        choice = self.ui.choose('Snapshots', yes_no(
            'Snapper snapshots', 'Snapper snapshots / hourly (keeping 5 hourly, 7 daily, 2 weekly) and '
            'snap-pac takes one before and after each pacman transaction. Your home folder is a '
            'separate subvolume and is not rolled back. ' + boot,
            'No snapshots', 'The @snapshots subvolume is still created, so snapper can be set up later.'),
            self.s['SNAPSHOTS'])
        if choice:
            self.s['SNAPSHOTS'] = choice

    def edit_swap(self):
        choice = self.ui.choose('Swap', SWAP_MODES, self.s['SWAP_MODE'])
        if not choice:
            return
        if choice == 'partition':
            size = self.disk.size if self.disk else None
            limit = f' (at most {max_swap_gib(size)} on this disk)' if size else ''
            value = self.ui.text_input('Swap partition', f'Swap size in whole GiB{limit}. 8 suits most '
                                       'machines; hibernation needs at least the RAM size and its own setup.',
                                       self.s['SWAP_GIB'], lambda text: swap_error(text, size))
            if value is None:
                return
            self.s['SWAP_GIB'] = value
        self.s['SWAP_MODE'] = choice

    def edit_kernel(self):
        self.s['KERNEL'] = self.ui.choose('Kernel', KERNELS, self.s['KERNEL']) or self.s['KERNEL']

    def edit_bootloader(self):
        choice = self.ui.choose('Boot loader', BOOTLOADERS, self.s['BOOTLOADER'],
                                'Each gets the Penumbra theme, a graphical entry with the boot splash, '
                                'a console recovery entry and a copy at the firmware\'s fallback path.')
        if choice:
            self.s['BOOTLOADER'] = choice

    def edit_splash(self):
        choice = self.ui.choose('Boot splash', SPLASHES, self.s['SPLASH'],
                                'Shown from the boot menu to the login screen.')
        if choice:
            self.s['SPLASH'] = choice

    def edit_timezone(self):
        zones = self.cached('timezones', self.system.timezones)
        choice = self.ui.pick('Timezone', [(zone, zone) for zone in zones], self.s['TIMEZONE'],
                              'Type part of a city or region, such as paris or america/new.')
        if choice:
            self.s['TIMEZONE'] = choice

    def edit_locale(self):
        locales = self.cached('locales', self.system.locales)
        choice = self.ui.pick('Language (locale)', [(name, name) for name in locales], self.s['LOCALE'],
                              'UTF-8 locales. en_US.UTF-8 is always generated too.')
        if choice:
            self.s['LOCALE'] = choice

    def edit_keymap(self):
        keymaps = self.cached('keymaps', self.system.keymaps)
        if keymaps:
            choice = self.ui.pick('Console keyboard', [(name, name) for name in keymaps], self.s['KEYMAP'],
                                  'For example fr, de-latin1, uk or us. The installer switches to it at once.')
        else:
            choice = self.ui.text_input('Console keyboard', 'Console keymap, for example fr or de-latin1.',
                                        self.s['KEYMAP'], lambda v: None if KEYMAP_RE.fullmatch(v) else 'Invalid keymap name.')
        if not choice:
            return
        self.s['KEYMAP'] = choice
        self.system.load_keymap(choice)
        layouts = [name for name, _ in self.cached('layouts', self.system.layouts)]
        guess = guess_layout(choice, layouts)
        if self.layout_follows_keymap and guess:
            self.s['LAYOUT'] = guess

    def edit_hostname(self):
        value = self.ui.text_input('Hostname', 'The computer\'s name on the network.', self.s['HOSTNAME'], hostname_error)
        if value:
            self.s['HOSTNAME'] = value

    def edit_gpu_info(self):
        lines = self.system.graphics() or ['lspci found no display controller.']
        self.ui.message('Detected graphics', '\n'.join(lines) + '\n\nDrivers: Mesa with Vulkan'
                        + (', Intel Vulkan' if self.gpu['intel'] else '') + (', AMD Vulkan' if self.gpu['amd'] else '')
                        + ('; the NVIDIA driver you choose' if self.gpu['nvidia'] else '')
                        + '. Only hardware the ISO sees is detected: a VM needs GPU passthrough.')

    def edit_gpu_nvidia_driver(self):
        choice = self.ui.choose('NVIDIA driver', NVIDIA_DRIVERS, self.s['GPU_NVIDIA_DRIVER'] or None,
                                'Applies to every NVIDIA GPU in this machine. The installer detects vendors, '
                                'not GPU generations. On hybrid laptops both GPUs stay available.')
        if choice == 'open' and not self.ui.confirm('NVIDIA open driver', 'Are ALL your NVIDIA cards Turing or '
                                                     'newer, supported by nvidia-open? (GTX 16, RTX 20 series or later)',
                                                     default=False, kind='warn'):
            return
        if choice:
            self.s['GPU_NVIDIA_DRIVER'] = choice

    def edit_yes_no(self, key, title, options):
        self.s[key] = self.ui.choose(title, options, self.s[key]) or self.s[key]

    def edit_gpu_video_accel(self):
        drivers = ['intel-media-driver (Intel Broadwell, 2014, and newer)'] if self.gpu['intel'] else []
        if self.s['GPU_NVIDIA_DRIVER'] == 'open':
            drivers.append('libva-nvidia-driver')
        self.edit_yes_no('GPU_VIDEO_ACCEL', 'Video decoding', yes_no(
            'Hardware video decoding', 'Installs libva-utils (vainfo)' + (' and ' + ', '.join(drivers) if drivers else '')
            + '. AMD and Nouveau decode through Mesa without anything more.',
            'Software decoding only', 'Video is decoded by the processor.'))

    def edit_sof_firmware(self):
        self.edit_yes_no('SOF_FIRMWARE', 'Laptop audio firmware', yes_no(
            'Install sof-firmware', 'Sound Open Firmware, needed by the built-in audio of most laptops '
            'with Intel processors from 2018 on. Harmless elsewhere.',
            'Skip it', 'Desktop machines with a separate sound card or USB audio do not need it.'))

    def edit_printing(self):
        self.edit_yes_no('PRINTING', 'Printing', yes_no(
            'Printing support', 'CUPS (started when a program prints), a PDF printer and the printer '
            'settings app. Network printers may also need avahi and nss-mdns.',
            'No printing', 'Add cups later with pacman if needed.'))

    def edit_desktop_user(self):
        taken = self.cached('names', self.system.taken_names)
        value = self.ui.text_input('Username', 'Your account name, in lowercase. Its password is asked '
                                   'during the installation.', self.s['DESKTOP_USER'],
                                   lambda v: username_error(v, taken))
        if value:
            self.s['DESKTOP_USER'] = value

    def edit_sudo_user_enabled(self):
        self.edit_yes_no('SUDO_USER_ENABLED', 'Administrator (sudo)', yes_no(
            'Yes, with my password', 'Your account joins the wheel group and can run commands as root '
            'with sudo, after typing its own password.',
            'No, root only', 'Administration needs the root password (su). Your account never gets sudo.'))

    def edit_login_shell(self):
        self.s['LOGIN_SHELL'] = self.ui.choose('Login shell', SHELLS, self.s['LOGIN_SHELL']) or self.s['LOGIN_SHELL']

    def edit_layout(self):
        layouts = self.cached('layouts', self.system.layouts)

        def typed():
            return self.ui.text_input('Desktop keyboard', 'One layout, or several separated by commas '
                                      '(for example us,fr); switch between them with the keyboard settings.',
                                      self.s['LAYOUT'], lambda v: None if LAYOUT_RE.fullmatch(v) else
                                      'Use lowercase layout names separated by commas, such as us,fr.')
        if layouts:
            width = max(len(name) for name, _ in layouts) + 2
            choice = self.ui.pick('Desktop keyboard', [(name, f'{name:<{width}}{desc}') for name, desc in layouts],
                                  self.s['LAYOUT'], 'For the desktop and the login screen.',
                                  ('Type several layouts, such as us,fr...', typed))
        else:
            choice = typed()
        if choice:
            self.s['LAYOUT'] = choice
            self.layout_follows_keymap = False

    def edit_greeter(self):
        choice = self.ui.choose('Login screen', GREETERS, self.s['GREETER'])
        if choice:
            self.s['GREETER'] = choice

    def edit_file_manager(self):
        choice = self.ui.choose('File manager', FILE_MANAGERS, self.s['FILE_MANAGER'])
        if choice:
            self.s['FILE_MANAGER'] = choice

    def edit_editor_config(self):
        self.edit_yes_no('EDITOR_CONFIG', 'Neovim setup', yes_no(
            'Install Penumbra\'s Neovim setup', 'The penumbra-editor package: Neovim with Penumbra colours, '
            'plugins and language servers (it installs Node.js, npm and a compiler for them).',
            'Leave it out', 'No Neovim configuration is installed. Add penumbra-editor later if you want it.'))

    def edit_packages(self):
        rows = []
        for group, items in PACKAGE_GROUPS:
            rows.append(('header', group))
            rows += [('item', key, label, desc) for key, label, desc in items]
        rows.append(('header', 'Anything else'))
        while True:
            custom = ' '.join(self.custom_packages) or 'none'
            action = self.ui.checklist('Additional packages', 'From the Arch repositories. Penumbra colours '
                                       'the themed apps the first time it sets up your account; btop, cava, '
                                       'Firefox and Kitty are always installed and themed.',
                                       rows + [('action', 'custom', 'Other packages...', custom)], self.packages)
            if action == 'custom':
                value = self.ui.text_input('Other packages', 'Package names from core, extra or multilib, '
                                           'separated by spaces. AUR packages are not supported here.',
                                           ' '.join(self.custom_packages),
                                           lambda v: package_list_error(v.split()))
                if value is not None:
                    self.custom_packages = dedupe(value.split())
                continue
            names = self.extra_packages()
            if names:
                self.ui.busy(f'Looking up {len(names)} package(s) in the Arch repositories...')
                ok, why = self.system.check_packages(names)
                if not ok and self.ui.confirm('Packages not found', f'{why}\n\nChange the selection? '
                                              'penumbra-install checks again before erasing anything.', 'Change', 'Keep',
                                              default=True, kind='warn'):
                    continue
            self.s['EXTRA_PACKAGES'] = ' '.join(names)
            return

    def edit_ref(self, key):
        project = self.projects[key]
        kinds = 'branch, tag or commit' if project.commit_ok else 'branch or tag'
        if RELEASE_RE.fullmatch(project.release):
            default = Option('release', f'Release {project.release} (recommended)',
                             'The release this installer was made with.')
        else:
            default = Option('release', f'Branch {project.release} (recommended)',
                             f'{project.name} has no release yet: this is the newest commit of its branch.')
        choice = self.ui.choose(f'{project.name} revision', [
            default,
            Option('list', 'Choose a branch or tag published on GitHub', f'Lists the branches and tags of {project.url}.'),
            Option('type', f'Type a {kinds}', 'For a revision that is not listed, such as a commit.' if project.commit_ok
                   else 'For example a branch you are testing.'),
        ], intro=f'Now: {self.ref_label(key)}.', radio=False)
        if choice == 'release':
            self.s[key] = project.release
        elif choice == 'list':
            self.ui.busy(f'Asking GitHub for the branches and tags of {project.name}...')
            try:
                tags, branches = self.system.remote_refs(project.url)
            except (OSError, subprocess.TimeoutExpired) as error:
                self.ui.message('GitHub', f'Could not list the revisions: {error}', 'error')
                return
            items = [(tag, f'tag     {tag}') for tag in sorted(tags, key=version_key, reverse=True)]
            items += [(branch, f'branch  {branch}') for branch in sorted(branches)]
            picked = self.ui.pick(f'{project.name} revision', items, self.s[key], f'From {project.url}')
            if picked and not ref_error(picked, project.commit_ok):
                self.s[key] = picked
        elif choice == 'type':
            value = self.ui.text_input(f'{project.name} revision', f'A {kinds} of {project.url}.', self.s[key],
                                       lambda v: ref_error(v, project.commit_ok))
            if value:
                self.s[key] = value

    def edit_penumbra_ref(self):
        self.edit_ref('PENUMBRA_REF')

    def edit_pawth_ref(self):
        if self.s['FILE_MANAGER'] != 'pawth':
            self.ui.message('Pawth', 'Pawth is only downloaded when it is the file manager.', 'warn')
            return
        self.edit_ref('PAWTH_REF')

    def edit_catnip_ref(self):
        if self.s['BOOTLOADER'] != 'catnip':
            self.ui.message('Catnip', 'Catnip is only downloaded when it is the boot loader.', 'warn')
            return
        self.edit_ref('CATNIP_REF')

    def edit_mrrp_ref(self):
        if self.s['GREETER'] != 'mrrp':
            self.ui.message('Mrrp', 'Mrrp is only downloaded when it is the login screen.', 'warn')
            return
        self.edit_ref('MRRP_REF')

    def edit_mlem_ref(self):
        if self.s['SPLASH'] != 'mlem':
            self.ui.message('Mlem', 'Mlem is only downloaded when it is the boot splash.', 'warn')
            return
        self.edit_ref('MLEM_REF')

    # ── Review ──

    def problems(self):
        s, found = self.s, []
        if not s['DISK']:
            found.append(('DISK', 'Choose the installation disk.'))
        else:
            self.ui.busy('Checking the disk again...')
            problem = self.system.check_disk(s['DISK'])
            if problem:
                found.append(('DISK', f'{s["DISK"]}: {problem}'))
            elif self.disk and not disk_fits(self.disk.size, int(s['SWAP_GIB']) if s['SWAP_MODE'] == 'partition' else 0):
                found.append(('SWAP', 'The swap partition leaves less than 32 GiB for the system.'))
        if not s['DESKTOP_USER']:
            found.append(('DESKTOP_USER', 'Choose a username.'))
        if self.gpu['nvidia'] and not s['GPU_NVIDIA_DRIVER']:
            found.append(('GPU_NVIDIA_DRIVER', 'Choose the NVIDIA driver.'))
        if s['SNAPSHOTS'] == 'yes' and s['ROOT_FS'] != 'btrfs':
            found.append(('SNAPSHOTS', 'Snapshots need Btrfs.'))
        for project, used in (('Mrrp', s['GREETER'] == 'mrrp'), ('Mlem', s['SPLASH'] == 'mlem')):
            if not used:
                continue
            self.ui.busy(f'Looking for the {project} theme in Penumbra {s["PENUMBRA_REF"]}...')
            try:
                problem = self.system.check_theme(project, s['PENUMBRA_REF'])
            except (OSError, subprocess.TimeoutExpired) as error:
                problem = f'Could not look for the {project} theme: {error}'
            if problem:
                found.append(('PENUMBRA_REF', problem))
        ref = s['MRRP_REF']
        if (s['GREETER'] == 'mrrp' and RELEASE_RE.fullmatch(ref)
                and version_key(ref.removeprefix('v')) < version_key(MRRP_FOR_THEME.removeprefix('v'))):
            found.append(('MRRP_REF', f'Penumbra\'s login screen needs Mrrp {MRRP_FOR_THEME} or newer, not {ref}.'))
        return found

    def summary(self):
        s = self.s
        label = lambda options, key: next(o.label for o in options if o.key == key)
        swap = {'partition': f' + {s["SWAP_GIB"]} GiB swap', 'zram': ', swap on zram', 'none': ', no swap'}[s['SWAP_MODE']]
        root = 'Btrfs root (@, @home, @log, @pkg, @snapshots; zstd)' if s['ROOT_FS'] == 'btrfs' else 'ext4 root'
        graphics = self.gpu_label()
        if self.gpu['nvidia']:
            graphics += ' - ' + label(NVIDIA_DRIVERS, s['GPU_NVIDIA_DRIVER']).split(' (')[0]
        hardware = [name for key, name in (('GPU_VIDEO_ACCEL', 'video decoding'), ('SOF_FIRMWARE', 'sof-firmware'),
                                            ('PRINTING', 'printing')) if s[key] == 'yes']
        sources = [f'Penumbra {self.ref_label("PENUMBRA_REF")}']
        if s['FILE_MANAGER'] == 'pawth':
            sources.append(f'Pawth {self.ref_label("PAWTH_REF")}')
        if s['BOOTLOADER'] == 'catnip':
            sources.append(f'Catnip {self.ref_label("CATNIP_REF")}')
        if s['GREETER'] == 'mrrp':
            sources.append(f'Mrrp {self.ref_label("MRRP_REF")}')
        if s['SPLASH'] == 'mlem':
            sources.append(f'Mlem {self.ref_label("MLEM_REF")}')
        packages = wrap(s['EXTRA_PACKAGES'] or 'none', 60)
        rows = [
            ('Disk', self.disk_label()),
            ('', 'Everything on this disk will be erased.'),
            ('Layout', f'1 GiB EFI /boot{swap}, {root}'),
            ('Snapshots', self.snapshot_label() if s['ROOT_FS'] == 'btrfs' else 'none (ext4)'),
            ('Kernel', s['KERNEL']),
            ('Boot loader', label(BOOTLOADERS, s['BOOTLOADER'])),
            ('Boot splash', label(SPLASHES, s['SPLASH'])),
            ('Graphics', graphics),
            ('Hardware', ', '.join(hardware) or 'nothing extra'),
            ('Region', f'{s["TIMEZONE"]}, {s["LOCALE"]}'),
            ('Keyboard', f'console {s["KEYMAP"]}, desktop {s["LAYOUT"]}'),
            ('Computer', s['HOSTNAME']),
            ('Account', f'{s["DESKTOP_USER"]}, ' + ('sudo with password' if s['SUDO_USER_ENABLED'] == 'yes' else 'no sudo')
             + f', {s["LOGIN_SHELL"]}'),
            ('Login screen', label(GREETERS, s['GREETER'])),
            ('Desktop', f'Penumbra, {label(FILE_MANAGERS, s["FILE_MANAGER"])}'
             + (', Neovim setup' if s['EDITOR_CONFIG'] == 'yes' else '')),
            ('Packages', packages[0]),
        ]
        lines = []
        for name, value in rows:
            lines.append((f'{name:<13}{value}', 'error' if not name else ''))
        lines += [(' ' * 13 + more, '') for more in packages[1:]]
        for index, line in enumerate(wrap(', '.join(sources), 60)):
            lines.append((f'{"" if index else "Sources":<13}{line}', ''))
        lines.append(('', ''))
        lines += [(line, 'dim') for line in wrap(
            'Next, without changing any disk: penumbra-install looks up every package in the Arch repositories, '
            'downloads and checks the sources, and offers to show the build recipes. Then it asks you to type '
            f'ERASE {s["DISK"]} before partitioning. The passwords for root and {s["DESKTOP_USER"]} are asked '
            'next, by passwd on the new system; after them the installation runs on its own.', 76)]
        return lines

    def install(self):
        self.s['EXTRA_PACKAGES'] = ' '.join(self.extra_packages())
        found = self.problems()
        if found:
            self.ui.message('Not ready yet', '\n'.join(f'- {text}' for _, text in found), 'warn')
            keys = [row.key for row in self.rows()]
            if found[0][0] in keys:
                self.cursor = keys.index(found[0][0])
            return None
        if not self.ui.text_page('Review', self.summary(), [('Enter', 'continue'), ('Esc', 'back to the settings')]):
            return None
        return dict(self.s)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--installer', help='penumbra-install.sh, for its read-only disk and package checks')
    parser.add_argument('--output', help='where to write the settings (KEY=VALUE lines)')
    parser.add_argument('--demo', action='store_true', help='preview with invented disks; changes nothing')
    parser.add_argument('--gpu', default=None, help='detected vendors, e.g. intel=1,amd=0,nvidia=1')
    parser.add_argument('--release-tag', default='v1.1.1')
    parser.add_argument('--pawth-tag', default='v1.0.0')
    parser.add_argument('--catnip-tag', default='v1.1.1')
    parser.add_argument('--mrrp-tag', default='v1.1.0')
    parser.add_argument('--mlem-tag', default='v1.0.1')
    parser.add_argument('--penumbra-url', default='https://github.com/TLia1/Panumbra.git')
    parser.add_argument('--pawth-url', default='https://github.com/TLia1/Pawth.git')
    parser.add_argument('--catnip-url', default='https://github.com/TLia1/Catnip.git')
    parser.add_argument('--mrrp-url', default='https://github.com/TLia1/mrrp.git')
    parser.add_argument('--mlem-url', default='https://github.com/TLia1/mlem.git')
    parser.add_argument('--penumbra-ref')
    parser.add_argument('--pawth-ref')
    parser.add_argument('--catnip-ref')
    parser.add_argument('--mrrp-ref')
    parser.add_argument('--mlem-ref')
    args = parser.parse_args(argv)
    if not args.demo and not (args.installer and args.output):
        parser.error('--installer and --output are required (or use --demo)')
    if args.demo and args.gpu is None:
        args.gpu = 'intel=1,amd=0,nvidia=1'
    return args


def main(argv=None):
    args = parse_args(argv)
    os.environ.setdefault('ESCDELAY', '25')
    locale.setlocale(locale.LC_ALL, '')
    system = DemoSystem() if args.demo else System(args.installer)
    status = 'DEMO - nothing will be installed' if args.demo else ''
    try:
        values = curses.wrapper(lambda screen: App(UI(screen, status), system, args).run())
    except Quit:
        return EXIT_QUIT
    except KeyboardInterrupt:
        return 130
    text = serialize(values)
    if args.output:
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w') as output:
            output.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
