"""Every distribution folder gives install.sh what it needs, and every template fills in."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
DISTROS = sorted(p.parent.name for p in (ROOT / 'distro').glob('*/distro.sh'))
SETTINGS = 'settings=([kb_layout]=us [kb_variant]= [kb_options]= [scale]=auto [numlock]=on [shell]=fish)'


def bash(script, distro, *args):
    """Run `script` with install.sh's functions loaded for `distro`; `args` are "$@". HOME is a
    throwaway folder, so nothing can reach your own configuration."""
    with tempfile.TemporaryDirectory() as home:
        return subprocess.run(['bash', '-c', f'source "$0"; DISTRO=$1; shift; load_distro; {script}',
                               str(ROOT / 'install.sh'), distro, *args],
                              capture_output=True, text=True, env={**os.environ, 'HOME': home})


def templates(distro):
    """The text files install.sh fills in for `distro`."""
    files = [p for folder in (ROOT / 'config', ROOT / 'bin', ROOT / 'share', ROOT / 'distro' / distro)
             for p in folder.rglob('*') if p.is_file()]
    return [str(p) for p in files if b'@@' in p.read_bytes() and b'\0' not in p.read_bytes()]


class Distributions(unittest.TestCase):
    def test_arch_is_supported(self):
        self.assertIn('arch', DISTROS)

    def test_distro_sh_defines_everything(self):
        for distro in DISTROS:
            with self.subTest(distro=distro):
                result = bash('(( ${#PACKAGES[@]} ))', distro)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_updates_module(self):
        for distro in DISTROS:
            path = ROOT / 'distro' / distro / 'share/penumbra/updates.py'
            if not path.exists():
                continue
            with self.subTest(distro=distro):
                spec = importlib.util.spec_from_file_location('updates', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                for source in module.sources():
                    self.assertTrue(source['name'] and source['command'], source)
                self.assertIsInstance(module.notes(), list)
                self.assertTrue(all(name and command for name, command in module.upgrades()))

    def test_templates_fill_in(self):
        for distro in DISTROS:
            with self.subTest(distro=distro):
                result = bash(f'{SETTINGS}; set_placeholders; for f; do render_template "$f"; done',
                              distro, *templates(distro))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertNotRegex(result.stdout, r'@@[A-Z_]+@@')


class LoginScreens(unittest.TestCase):
    """install.sh sets up SDDM and Mrrp where it finds them, and says so when there is neither."""
    # A made-up computer: which units it has, what its display-manager.service links to, and the
    # files the installer would write, printed instead.
    COMPUTER = """
