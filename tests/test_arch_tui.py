"""The penumbra-install interface: its rules match the shell installer's, and a scripted demo run
writes settings the installer accepts. Nothing here touches a disk or needs root."""
import fcntl
import importlib.util
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / 'tools/penumbra-install.sh'
spec = importlib.util.spec_from_file_location('penumbra_install_tui', ROOT / 'tools/penumbra-install-tui.py')
tui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tui)


def bash(script, *args, env=None):
    return subprocess.run(['bash', '-c', 'source "$1"; shift; ' + script, '_', str(INSTALLER), *args],
                          capture_output=True, text=True, timeout=30, env=env)


def drive(keys, output, rows=24, cols=80):
    """Run the demo in a pseudo-terminal, type keys, and return its exit status."""
    pid, fd = pty.fork()
    if pid == 0:
        os.environ['TERM'] = 'xterm-256color'
        os.execvp('python3', ['python3', str(ROOT / 'tools/penumbra-install-tui.py'), '--demo', '--output', output])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))

    def drain(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.05)[0]:
                try:
                    os.read(fd, 65536)
                except OSError:
                    return

    drain(1.5)
    for key in keys:
        # Arrows as ESC [ B: terminfo says ESC O B for xterm, so this also covers the fallback.
        os.write(fd, {'UP': '\x1b[A', 'DOWN': '\x1b[B', 'ENTER': '\r', 'ESC': '\x1b', 'SPACE': ' '}.get(key, key).encode())
        drain(0.25 if key in ('ENTER', 'ESC') else 0.08)
    for _ in range(50):
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            os.close(fd)
            return os.waitstatus_to_exitcode(status)
        drain(0.1)
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    os.close(fd)
    return None


