"""Mounting drives and phones when plugged in (bin/penumbra-automount), without GVfs or D-Bus."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent
loader = importlib.machinery.SourceFileLoader('automount', str(ROOT / 'bin/penumbra-automount'))
spec = importlib.util.spec_from_loader(loader.name, loader)
automount = importlib.util.module_from_spec(spec)
loader.exec_module(automount)


class FakeVolume:
    def __init__(self, mounted=False, can_mount=True, should_automount=True):
        self.mounted, self.mountable, self.automount = mounted, can_mount, should_automount

    def get_mount(self):
        return object() if self.mounted else None

    def can_mount(self):
        return self.mountable

    def should_automount(self):
        return self.automount


class FakeIcon:
    def __init__(self, *names):
        self.names = list(names)

    def get_names(self):
        return self.names


class Automount(unittest.TestCase):
    def test_setting_defaults_to_on(self):
        self.assertTrue(automount.enabled(''))
        self.assertTrue(automount.enabled('numlock=off\nautomount=on\n'))
        self.assertFalse(automount.enabled('# comment\nautomount=off\n'))
        # The last line wins, as when the file is read line by line elsewhere.
        self.assertTrue(automount.enabled('automount=off\nautomount=on\n'))
        self.assertEqual(automount.setting('file_manager', 'file_manager=org.kde.dolphin\n'), 'org.kde.dolphin')
        self.assertIsNone(automount.setting('file_manager', 'terminal=kitty\n'))

    def test_mounts_only_what_gvfs_would(self):
        self.assertTrue(automount.wants_mount(FakeVolume()))
        self.assertFalse(automount.wants_mount(FakeVolume(mounted=True)))
        self.assertFalse(automount.wants_mount(FakeVolume(can_mount=False)))
        # Internal disks: GVfs doesn't mark them, mounting them would ask for the admin password.
        self.assertFalse(automount.wants_mount(FakeVolume(should_automount=False)))

    def test_messages(self):
        name, body = automount.message('SanDisk Ultra', 'file')
        self.assertEqual(name, 'SanDisk Ultra')
        self.assertIn('Eject', body)
        for scheme in ('mtp', 'afc', 'gphoto2'):
            self.assertNotIn('Eject', automount.message('Pixel 8', scheme)[1])
        self.assertIn('passphrase', automount.locked_message('Secret')[1])
        self.assertIn('busy', automount.failed_message('Key', 'busy')[1])

    def test_icon_names(self):
        self.assertEqual(automount.icon_name(FakeIcon('phone', 'phone-symbolic')), 'phone')
        self.assertEqual(automount.icon_name(FakeIcon()), 'drive-removable-media')
        self.assertEqual(automount.icon_name(None), 'drive-removable-media')

    def test_open_uses_the_chosen_file_manager(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            calls = temp / 'calls'
            files = temp / 'penumbra-files'
            files.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{calls}.tmp" && mv "{calls}.tmp" "{calls}"\n')
            files.chmod(0o755)
            settings = temp / 'settings.conf'
            settings.write_text('file_manager=io.github.TLia1.Pawth\n')
            saved = automount.FILES, automount.SETTINGS
            automount.FILES, automount.SETTINGS = files, settings
            try:
                automount.open_folder('mtp://Pixel_8/')
            finally:
                automount.FILES, automount.SETTINGS = saved
            deadline = time.monotonic() + 5
            while not calls.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual(calls.read_text().split(), ['io.github.TLia1.Pawth', 'mtp://Pixel_8/'])

    def test_session_starts_the_service(self):
        unit = (ROOT / 'config/systemd/user/penumbra-automount.service').read_text()
        self.assertIn('ExecStart=%h/.local/bin/penumbra-automount', unit)
        self.assertIn('penumbra-automount.service', (ROOT / 'bin/penumbra-session').read_text())


if __name__ == '__main__':
    unittest.main()