UNIT_DIRS=("$HOME/units") DISPLAY_MANAGER_LINK=$HOME/display-manager.service MRRP_THEME=$HOME/mrrp-theme
WORK_DIR=$HOME BACKUP=$HOME OFFLINE=1 SERVICES=()
mkdir "$HOME/units"
for unit in $1; do touch "$HOME/units/$unit.service"; done
[[ -z $2 ]] || ln -s "$HOME/units/$2.service" "$DISPLAY_MANAGER_LINK"
is_vm() { false; }
install_file() { echo "file $2"; }
systemctl() { [[ $1 == is-enabled ]] || echo "systemctl $*"; }
mrrp() { if [[ $2 == list ]]; then printf '  default\n* %s\n' "${MRRP_NOW:-default}"; else echo "mrrp $*"; fi; }
"""

    def computer(self, units, enabled, script):
        result = bash(self.COMPUTER + script, 'arch', units, enabled)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout, result.stderr

    def test_only_the_installed_ones_get_files(self):
        for units, sddm, mrrp in (('sddm', True, False), ('mrrp', False, True), ('sddm mrrp', True, True), ('', False, False)):
            with self.subTest(units=units):
                out, _ = self.computer(units, '', 'install_system_files')
                self.assertEqual('file /usr/share/sddm/themes/penumbra/Main.qml' in out, sddm)
                self.assertEqual('file /etc/sddm.conf.d/90-penumbra.conf' in out, sddm)
                self.assertEqual('file /etc/mrrp/themes/penumbra/theme.slint' in out, mrrp)
                self.assertEqual('file /etc/mrrp/conf.d/90-penumbra.toml' in out, mrrp)
                self.assertEqual('mrrp theme apply penumbra' in out, mrrp)
                self.assertIn('file /usr/share/icons/Penumbra-Cursors/', out)

    def test_warns_when_there_is_neither(self):
        _, err = self.computer('', '', 'check_login_screen')
        self.assertIn('Neither SDDM nor Mrrp is installed', err)
        self.assertIn('without a graphical login screen', err)
        _, err = self.computer('gdm', 'gdm', 'check_login_screen')
        self.assertIn('gdm stays your login screen', err)
        for units in ('sddm', 'mrrp', 'sddm mrrp'):
            self.assertEqual(self.computer(units, '', 'check_login_screen')[1], '', units)

    def test_enables_one_unless_one_is_enabled(self):
        for units, enabled, expected in (
                ('sddm', '', 'systemctl enable --force sddm'), ('mrrp', '', 'systemctl enable --force mrrp'),
                ('sddm mrrp', '', 'systemctl enable --force sddm'), ('sddm mrrp', 'mrrp', None),
                ('sddm gdm', 'gdm', None), ('gdm', 'gdm', None), ('', '', None),
                # A link that a removed display manager left behind is replaced.
                ('mrrp', 'gone', 'systemctl enable --force mrrp')):
            with self.subTest(units=units, enabled=enabled):
                out, err = self.computer(units, enabled, 'enable_services')
                calls = [line for line in out.splitlines() if line.startswith('systemctl')]
                self.assertEqual(calls, [expected] if expected else [])
                self.assertEqual('gdm stays the login screen' in err, units == 'sddm gdm')

    def test_mrrp_theme_choice_is_yours_after_the_first_run(self):
        # Already chosen: nothing to do. Added now: applied. There before, with another one chosen: kept.
        out, _ = self.computer('mrrp', '', 'MRRP_NOW=penumbra; install_system_files')
        self.assertNotIn('theme apply', out)
        out, _ = self.computer('mrrp', '', 'mkdir "$MRRP_THEME"; touch "$MRRP_THEME/theme.slint"; MRRP_NOW=side-panel; install_system_files')
        self.assertIn('Mrrp keeps its theme, side-panel', out)
        self.assertNotIn('mrrp theme apply penumbra\n', out.replace('sudo mrrp theme apply penumbra\n', ''))

    def test_offline_keyboard_reaches_both(self):
        out, _ = self.computer('sddm mrrp', '', """