class InstallerInterface(unittest.TestCase):
    def test_setting_keys_match_the_installer(self):
        result = bash('printf "%s\\n" "${USER_SETTINGS[@]}"')
        self.assertEqual(tuple(result.stdout.split()), tui.SETTING_KEYS)

    def test_demo_defaults_match_the_installer_pins(self):
        # penumbra-install passes these; the defaults only serve --demo, but should not drift.
        result = bash('printf "%s\\n" "$RELEASE_TAG" "$PAWTH_RELEASE_TAG" "$CATNIP_RELEASE_TAG" '
                      '"$MRRP_RELEASE_TAG" "$MLEM_RELEASE_TAG" "$PENUMBRA_URL" "$PAWTH_URL" "$CATNIP_URL" '
                      '"$MRRP_URL" "$MLEM_URL"')
        args = tui.parse_args(['--demo'])
        self.assertEqual(result.stdout.split(), [args.release_tag, args.pawth_tag, args.catnip_tag, args.mrrp_tag,
                                                 args.mlem_tag, args.penumbra_url, args.pawth_url, args.catnip_url,
                                                 args.mrrp_url, args.mlem_url])

    def test_refs_are_validated_like_the_installer(self):
        commit = '03f9dce408753fecc090833ec573255a5093a225'
        for ref in ('main', 'v0.2.0', 'feature/boot-menu', 'release-1.0', commit, '-main', '../x', 'a..b',
                    'trailing/', 'name.lock', 'dot.', 'with space', 'a//b', ''):
            for commit_ok in (True, False):
                with self.subTest(ref=ref, commit_ok=commit_ok):
                    shell = bash('valid_ref "$1" "$2"', ref, 'yes' if commit_ok else 'no').returncode == 0
                    self.assertEqual(tui.ref_error(ref, commit_ok) is None, shell)

    def test_package_names_are_validated_like_the_installer(self):
        names = [name for key in tui.PACKAGE_ITEMS for name in key.split()]
        self.assertIsNone(tui.package_list_error(names))
        for name in names + ['bad name', '$(id)', '-rf', 'Caps']:
            for word in name.split() or [name]:
                with self.subTest(word=word):
                    shell = bash('valid_package_name "$1"', word).returncode == 0
                    self.assertEqual(tui.PACKAGE_RE.fullmatch(word) is not None, shell)
        self.assertIn('Not a package name', tui.package_list_error(['vim', '$(id)']))

    def test_account_names(self):
        self.assertIsNone(tui.hostname_error('penumbra-pc'))
        for bad in ('-pc', 'pc-', 'a' * 64, 'my_pc', ''):
            self.assertIsNotNone(tui.hostname_error(bad), bad)
        self.assertIsNone(tui.username_error('lia', {'bin'}))
        for bad in ('root', 'bin', 'Lia', '1lia', 'a' * 32, ''):
            self.assertIsNotNone(tui.username_error(bad, {'bin'}), bad)

    def test_swap_limits_match_the_installer_disk_check(self):
        for size_gib in (40, 64, 250):
            size = size_gib * tui.GIB
            largest = tui.max_swap_gib(size)
            self.assertTrue(tui.disk_fits(size, largest))
            self.assertFalse(tui.disk_fits(size, largest + 1))
            self.assertIsNone(tui.swap_error(str(largest), size))
            self.assertIsNotNone(tui.swap_error(str(largest + 1), size))
            for swap, fits in ((largest, True), (largest + 1, False)):
                with self.subTest(size_gib=size_gib, swap=swap):
                    result = bash(f'blockdev() {{ echo {size}; }}; DISK=/dev/testdisk SWAP_GIB={swap}; check_disk_size')
                    self.assertEqual(result.returncode == 0, fits, result.stderr)
        for bad in ('0', '08', '1.5', '10000', 'eight'):
            self.assertIsNotNone(tui.swap_error(bad), bad)

    def test_layout_follows_console_keymap(self):
        layouts = {'us', 'de', 'gb', 'ch', 'fr', 'se'}
        for keymap, layout in (('de-latin1', 'de'), ('uk', 'gb'), ('fr_CH-latin1', 'ch'), ('sv-latin1', 'se'),
                               ('fr', 'fr'), ('dvorak', 'us'), ('trq', None), ('mac-us', None)):
            self.assertEqual(tui.guess_layout(keymap, layouts), layout, keymap)

    def test_release_tags_sort_by_version(self):
        tags = ['v0.9.0', 'v0.10.0', 'v0.2.0', 'v1.0.0-rc1']
        self.assertEqual(sorted(tags, key=tui.version_key, reverse=True), ['v1.0.0-rc1', 'v0.10.0', 'v0.9.0', 'v0.2.0'])

    def test_settings_file_rejects_line_breaks(self):
        values = dict.fromkeys(tui.SETTING_KEYS, 'x')
        self.assertEqual(len(tui.serialize(values).splitlines()), len(tui.SETTING_KEYS))
        values['HOSTNAME'] = 'pc\nPATH=/tmp'
        with self.assertRaises(ValueError):
            tui.serialize(values)

    def test_demo_run_writes_settings_the_installer_accepts(self):
        # Disk, Btrfs, install with no username (jumps to it), name it, choose Nouveau, review, confirm.
        keys = ['ENTER', 'ENTER', 'DOWN', 'ENTER', 'DOWN', 'ENTER', 'i', 'ENTER', 'ENTER', *'lia', 'ENTER',
                'i', 'ENTER', 'ENTER', 'DOWN', 'ENTER', 'i', 'ENTER']
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'settings'
            self.assertEqual(drive(keys, str(output)), 0)
            text = output.read_text()
            self.assertEqual(oct(output.stat().st_mode & 0o777), '0o600')
            result = bash('load_settings "$1"; printf "%s|%s|%s|%s|%s" "$DISK" "$ROOT_FS" "$SNAPSHOTS" '
                          '"$DESKTOP_USER" "$GPU_NVIDIA_DRIVER"', str(output))
        self.assertEqual(result.returncode, 0, result.stderr + text)
        self.assertEqual(result.stdout, '/dev/nvme0n1|btrfs|yes|lia|nouveau')

    def test_mrrp_and_mlem_are_offered_with_their_releases(self):
        app = tui.App(None, tui.DemoSystem(), tui.parse_args(['--demo']))
        rows = {row.key: row for row in app.rows()}
        self.assertEqual(rows['GREETER'].value, 'SDDM')
        self.assertEqual(rows['SPLASH'].value, 'Plymouth')
        self.assertTrue(rows['MRRP_REF'].value.startswith('not used'))
        self.assertTrue(rows['MLEM_REF'].value.startswith('not used'))
        app.s.update(GREETER='mrrp', SPLASH='mlem', GPU_NVIDIA_DRIVER='nouveau')
        rows = {row.key: row for row in app.rows()}
        self.assertEqual(rows['MRRP_REF'].value, 'Release v1.1.0 (default)')
        self.assertEqual(rows['MLEM_REF'].value, 'Release v1.0.1 (default)')
        self.assertEqual(rows['PENUMBRA_REF'].value, 'Release v1.1.1 (default)')
        summary = ' '.join(line.strip() for line, _ in app.summary())
        self.assertIn('Mrrp Release v1.1.0 (default)', summary)
        self.assertIn('Mlem Release v1.0.1 (default)', summary)
        self.assertIn('Boot splash  Mlem (built from source)', summary)
        # A branch is not called a release.
        app.s['MRRP_REF'] = 'main'
        app.projects['MRRP_REF'] = app.projects['MRRP_REF']._replace(release='main')
        self.assertEqual({row.key: row for row in app.rows()}['MRRP_REF'].value, 'Branch main (default)')

    def test_mrrp_and_mlem_need_a_penumbra_revision_with_their_themes(self):
        class Quiet:
            def busy(self, text):
                pass
        app = tui.App(Quiet(), tui.DemoSystem(), tui.parse_args(['--demo']))
        app.s.update(DISK='/dev/sda', DESKTOP_USER='lia', GPU_NVIDIA_DRIVER='nouveau', PENUMBRA_REF='v1.0.0')
        self.assertEqual(app.problems(), [])
        for key, value, project in (('GREETER', 'mrrp', 'Mrrp'), ('SPLASH', 'mlem', 'Mlem')):
            with self.subTest(project=project):
                app.s[key] = value
                problems = app.problems()
                self.assertEqual([key for key, _ in problems], ['PENUMBRA_REF'])
                self.assertIn(f'no theme for {project}', problems[0][1])
                app.s['PENUMBRA_REF'] = 'v1.1.0'
                self.assertEqual(app.problems(), [])
                app.s.update({key: tui.App(Quiet(), tui.DemoSystem(), tui.parse_args(['--demo'])).s[key],
                              'PENUMBRA_REF': 'v1.0.0'})

    def test_penumbra_login_screen_needs_mrrp_1_1(self):
        class Quiet:
            def busy(self, text):
                pass
        app = tui.App(Quiet(), tui.DemoSystem(), tui.parse_args(['--demo']))
        app.s.update(DISK='/dev/sda', DESKTOP_USER='lia', GPU_NVIDIA_DRIVER='nouveau', GREETER='mrrp')
        for ref, ok in (('v1.1.0', True), ('v1.0.0', False), ('main', True), ('v1.2.0', True)):
            with self.subTest(ref=ref):
                app.s['MRRP_REF'] = ref
                self.assertEqual([key for key, _ in app.problems()], [] if ok else ['MRRP_REF'])

    def test_quitting_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'settings'
            self.assertEqual(drive(['q', 'q'], str(output)), tui.EXIT_QUIT)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