localectl() { :; }
install_file() { echo "file $2"; cat "$1"; }
settings=([kb_layout]=us,fr [kb_variant]=,latin9 [kb_options]=caps:escape)
set_login_keyboard
""")
        self.assertIn('Option "XkbLayout" "us,fr"', out)
        self.assertIn('file /etc/vconsole.conf', out)
        for line in ('XKBLAYOUT=us,fr', 'XKBVARIANT=,latin9', 'XKBOPTIONS=caps:escape'):
            self.assertEqual(out.splitlines().count(line), 1, line)

    def test_mrrp_theme_has_its_files(self):
        theme = ROOT / 'system/etc/mrrp/themes/penumbra'
        with (theme / 'theme.toml').open('rb') as file:
            settings = tomllib.load(file)
        source = (theme / settings['theme']['entry']).read_text()
        pictures = list(settings['defaults'].values()) + re.findall(r'@image-url\("([^"]+)"\)', source)
        self.assertGreater(len(pictures), 8)
        for name in pictures:
            self.assertTrue((theme / name).is_file(), name)
        # The theme draws the moon where tools/build-mrrp-theme.py leaves room for it.
        tool = (ROOT / 'tools/build-mrrp-theme.py').read_text()
        _, sun, radius, water = (int(re.search(pattern, tool)[1]) for pattern in
                                 (r'SUN = \((\d+)', r'SUN = \(\d+, (\d+)\)', r'\nR = (\d+)', r'\nWATER = (\d+)'))
        self.assertIn(f'sun-y: root.height / 2 - {800 - sun}px * root.cover', source)
        self.assertIn(f'root.height / 2 + {water - 800}px * root.cover', source)
        self.assertIn(f'radius: {radius}px * root.cover', source)


def settings_defaults():
    """penumbra-settings' DEFAULTS, loaded from the script."""
    loader = importlib.machinery.SourceFileLoader('penumbra_settings', str(ROOT / 'bin/penumbra-settings'))
    spec = importlib.util.spec_from_loader('penumbra_settings', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module.DEFAULTS


class SettingsDefaults(unittest.TestCase):
    """install.sh and penumbra-settings both know the settings' defaults."""

    def test_installer_matches_penumbra_settings(self):
        # With nothing detected: no keyboard from localectl, and Pawth installed.
        result = bash('localectl_field() { :; }; settings=([file_manager]=io.github.TLia1.Pawth); detect_settings; '
                      'for key in "${SETTING_KEYS[@]}"; do printf "%s=%s\\n" "$key" "${settings[$key]}"; done', 'arch')
        self.assertEqual(result.returncode, 0, result.stderr)
        installer = dict(line.split('=', 1) for line in result.stdout.splitlines())
        defaults = settings_defaults()
        self.assertEqual(list(installer), list(defaults), 'SETTING_KEYS and DEFAULTS list different keys or orders')
        self.assertEqual(installer, defaults)

    def test_idle_events_follow_saved_settings(self):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, 'HOME': home, 'XDG_CONFIG_HOME': home, 'MANGO_INSTANCE_SIGNATURE': ''}
            settings = Path(home, 'penumbra/settings.conf')
            settings.parent.mkdir()
            settings.write_text('wm=retired\nidle_lock=1\nidle_screen_off=never\n')
            subprocess.run([ROOT / 'bin/penumbra-settings', 'apply', '--no-restart'], env=env, check=True)
            events = settings.with_name('swayidle.conf').read_text().splitlines()
            self.assertIn('lock "~/.local/bin/penumbra-idle lock"', events)
            self.assertIn('before-sleep "~/.local/bin/penumbra-idle lock"', events)
            self.assertIn('timeout 30 "~/.local/bin/penumbra-idle dim" resume "~/.local/bin/penumbra-idle undim"', events)
            self.assertIn('timeout 60 "~/.local/bin/penumbra-idle lock"', events)
            self.assertFalse(any('dpms off' in event for event in events))


# Stand-ins for the apps in apps/ (and systemctl, for the uninstall): each records how it was
# called. bat answers the question install.sh asks it.
STUB = '''#!/bin/sh
echo "${0##*/} $*" >> "$HOME/calls"
[ "${0##*/} $1" = "bat --config-file" ] && echo "$HOME/.config/bat/config"
exit 0
'''
# Your own settings before the install, then two installs: the second must change nothing.
APP_SETUP = '''
runs=$HOME/.local/state/penumbra/backups; PATH=$1:$PATH
mkdir -p ~/.config/mozilla/firefox/abc.default/chrome ~/.config/mpv ~/.config/vesktop/settings ~/.config/btop ~/.config/cava
printf '[Profile0]\\nName=default\\nIsRelative=1\\nPath=abc.default\\n' > ~/.config/mozilla/firefox/profiles.ini
printf '#nav-bar { padding: 0 }\\n' > ~/.config/mozilla/firefox/abc.default/chrome/userChrome.css
printf '/* My content styles */\\n' > ~/.config/mozilla/firefox/abc.default/chrome/userContent.css
printf '[quiet]\\nvolume=50' > ~/.config/mpv/mpv.conf
printf 'color_theme = "Default"\\nupdate_ms = 1000\\n' > ~/.config/btop/btop.conf
echo '{"enabledThemes": ["mine.css"]}' > ~/.config/vesktop/settings/settings.json
printf '[input]\\nmethod = fifo\\n[color]\\nforeground = cyan\\n' > ~/.config/cava/config
git config --file ~/.gitconfig delta.features side-by-side
BACKUP=$runs/20260101-000000; mkdir -p "$BACKUP"; install_app_colors >/dev/null
find ~ -type f ! -path "$runs/*" ! -name calls ! -name first -exec md5sum {} + | sort > ~/first
BACKUP=$runs/20260102-000000; mkdir -p "$BACKUP"; install_app_colors >/dev/null
[[ $(find ~ -type f ! -path "$runs/*" ! -name calls ! -name first -exec md5sum {} + | sort) = $(<~/first) ]]
'''


class AppColors(unittest.TestCase):
    def run_install(self, checks):
        with tempfile.TemporaryDirectory() as stubs:
            for app in [p.name for p in (ROOT / 'apps').iterdir()] + ['code', 'codium', 'systemctl', 'gsettings']:
                path = Path(stubs) / app
                path.write_text(STUB)
                path.chmod(0o755)
            # Never reach the real Flatpak or desktop settings from installer tests.
            flatpak = Path(stubs) / 'flatpak'
            flatpak.write_text('#!/bin/sh\nexit 1\n')
            flatpak.chmod(0o755)
            result = bash(APP_SETUP + checks, 'arch', stubs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')
        return result.stdout

    def test_glass_and_cava_preserve_settings_and_restore(self):
        out = self.run_install('''
            python3 -c 'import json,os; s=json.load(open(os.path.expanduser("~/.config/vesktop/settings/settings.json"))); print(s["transparent"], s["enabledThemes"])'
            cat ~/.config/cava/config
            test -s ~/.config/cava/themes/penumbra
            STAMP=later uninstall_user >/dev/null
            cat ~/.config/cava/config
            cat ~/.config/vesktop/settings/settings.json
        ''')
        self.assertEqual(out.splitlines(), [
            "True ['mine.css', 'penumbra.theme.css']",
            '[input]', 'method = fifo', '[color]', "theme = 'penumbra'", 'foreground = cyan',
            '[input]', 'method = fifo', '[color]', 'foreground = cyan',
            '{"enabledThemes": ["mine.css"]}',
        ])

    def test_firefox_content_and_spicetify_install_and_rollback(self):
        out = self.run_install('''
            cat ~/.config/mozilla/firefox/abc.default/chrome/userContent.css
            test -s ~/.config/mozilla/firefox/abc.default/chrome/penumbra-content.css
            test -s ~/.config/spicetify/Themes/Penumbra/color.ini
            test -s ~/.config/spicetify/Themes/Penumbra/user.css
            STAMP=later uninstall_user >/dev/null
            cat ~/.config/mozilla/firefox/abc.default/chrome/userContent.css
            test ! -e ~/.config/spicetify/Themes/Penumbra/color.ini
        ''')
        self.assertEqual(out.splitlines(), ['@import "penumbra-content.css";',
                                          '/* My content styles */', '/* My content styles */'])

    def test_cava_keeps_named_theme_and_handles_fresh_config(self):
        out = self.run_install('''
            printf '[color]\\ntheme = "my-theme"\\n' > ~/.config/cava/config
            color_cava
            cat ~/.config/cava/config
            rm ~/.config/cava/config
            color_cava
            color_cava
            cat ~/.config/cava/config
        ''')
        self.assertEqual(out.splitlines(), ['[color]', 'theme = "my-theme"',
            '[general]', 'framerate = 60', 'sleep_timer = 2', '', '[color]', "theme = 'penumbra'"])

    def test_vesktop_enables_glass_with_existing_theme_or_fresh_settings(self):
        out = self.run_install('''
            echo '{"enabledThemes": ["penumbra.theme.css"], "transparent": false, "custom": 42}' > ~/.config/vesktop/settings/settings.json
            color_vesktop
            python3 -c 'import json,os; s=json.load(open(os.path.expanduser("~/.config/vesktop/settings/settings.json"))); print(s["transparent"], s["enabledThemes"], s["custom"])'
            rm ~/.config/vesktop/settings/settings.json
            color_vesktop
            color_vesktop
            python3 -c 'import json,os; s=json.load(open(os.path.expanduser("~/.config/vesktop/settings/settings.json"))); print(s["transparent"], s["enabledThemes"])'
        ''')
        self.assertEqual(out.splitlines(), ["True ['penumbra.theme.css'] 42", "True ['penumbra.theme.css']"])

    def test_file_manager_detection_preserves_existing_choice(self):
        out = self.run_install('''
            localectl_field() { :; }
            export XDG_DATA_HOME=$HOME/data XDG_DATA_DIRS=$HOME/empty
            mkdir -p "$XDG_DATA_HOME/applications"
            desktop=$XDG_DATA_HOME/applications/io.github.TLia1.Pawth.desktop
            printf '[Desktop Entry]\\nType=Application\\nName=Files\\nExec=/bin/true %%U\\n' > "$desktop"
            settings=(); detect_settings; echo "${settings[file_manager]}"
            "$ROOT/bin/penumbra-settings" get | python3 -c 'import json,sys; print(json.load(sys.stdin)["file_manager"])'
            settings[file_manager]=custom; detect_settings; echo "${settings[file_manager]}"
            rm "$desktop"
            settings=(); detect_settings; echo "${settings[file_manager]}"
        ''')
        self.assertEqual(out.splitlines(), ['io.github.TLia1.Pawth', 'io.github.TLia1.Pawth', 'custom', 'org.kde.dolphin'])

    def test_saved_dolphin_is_preserved_even_with_pawth_installed(self):
        out = self.run_install('''
            SETTINGS_FILE=~/.config/penumbra/settings.conf; mkdir -p ~/.config/penumbra
            printf '%s\\n' file_manager=org.kde.dolphin terminal=kitty > "$SETTINGS_FILE"
            settings=(); load_saved_settings; echo "${settings[file_manager]}"
            settings=(); load_saved_settings; echo "${settings[file_manager]}"
            settings=([file_manager]=org.kde.dolphin)
            load_saved_settings; echo "${settings[file_manager]}"
        ''')
        self.assertEqual(out.splitlines(), ['org.kde.dolphin'] * 3)

    def test_folders_open_in_the_installed_file_manager(self):
        out = self.run_install('''
            xdg-mime() { if [[ $1 = query ]]; then cat ~/folders 2>/dev/null; else echo "$2" > ~/folders; fi; }
            BACKUP=$runs/20260104-000000; mkdir -p "$BACKUP"
            export XDG_DATA_HOME=~/data XDG_DATA_DIRS=/nonexistent
            settings=([file_manager]=org.example.Files); set_folder_default; cat ~/folders 2>/dev/null || echo none
            mkdir -p ~/data/applications
            printf '[Desktop Entry]\\nType=Application\\nName=Files\\nExec=/bin/true %%U\\n' > ~/data/applications/org.example.Files.desktop
            set_folder_default; cat ~/folders
            set_folder_default
        ''')
        self.assertEqual(out.splitlines(), ['none', 'Folders open in org.example.Files.', 'org.example.Files.desktop'])

    def test_stale_user_pawth_overrides_are_removed(self):
        out = self.run_install('''
            XDG_DATA_HOME=~/data
            mkdir -p ~/data/dbus-1/services ~/data/xdg-desktop-portal/portals ~/data/applications
            printf '[D-BUS Service]\\nExec=/nonexistent/pawth-portal --file-chooser-portal\\n' \\
                > ~/data/dbus-1/services/org.freedesktop.impl.portal.desktop.pawth.service
            touch ~/data/xdg-desktop-portal/portals/pawth.portal
            printf '[Desktop Entry]\\nExec=/bin/sh %%U\\n' > ~/data/applications/io.github.TLia1.Pawth.desktop
            clean_stale_pawth_overrides && echo cleaned
            test ! -e ~/data/dbus-1/services/org.freedesktop.impl.portal.desktop.pawth.service
            test ! -e ~/data/xdg-desktop-portal/portals/pawth.portal
            test -e ~/data/applications/io.github.TLia1.Pawth.desktop
            clean_stale_pawth_overrides || echo kept
        ''')
        self.assertEqual(out.splitlines(), ['cleaned', 'kept'])

    def test_flatpak_gets_theme_schemes_and_action(self):
        out = self.run_install('''
            flatpak() { [[ $1 = info ]]; }
            BACKUP=$runs/20260103-000000; mkdir -p "$BACKUP"
            install_app_colors >/dev/null
            test -s ~/.var/app/io.github.TLia1.Pawth/config/pawth/penumbra.css
            test -s ~/.var/app/io.github.TLia1.Pawth/data/gtksourceview-5/styles/penumbra.xml
            test -s ~/.var/app/io.github.TLia1.Pawth/data/pawth/actions/penumbra-wallpaper.desktop
            echo flatpak
        ''')
        self.assertEqual(out.strip(), 'flatpak')

    def test_every_app_is_turned_on_once(self):
        out = self.run_install('''
            grep -x 'color_theme = "penumbra"' ~/.config/btop/btop.conf; grep -c . ~/.config/btop/btop.conf
            cat ~/.config/bat/config; grep -c 'cache --build' ~/calls
            git config --file ~/.gitconfig delta.features; git config --file ~/.gitconfig --get-all include.path
            git config --file ~/.config/git/penumbra-delta.gitconfig delta.penumbra.syntax-theme
            cat ~/.config/yazi/theme.toml; test -s ~/.config/yazi/flavors/penumbra.yazi/tmtheme.xml && echo tmtheme
            cat ~/.config/zathura/zathurarc ~/.config/mpv/mpv.conf
            python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/.config/vesktop/settings/settings.json")))["enabledThemes"])'
            cat ~/.config/mozilla/firefox/abc.default/chrome/userChrome.css ~/.config/mozilla/firefox/abc.default/user.js
            grep -c -- '--install-extension' ~/calls
        ''')
        self.assertEqual(out.split('\n'), [
            'color_theme = "penumbra"', '2',
            '--theme="Penumbra"', '2',
            'side-by-side penumbra', '~/.config/git/penumbra-delta.gitconfig',
            'Penumbra',
            '[flavor]', 'dark = "penumbra"', 'light = "penumbra"', 'tmtheme',
            'include penumbra-colors', 'include="~~/penumbra.conf"', '[quiet]', 'volume=50',
            "['mine.css', 'penumbra.theme.css']",
            '@import "penumbra.css";', '#nav-bar { padding: 0 }',
            'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
            'user_pref("widget.use-xdg-desktop-portal.file-picker", 1);',
            '4', ''])

    def test_uninstall_puts_your_files_back(self):
        out = self.run_install('''
            STAMP=later uninstall_user >/dev/null
            cat ~/.config/mpv/mpv.conf; echo; cat ~/.config/btop/btop.conf
            cat ~/.config/mozilla/firefox/abc.default/chrome/userChrome.css
            git config --file ~/.gitconfig --list
            { ls ~/.config/zathura/zathurarc ~/.config/mozilla/firefox/abc.default/user.js 2>&1 || true; } | grep -c 'No such file'
            grep -c -- '--uninstall-extension' ~/calls
        ''')
        self.assertEqual(out.split('\n'), [
            '[quiet]', 'volume=50',
            'color_theme = "Default"', 'update_ms = 1000',
            '#nav-bar { padding: 0 }',
            'delta.features=side-by-side',
            '2', '2', ''])


    def test_mango_tiling_settings_written_from_shell_json(self):
        out = self.run_install('''
            mkdir -p ~/.config/penumbra
            echo '{"tilingLayout":"scroller","smartGaps":true,"masterRatio":0.6,"scrollerProportion":0.67,"scrollerCenter":true}' > ~/.config/penumbra/shell.json
            python3 "$ROOT/bin/penumbra-settings" apply --no-restart
            grep -E '^(smart_gaps|default_master_factor|scroller_default_proportion|scroller_focus_center|tag_rule)=' ~/.config/mango/settings.conf
        ''')
        self.assertEqual(out.splitlines(), [
            'smart_gaps=1',
            'default_master_factor=0.60',
            'scroller_default_proportion=0.67',
            'scroller_focus_center=1',
            'tag_rule=id:*,layout_name:scroller,master_factor:0.60,scroller_default_proportion:0.67',
        ])


if __name__ == '__main__':
    unittest.main()
