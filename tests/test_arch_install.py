"""Exercise installer guards and offline setup without mounting or modifying disks."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / 'tools/penumbra-install.sh'


def bash(script, *, stdin='', env=None, installer=INSTALLER):
    return subprocess.run(['bash', '-c', 'source "$1"; ' + script, '_', str(installer)],
                          input=stdin, text=True, capture_output=True,
                          env=env, timeout=30)


# Only inventories are mocked. Never create block devices or call partitioning tools.
INVENTORY = '''
DISK=/dev/testdisk
lsblk() {
    case $* in
        *MOUNTPOINTS*) printf '%s' "${TEST_MOUNTS:-}" ;;
        *NAME,TYPE*) printf '/dev/testdisk disk\\n/dev/testdisk1 %s\\n' "${TEST_KIND:-part}" ;;
    esac
}
find() { printf '%s' "${TEST_HOLDERS:-}"; }
swapon() { printf '%s\\n' "${TEST_SWAP:-}"; }
losetup() { printf '%s\\n' "${TEST_LOOP:-}"; }
findmnt() { printf '%s' "${TEST_SOURCE:-}"; }
'''


class ArchInstaller(unittest.TestCase):
    def test_release_preflight_fetches_pins_ahead_of_partitioning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {**os.environ, 'HOME': directory, 'GIT_CONFIG_NOSYSTEM': '1'}

            def repo(name, files):
                path = root / name
                path.mkdir()
                for rel in files:
                    dest = path / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(ROOT / rel, dest)

                def git(*args):
                    return subprocess.check_output(['git', '-C', path, '-c', 'user.name=Test',
                                                    '-c', 'user.email=test@example.org', *args],
                                                   env=env, text=True).strip()

                git('init', '-q')
                return path, git

            desktop, git = repo('desktop', ('VERSION', 'tools/build-arch-packages.sh',
                'packaging/arch/PKGBUILD.in', 'install.sh', 'config/mango/config.conf',
                'config/systemd/user/penumbra-idle.service', 'boot/refind/theme.conf'))
            git('add', '.')
            git('commit', '-qm', 'desktop release')
            pinned = git('rev-parse', 'HEAD')
            git('tag', 'v' + (desktop / 'VERSION').read_text().strip())
            git('commit', '--allow-empty', '-qm', 'development')
            pawth, git = repo('pawth', ())
            recipe = pawth / 'build-aux/PKGBUILD'
            recipe.parent.mkdir()
            recipe.write_text('pkgname=pawth\n')
            git('add', '.')
            git('commit', '-qm', 'companion release')
            companion = git('rev-parse', 'HEAD')
            git('tag', 'v1.0.0')
            git('commit', '--allow-empty', '-qm', 'development')

            env.update(EXPECTED=pinned, COMPANION_COMMIT=companion, DESKTOP=desktop.as_uri(), COMPANION=pawth.as_uri())
            for ref in ('v1.0.0', companion):
                with self.subTest(pawth_ref=ref):
                    check = bash("""
                        trap '[[ -z $WORK ]] || rm -rf -- "$WORK"' EXIT
                        PENUMBRA_REF=$RELEASE_TAG PENUMBRA_URL=$DESKTOP PAWTH_URL=$COMPANION
                        fetch_sources
                        [[ $PENUMBRA_COMMIT == "$EXPECTED" && $PAWTH_COMMIT == "$COMPANION_COMMIT" ]]
                    """, env={**env, 'PAWTH_REF': ref})
                    self.assertEqual(check.returncode, 0, check.stderr)
            # Dolphin needs no Pawth download; a boot loader without a theme stops before erasure.
            check = bash("""
                trap '[[ -z $WORK ]] || rm -rf -- "$WORK"' EXIT
                PENUMBRA_REF=$RELEASE_TAG PENUMBRA_URL=$DESKTOP PAWTH_URL=/nonexistent FILE_MANAGER=dolphin
                fetch_sources
                [[ -z $PAWTH_COMMIT && ! -e $WORK/pawth-build ]]
            """, env=env)
            self.assertEqual(check.returncode, 0, check.stderr)
            check = bash("""
                trap '[[ -z $WORK ]] || rm -rf -- "$WORK"' EXIT
                PENUMBRA_REF=$RELEASE_TAG PENUMBRA_URL=$DESKTOP PAWTH_URL=$COMPANION BOOTLOADER=limine
                fetch_sources
            """, env=env)
            self.assertNotEqual(check.returncode, 0)
            self.assertIn('no Limine theme', check.stderr)
            self.assertIn('No disk has been erased', check.stderr)

    def test_mrrp_preflight_fetches_the_branch_and_needs_its_penumbra_theme(self):
        theme = 'system/etc/mrrp/themes/penumbra/theme.slint'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {**os.environ, 'HOME': directory, 'GIT_CONFIG_NOSYSTEM': '1'}

            def commit(name, files):
                path = root / name
                git = ['git', '-C', str(path), '-c', 'user.name=Test', '-c', 'user.email=test@example.org']
                if not path.exists():
                    path.mkdir()
                    subprocess.run([*git, 'init', '-q', '-b', 'main'], env=env, check=True)
                for rel, text in files.items():
                    (path / rel).parent.mkdir(parents=True, exist_ok=True)
                    (path / rel).write_text(text)
                subprocess.run([*git, 'add', '.'], env=env, check=True)
                subprocess.run([*git, 'commit', '-qm', 'change'], env=env, check=True)
                return path, git

            penumbra, git = commit('penumbra', {'VERSION': '1.0.0\n'})
            subprocess.run([*git, 'tag', 'old'], env=env, check=True)
            commit('penumbra', {theme: 'export component Theme inherits Window { }\n'})
            mrrp, git = commit('mrrp', {'packaging/PKGBUILD': 'pkgname=(mrrp-git mrrp-preview-git)\nsource=(online)\n',
                                        'packaging/mrrp.install': '', 'rust-toolchain.toml': ''})
            head = subprocess.check_output([*git, 'rev-parse', 'HEAD'], env=env, text=True).strip()
            env.update(PENUMBRA=penumbra.as_uri(), MRRP=mrrp.as_uri(), DIRECTORY=directory)

            # What the interface asks before the review.
            for ref, ok, message in (('main', True, ''), ('old', False, 'has no theme for Mrrp'),
                                     ('gone', False, 'Could not look into Penumbra gone')):
                with self.subTest(ref=ref):
                    check = bash('PENUMBRA_URL=$PENUMBRA; check_mrrp_theme "$REF"', env={**env, 'REF': ref})
                    self.assertEqual(check.returncode == 0, ok, check.stderr)
                    self.assertIn(message, check.stderr)
            fetch = '''
                WORK=$DIRECTORY/work-$REF; mkdir "$WORK"
                git clone -q --branch "$REF" "$PENUMBRA" "$WORK/Penumbra"
                MRRP_URL=$MRRP MRRP_REF=main PENUMBRA_REF=$REF GREETER=mrrp
                fetch_mrrp; echo "$MRRP_COMMIT"; cat "$WORK/mrrp-build/PKGBUILD"; mrrp_recipe /build
            '''
            check = bash(fetch, env={**env, 'REF': 'main'})
            self.assertEqual(check.returncode, 0, check.stderr)
            lines = check.stdout.splitlines()
            self.assertEqual(lines[0], head)
            # Later lines of a PKGBUILD win: only the display manager, from the commit shown.
            self.assertEqual(lines[-2:], ['pkgname=(mrrp-git)', f'source=("mrrp::git+file:///build/mrrp.git#commit={head}")'])
            check = bash(fetch, env={**env, 'REF': 'old'})
            self.assertNotEqual(check.returncode, 0)
            self.assertIn('has no theme for Mrrp', check.stderr)
            self.assertIn('No disk has been erased', check.stderr)

    def test_mlem_preflight_fetches_its_release_and_needs_its_penumbra_theme(self):
        theme = 'boot/mlem/theme.toml'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {**os.environ, 'HOME': directory, 'GIT_CONFIG_NOSYSTEM': '1'}

            def commit(name, files):
                path = root / name
                git = ['git', '-C', str(path), '-c', 'user.name=Test', '-c', 'user.email=test@example.org']
                if not path.exists():
                    path.mkdir()
                    subprocess.run([*git, 'init', '-q', '-b', 'main'], env=env, check=True)
                for rel, text in files.items():
                    (path / rel).parent.mkdir(parents=True, exist_ok=True)
                    (path / rel).write_text(text)
                subprocess.run([*git, 'add', '.'], env=env, check=True)
                subprocess.run([*git, 'commit', '-qm', 'change'], env=env, check=True)
                return path, git

            penumbra, git = commit('penumbra', {'VERSION': '1.0.0\n'})
            subprocess.run([*git, 'tag', 'old'], env=env, check=True)
            commit('penumbra', {theme: '[theme]\nname = "Penumbra"\n'})
            mlem, git = commit('mlem', {'packaging/PKGBUILD': 'pkgname=(mlem-git mlem-preview-git)\nsource=(online)\n',
                                        'packaging/mlem.install': '', 'rust-toolchain.toml': ''})
            release = subprocess.check_output([*git, 'rev-parse', 'HEAD'], env=env, text=True).strip()
            subprocess.run([*git, 'tag', 'v1.0.1'], env=env, check=True)
            commit('mlem', {'README.md': 'development\n'})
            env.update(PENUMBRA=penumbra.as_uri(), MLEM=mlem.as_uri(), DIRECTORY=directory)

            for ref, ok, message in (('main', True, ''), ('old', False, 'has no theme for Mlem')):
                with self.subTest(ref=ref):
                    check = bash('PENUMBRA_URL=$PENUMBRA; check_mlem_theme "$REF"', env={**env, 'REF': ref})
                    self.assertEqual(check.returncode == 0, ok, check.stderr)
                    self.assertIn(message, check.stderr)
            fetch = '''
                WORK=$DIRECTORY/work-$REF; mkdir "$WORK"
                git clone -q --branch "$REF" "$PENUMBRA" "$WORK/Penumbra"
                MLEM_URL=$MLEM MLEM_REF=$MLEM_RELEASE_TAG PENUMBRA_REF=$REF SPLASH=mlem
                fetch_mlem; echo "$MLEM_COMMIT"; cat "$WORK/mlem-build/PKGBUILD"; mlem_recipe /build
            '''
            check = bash(fetch, env={**env, 'REF': 'main'})
            self.assertEqual(check.returncode, 0, check.stderr)
            lines = check.stdout.splitlines()
            # The pinned release, not the newer commit on main.
            self.assertEqual(lines[0], release)
            self.assertEqual(lines[-2:], ['pkgname=(mlem-git)', f'source=("mlem::git+file:///build/mlem.git#commit={release}")'])
            check = bash(fetch, env={**env, 'REF': 'old'})
            self.assertNotEqual(check.returncode, 0)
            self.assertIn('has no theme for Mlem', check.stderr)
            self.assertIn('No disk has been erased', check.stderr)

    def test_catnip_recipe_is_found_under_its_new_and_old_names(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {**os.environ, 'HOME': directory, 'GIT_CONFIG_NOSYSTEM': '1', 'DIRECTORY': directory}
            catnip = root / 'catnip'
            catnip.mkdir()

            def git(*args):
                subprocess.run(['git', '-C', str(catnip), '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                                *args], env=env, check=True)

            git('init', '-q')
            (catnip / 'rust-toolchain.toml').write_text('')
            for tag, name in (('none', None), ('v1.1.0', 'catnip-git'), ('v1.1.1', 'catnip-boot-git')):
                shutil.rmtree(catnip / 'packaging', ignore_errors=True)
                if name:
                    recipe = catnip / 'packaging/aur' / name
                    recipe.mkdir(parents=True)
                    (recipe / 'PKGBUILD').write_text(f'pkgname={name}\n')
                    (recipe / 'catnip.install').write_text('')
                git('add', '-A')
                git('commit', '-qm', tag)
                git('tag', tag)
                with self.subTest(tag=tag):
                    check = bash('''
                        WORK=$DIRECTORY/work-$REF; mkdir -p "$WORK/Penumbra/boot/catnip"
                        touch "$WORK/Penumbra/boot/catnip/theme.toml"
                        CATNIP_URL=$DIRECTORY/catnip CATNIP_REF=$REF
                        fetch_catnip; cat "$WORK/catnip-build/PKGBUILD"; test -f "$WORK/catnip-build/catnip.install"
                    ''', env={**env, 'REF': tag})
                    self.assertEqual(check.returncode == 0, bool(name), check.stderr)
                    if name:
                        self.assertEqual(check.stdout, f'pkgname={name}\n')
                    else:
                        self.assertIn('lacks its Arch package recipe', check.stderr)

    def test_pins_and_the_mlem_theme_in_this_checkout(self):
        pins = bash('printf "%s\\n" "$RELEASE_TAG" "$CATNIP_RELEASE_TAG" "$MRRP_RELEASE_TAG" "$MLEM_RELEASE_TAG"')
        self.assertEqual(pins.stdout.split(), ['v' + (ROOT / 'VERSION').read_text().strip(), 'v1.1.1', 'v1.1.0', 'v1.0.1'])
        self.assertTrue((ROOT / bash('printf %s "$MLEM_THEME"').stdout).is_file())

    def test_graphics_detects_hybrid_gpus_but_ignores_nvidia_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            devices = Path(directory)
            for slot, vendor, pci_class, driver in [
                ('00:02.0', '0x8086', '0x030000', 'xe'),
                ('01:00.0', '0x10de', '0x030200', 'nouveau'),
                ('01:00.1', '0x10de', '0x040300', 'snd_hda_intel'),
                ('02:00.0', '0x1002', '0x030000', 'amdgpu'),
            ]:
                path = devices / slot
                path.mkdir()
                (path / 'vendor').write_text(vendor)
                (path / 'class').write_text(pci_class)
                (path / 'driver').symlink_to('/fake/drivers/' + driver)
            result = bash('detect_graphics "$TEST_DEVICES"; echo "$GPU_INTEL $GPU_AMD $GPU_NVIDIA"; echo "$GPU_EARLY_MODULES"',
                          env={**os.environ, 'TEST_DEVICES': directory})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ['1 1 1', ' xe amdgpu'])
            shutil.rmtree(devices / '01:00.0')
            result = bash('detect_graphics "$TEST_DEVICES"; echo "$GPU_NVIDIA"',
                          env={**os.environ, 'TEST_DEVICES': directory})
            self.assertEqual(result.stdout.strip(), '0')

    def test_graphics_package_selection(self):
        cases = [
            ('1 0 0 none', {'vulkan-intel', 'lib32-vulkan-intel'}, {'nvidia-utils', 'vulkan-radeon'}),
            ('0 1 0 none', {'vulkan-radeon', 'lib32-vulkan-radeon'}, {'nvidia-utils', 'vulkan-intel'}),
            ('1 0 1 open', {'nvidia-open-dkms', 'linux-headers', 'lib32-nvidia-utils', 'nvidia-prime',
                            'vulkan-intel', 'lib32-vulkan-intel', 'egl-wayland'}, {'vulkan-nouveau'}),
            ('0 0 1 nouveau', {'vulkan-nouveau', 'lib32-vulkan-nouveau'}, {'nvidia-utils', 'nvidia-open-dkms'}),
            ('0 0 0 none', {'mesa', 'lib32-mesa'}, {'nvidia-utils', 'vulkan-intel', 'vulkan-radeon'}),
        ]
        for values, included, excluded in cases:
            with self.subTest(values=values):
                result = bash('read -r GPU_INTEL GPU_AMD GPU_NVIDIA GPU_NVIDIA_DRIVER <<< "' + values +
                              '"; graphics_packages; printf "%s\\n" "${GPU_PACKAGES[@]}"')
                self.assertEqual(result.returncode, 0, result.stderr)
                packages = set(result.stdout.splitlines())
                self.assertTrue(included <= packages)
                self.assertFalse(excluded & packages)

    def test_graphics_follow_kernel_and_video_decoding(self):
        result = bash('GPU_INTEL=1 GPU_AMD=0 GPU_NVIDIA=1 GPU_NVIDIA_DRIVER=open KERNEL=linux-zen GPU_VIDEO_ACCEL=yes; '
                      'graphics_packages; printf "%s\\n" "${GPU_PACKAGES[@]}"')
        self.assertEqual(result.returncode, 0, result.stderr)
        packages = set(result.stdout.split())
        self.assertTrue({'linux-zen-headers', 'intel-media-driver', 'libva-nvidia-driver', 'libva-utils'} <= packages)
        self.assertNotIn('linux-headers', packages)
        result = bash('GPU_INTEL=1 GPU_AMD=1 GPU_NVIDIA=0 GPU_NVIDIA_DRIVER=none GPU_VIDEO_ACCEL=no; '
                      'graphics_packages; printf "%s\\n" "${GPU_PACKAGES[@]}"')
        self.assertFalse({'intel-media-driver', 'libva-utils', 'libva-nvidia-driver'} & set(result.stdout.split()))

    def test_nvidia_early_modules_survive_base_config_and_keep_igpu_first(self):
        result = bash('''
GPU_EARLY_MODULES=' xe amdgpu' GPU_NVIDIA_DRIVER=open
config=$(graphics_initramfs_config)
MODULES=()
eval "$config"
printf '%s\\n' "${MODULES[@]}"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ['xe', 'amdgpu', 'nvidia', 'nvidia_modeset', 'nvidia_uvm', 'nvidia_drm'])
        result = bash("GPU_EARLY_MODULES='' GPU_NVIDIA_DRIVER=nouveau; graphics_initramfs_config")
        self.assertNotIn('nvidia', result.stdout)

    def test_help_and_bash_syntax(self):
        for path in (INSTALLER, ROOT / 'install.sh'):
            result = subprocess.run(['bash', '-n', str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(['bash', str(INSTALLER), '--help'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Erases a whole disk', result.stdout)

    def test_partition_paths(self):
        result = bash('for disk in /dev/sda /dev/vda /dev/nvme0n1 /dev/mmcblk0; do partition_path "$disk" 3; done')
        self.assertEqual(result.stdout.splitlines(), ['/dev/sda3', '/dev/vda3', '/dev/nvme0n1p3', '/dev/mmcblk0p3'])

    def test_rejects_non_block_disk(self):
        result = bash('DISK=/dev/null; validate_disk')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('whole disk', result.stderr)

    def test_empty_disk_is_accepted(self):
        result = bash(INVENTORY + 'check_disk_usage')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_disk_in_use_is_rejected(self):
        cases = [
            ('TEST_MOUNTS=/run/archiso/bootmnt', 'mounted/in use'),
            ('TEST_MOUNTS="[SWAP]"', 'mounted/in use'),
            ('TEST_KIND=crypt', 'mapped device'),
            ('TEST_HOLDERS=/sys/class/block/testdisk/holders/dm-0', 'active holders'),
            ('TEST_SWAP=/dev/testdisk1', 'active swap'),
            ('TEST_SWAP=/swapfile; TEST_SOURCE=/dev/testdisk1', 'active swap'),
            ('TEST_LOOP=/images/arch.iso; TEST_SOURCE=/dev/testdisk1', 'loop device'),
        ]
        for setup, message in cases:
            with self.subTest(setup=setup):
                result = bash(INVENTORY + setup + '; check_disk_usage')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)

    def test_other_disks_swap_is_allowed(self):
        result = bash(INVENTORY + 'TEST_SWAP=/dev/other1; TEST_SOURCE=/dev/other1; check_disk_usage')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_inventory_failure_does_not_allow_erasure(self):
        for command in ('lsblk', 'swapon', 'losetup', 'find'):
            with self.subTest(command=command):
                result = bash(INVENTORY + command + '() { return 1; }; check_disk_usage')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Could not inspect', result.stderr)

    def test_confirmation_must_match_exactly(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, 'TEST_TARGET': directory}
            script = '''
TARGET=$TEST_TARGET DISK=/dev/testdisk SWAP_GIB=8
HOSTNAME=pc DESKTOP_USER=lia SUDO_USER_ENABLED=no LOCALE=en_US.UTF-8 TIMEZONE=UTC
validate_disk() { :; }
findmnt() { :; }
lsblk() { :; }
# Even a regression must never invoke the real destructive tools.
wipefs() { echo DESTRUCTIVE_COMMAND; exit 99; }
sfdisk() { echo DESTRUCTIVE_COMMAND; exit 99; }
partition_disk
'''
            for response in ('', 'yes\n', 'ERASE /dev/other\n', 'erase /dev/testdisk\n'):
                with self.subTest(response=response):
                    result = bash(script, stdin=response, env=env)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn('DESTRUCTIVE_COMMAND', result.stdout)

    def test_boot_entries_use_target_uuid_and_offer_console(self):
        result = bash('refind_config 1234-abcd')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count('root=UUID=1234-abcd'), 2)
        self.assertIn('rw quiet splash', result.stdout)
        self.assertIn('rw systemd.unit=multi-user.target', result.stdout)
        self.assertNotIn('archisodevice', result.stdout)
        self.assertNotIn('root=/dev/', result.stdout)

    def test_catnip_config_is_valid_toml_with_splash_and_console(self):
        import tomllib
        result = bash('catnip_config 1234-abcd')
        self.assertEqual(result.returncode, 0, result.stderr)
        config = tomllib.loads(result.stdout)
        self.assertEqual(config['display']['theme'], 'penumbra')
        main, console = config['entry']
        self.assertEqual(main['options'], 'root=UUID=1234-abcd rw quiet splash')
        self.assertEqual(main['kernel'], '/vmlinuz-linux')
        self.assertEqual(console['parent'], 'arch')
        self.assertIn('systemd.unit=multi-user.target', console['options'])
        self.assertNotIn('splash', console['options'])
        self.assertTrue(result.stdout.isascii(), 'Use firmware-safe menu labels')
        self.assertTrue((ROOT / 'boot/catnip/theme.toml').is_file())
        self.assertTrue((ROOT / 'boot/catnip/icons/arch.png').is_file())
        self.assertNotIn('handoff', config['display'])

    def test_kernel_arguments_follow_the_boot_splash(self):
        import tomllib
        for splash, args in (('plymouth', 'quiet splash'), ('mlem', 'quiet'), ('none', 'quiet')):
            with self.subTest(splash=splash):
                setup = f'SPLASH={splash}; '
                self.assertIn(f'"root=UUID=1 rw {args}"', bash(setup + 'refind_config 1').stdout)
                self.assertIn(f'    cmdline: root=UUID=1 rw {args}\n', bash(setup + 'limine_config 1').stdout)
                self.assertIn(f'GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 {args}"', bash(setup + 'grub_defaults').stdout)
                config = tomllib.loads(bash(setup + 'catnip_config 1').stdout)
                self.assertEqual(config['entry'][0]['options'], f'root=UUID=1 rw {args}')
                # Catnip leaves its picture on the screen only for Mlem, which goes on from it.
                self.assertEqual(config['display'].get('handoff'), 'image' if splash == 'mlem' else None)
                self.assertEqual(bash(setup + 'splash_label').returncode, 0)

    def test_bootloader_paths_and_labels(self):
        for loader, label, path in (('refind', 'rEFInd', r'\EFI\refind\refind_x64.efi'),
                                    ('grub', 'GRUB', r'\EFI\grub\grubx64.efi'),
                                    ('limine', 'Limine', r'\EFI\limine\BOOTX64.EFI'),
                                    ('catnip', 'Catnip', r'\EFI\catnip\catnipx64.efi')):
            with self.subTest(loader=loader):
                result = bash(f'BOOTLOADER={loader}; printf "%s|%s" "$(bootloader_label)" "$(bootloader_path)"')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f'{label}|{path}')
        self.assertNotEqual(bash('BOOTLOADER=systemd-boot; bootloader_path').returncode, 0)

    def test_manual_entry_icons_resolve_from_esp_root_for_both_loaders(self):
        for efi_dir in ('/EFI/refind', '/EFI/BOOT'):
            with self.subTest(efi_dir=efi_dir), tempfile.TemporaryDirectory() as directory:
                esp = Path(directory)
                loader_dir = esp / efi_dir.lstrip('/')
                result = bash('''
copy_boot_tree "$TEST_THEME" "$TEST_LOADER/themes/penumbra"
refind_config 1234-abcd "$TEST_EFI_DIR"
''', env={**os.environ, 'TEST_THEME': str(ROOT / 'boot/refind'),
          'TEST_LOADER': str(loader_dir), 'TEST_EFI_DIR': efi_dir})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.isascii(), 'Use firmware-safe menu labels')
                icons = re.findall(r'^\s+icon (.+)$', result.stdout, re.M)
                self.assertEqual(len(icons), 2)
                for icon in icons:
                    # rEFInd resolves manual icons from the volume, not the config directory.
                    self.assertTrue(icon.startswith(efi_dir + '/'))
                    self.assertEqual((esp / icon.lstrip('/')).read_bytes(),
                                     (ROOT / 'boot/refind/icons/os_arch.png').read_bytes())
                include = re.search(r'^include (.+)$', result.stdout, re.M).group(1)
                self.assertTrue((loader_dir / include).is_file())

    def test_boot_tree_copy_is_metadata_free_and_retryable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'icons').mkdir()
            (source / 'icons/os_arch.png').write_bytes(b'icon')
            (source / 'theme.conf').write_text('theme')
            destination = root / 'esp/themes/penumbra'
            destination.mkdir(parents=True)
            (destination / 'theme.conf').write_text('incomplete')
            result = bash('''
cp() {
    # Model the ownership/mode restriction that the ext4-only tests missed.
    [[ " $* " == *" --no-preserve=ownership,mode "* ]] || return 1
    [[ " $* " != *" -a "* && " $* " != *" --preserve"* ]] || return 1
    command cp "$@"
}
copy_boot_tree "$TEST_SOURCE" "$TEST_DEST"
copy_boot_tree "$TEST_SOURCE" "$TEST_DEST"
''', env={**os.environ, 'TEST_SOURCE': str(source), 'TEST_DEST': str(destination)})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((destination / 'theme.conf').read_text(), 'theme')
            self.assertEqual((destination / 'icons/os_arch.png').read_bytes(), b'icon')
            self.assertFalse((destination / 'source').exists())

    def test_offline_system_services_are_never_started(self):
        with tempfile.TemporaryDirectory() as directory:
            result = bash('''
OFFLINE=1 BACKUP=$HOME SERVICES=()
UNIT_DIRS=("$HOME/units") DISPLAY_MANAGER_LINK=$HOME/display-manager.service
mkdir "$HOME/units"; touch "$HOME/units/sddm.service"
systemctl() { printf '%s\\n' "$*" >> "$HOME/calls"; }
enable_services
cat "$HOME/calls"
''', env={**os.environ, 'HOME': directory}, installer=ROOT / 'install.sh')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('enable --force sddm', result.stdout)
            self.assertNotIn('--now', result.stdout)
            self.assertNotIn('daemon-reload', result.stdout)

    @unittest.skipUnless(shutil.which('systemctl') and Path('/usr/lib/systemd/user/gnome-keyring-daemon.socket').exists(),
                         'needs systemd and the keyring socket for offline integration')
    def test_offline_user_service_enable_without_a_bus(self):
        # Real systemctl, isolated HOME, no D-Bus or XDG paths: detect accidental manager calls.
        with tempfile.TemporaryDirectory() as directory:
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith('XDG_') and k != 'DBUS_SESSION_BUS_ADDRESS'}
            env['HOME'] = directory
            result = bash('OFFLINE=1; BACKUP=$HOME/backup; mkdir -p "$BACKUP"; configure_keyring',
                          env=env, installer=ROOT / 'install.sh')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(directory) / '.config/systemd/user/sockets.target.wants/gnome-keyring-daemon.socket').is_symlink())


    # ─── Settings from penumbra-install-tui.py ───

    GOOD_SETTINGS = dict(
        DISK='/dev/testdisk', ROOT_FS='btrfs', SNAPSHOTS='yes', SWAP_MODE='partition', SWAP_GIB='8',
        KERNEL='linux', BOOTLOADER='catnip', GPU_NVIDIA_DRIVER='none', GPU_VIDEO_ACCEL='yes',
        SOF_FIRMWARE='yes', PRINTING='no', TIMEZONE='UTC', LOCALE='en_US.UTF-8', KEYMAP='us',
        LAYOUT='us', HOSTNAME='penumbra', DESKTOP_USER='penumbratest', SUDO_USER_ENABLED='yes',
        LOGIN_SHELL='fish', GREETER='mrrp', FILE_MANAGER='pawth', EDITOR_CONFIG='yes',
        EXTRA_PACKAGES='bat git-delta',
        SPLASH='mlem', PENUMBRA_REF='v1.1.1', PAWTH_REF='v1.0.0', CATNIP_REF='v1.1.1', MRRP_REF='v1.1.0',
        MLEM_REF='v1.0.1')

    # Validation reads only inventories: the disk, keymap and size checks are mocked.
    VALIDATION_MOCKS = """
validate_disk() { :; }
blockdev() { echo $((64 * 1024 * 1024 * 1024)); }
localectl() { printf 'us\\nfr\\nde-latin1\\n'; }
loadkeys() { :; }
mkfs.btrfs() { :; }
btrfs() { :; }
GPU_INTEL=1 GPU_AMD=0 GPU_NVIDIA=0
"""

    def settings_file(self, directory, lines):
        path = Path(directory) / 'settings'
        path.write_text(''.join(line + '\n' for line in lines))
        return path

    def validate(self, **changes):
        values = {**self.GOOD_SETTINGS, **changes}
        with tempfile.TemporaryDirectory() as directory:
            path = self.settings_file(directory, [f'{key}={value}' for key, value in values.items()])
            return bash(self.VALIDATION_MOCKS + 'load_settings "$SETTINGS"; validate_settings; echo "OK $SWAP_GIB"',
                        env={**os.environ, 'SETTINGS': str(path)})

    def test_settings_are_read_without_evaluation(self):
        with tempfile.TemporaryDirectory() as directory:
            values = {**self.GOOD_SETTINGS, 'HOSTNAME': '$(touch "$PWNED")', 'EXTRA_PACKAGES': '`touch "$PWNED"`'}
            path = self.settings_file(directory, [f'{key}={value}' for key, value in values.items()])
            env = {**os.environ, 'SETTINGS': str(path), 'PWNED': str(Path(directory) / 'pwned')}
            result = bash('load_settings "$SETTINGS"; printf "%s\\n" "$HOSTNAME" "$EXTRA_PACKAGES"', env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [values['HOSTNAME'], values['EXTRA_PACKAGES']])
            self.assertFalse((Path(directory) / 'pwned').exists())
            good = [f'{key}={value}' for key, value in self.GOOD_SETTINGS.items()]
            for lines, message in ((good + ['PATH=/tmp'], 'Unknown setting'),
                                   (good + ['KERNEL=linux'], 'Duplicate setting'),
                                   (good[1:], 'Missing setting: DISK'),
                                   (good + ['just text'], 'Malformed')):
                with self.subTest(message=message):
                    path = self.settings_file(directory, lines)
                    result = bash('load_settings "$SETTINGS"', env=env)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)

    @unittest.skipUnless(Path('/usr/share/zoneinfo/UTC').exists() and Path('/usr/share/i18n/SUPPORTED').exists(),
                         'needs tzdata and glibc locale lists')
    def test_validate_settings(self):
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'OK 8')
        result = self.validate(SWAP_MODE='zram')
        self.assertEqual(result.stdout.strip(), 'OK 0', result.stderr)
        cases = [
            (dict(ROOT_FS='xfs'), 'Invalid root filesystem'),
            (dict(ROOT_FS='ext4'), 'need a btrfs'),
            (dict(SWAP_GIB='0'), 'whole number'),
            (dict(SWAP_GIB='32'), 'too small'),
            (dict(KERNEL='linux-hardened'), 'Invalid kernel'),
            (dict(BOOTLOADER='systemd-boot'), 'Invalid boot loader'),
            (dict(SPLASH='bootsplash'), 'Invalid boot splash'),
            (dict(GPU_NVIDIA_DRIVER='open'), 'without a detected NVIDIA'),
            (dict(PRINTING='maybe'), 'yes or no'),
            (dict(TIMEZONE='../../etc/passwd'), 'Unknown timezone'),
            (dict(LOCALE='xx_YY.UTF-8'), 'Unsupported locale'),
            (dict(KEYMAP='nope'), 'Unknown console keymap'),
            (dict(LAYOUT='us;reboot'), 'Invalid desktop layout'),
            (dict(HOSTNAME='-bad'), 'Invalid hostname'),
            (dict(DESKTOP_USER='root'), 'Invalid username'),
            (dict(DESKTOP_USER='bin'), 'system account'),
            (dict(LOGIN_SHELL='zsh'), 'Invalid login shell'),
            (dict(GREETER='gdm'), 'Invalid login screen'),
            (dict(FILE_MANAGER='thunar'), 'Invalid file manager'),
            (dict(EXTRA_PACKAGES='vim $(id)'), 'Invalid package name'),
            (dict(PENUMBRA_REF='03f9dce408753fecc090833ec573255a5093a225'), 'needs a branch or tag'),
            (dict(PAWTH_REF='../main'), 'Invalid Pawth'),
            (dict(CATNIP_REF='-main'), 'Catnip needs'),
            (dict(MRRP_REF='a..b'), 'Mrrp needs'),
            (dict(MLEM_REF='v1.0.0.lock'), 'Mlem needs'),
        ]
        for changes, message in cases:
            with self.subTest(changes=changes):
                result = self.validate(**changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)

    def test_check_disk_option_is_read_only_validation(self):
        result = subprocess.run(['bash', str(INSTALLER), '--check-disk', '/dev/null'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('whole disk', result.stderr)

    def test_partition_layouts(self):
        result = bash('SWAP_MODE=partition SWAP_GIB=12; partition_layout; echo ---; SWAP_MODE=zram; partition_layout; layout_label')
        self.assertEqual(result.returncode, 0, result.stderr)
        with_swap, without = result.stdout.split('---\n')
        self.assertEqual(with_swap.splitlines(), ['label: gpt', 'size=1GiB, type=U, name="EFI System"',
                                                  'size=12GiB, type=S, name="Linux swap"', 'type=L, name="Arch Linux"'])
        self.assertNotIn('swap"', without)
        self.assertIn('swap on zram', without)

    def test_btrfs_and_kernel_reach_every_boot_entry(self):
        import tomllib
        for function in ('refind_config', 'catnip_config', 'limine_config'):
            with self.subTest(function=function):
                result = bash(f'ROOT_FS=btrfs KERNEL=linux-lts; {function} 1234-abcd')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.count('root=UUID=1234-abcd rw rootflags=subvol=@'), 2)
                self.assertIn('vmlinuz-linux-lts', result.stdout)
                self.assertIn('initramfs-linux-lts.img', result.stdout)
                self.assertNotIn('vmlinuz-linux"', result.stdout)
                self.assertTrue(result.stdout.isascii(), 'Use firmware-safe menu labels')
        config = tomllib.loads(bash('ROOT_FS=btrfs; catnip_config 1234-abcd').stdout)
        self.assertEqual(config['entry'][0]['options'], 'root=UUID=1234-abcd rw rootflags=subvol=@ quiet splash')

    def test_limine_config_keeps_install_boot_block_and_linux_entries(self):
        spec = importlib.util.spec_from_file_location('boot', ROOT / 'tools/install-boot.py')
        boot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(boot)
        config = bash('limine_config 1234-abcd').stdout
        # The same managed block as install.sh --boot-only, so reapplying the theme changes nothing.
        self.assertEqual(boot.limine_theme(config, 'boot():/limine/penumbra/background.png'), config)
        entries = list(boot.limine_entries(config))
        self.assertEqual([protocol for protocol, _ in entries], ['linux', 'linux'])
        self.assertTrue(all(len(cmdlines) == 1 for _, cmdlines in entries))
        lines = config.splitlines()
        first_entry = next(i for i, line in enumerate(lines) if line.startswith('/'))
        self.assertLess(lines.index('timeout: 5'), first_entry)
        self.assertIn('    path: boot():/vmlinuz-linux', lines)
        self.assertIn('    module_path: boot():/initramfs-linux.img', lines)
        self.assertIn('    cmdline: root=UUID=1234-abcd rw quiet splash', lines)
        self.assertTrue((ROOT / 'boot/limine/background.png').is_file())
        hook = bash('limine_pacman_hook').stdout
        self.assertIn('Target = limine', hook)
        self.assertIn('/boot/EFI/BOOT/BOOTX64.EFI', hook)

    def test_grub_defaults_and_console_entry(self):
        defaults = bash('grub_defaults').stdout
        # install-boot.py replaces exactly this block when the theme is reapplied.
        self.assertRegex(defaults, r'\n# BEGIN PENUMBRA GRUB\nGRUB_THEME="/boot/grub/themes/penumbra/theme.txt"\n'
                                   r'GRUB_TERMINAL_OUTPUT="gfxterm"\n# END PENUMBRA GRUB\n')
        self.assertIn('GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 quiet splash"', defaults)
        self.assertTrue((ROOT / 'boot/grub/theme.txt').is_file())
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / '41_penumbra_console'
            script.write_text(bash('ROOT_FS=btrfs KERNEL=linux-zen; grub_console_entry ROOTUUID ESPUUID').stdout)
            output = subprocess.run(['sh', str(script)], capture_output=True, text=True, check=True).stdout
        self.assertTrue(output.startswith("menuentry 'Arch Linux - console recovery'"))
        self.assertIn('search --no-floppy --fs-uuid --set=root ESPUUID', output)
        self.assertIn('linux /vmlinuz-linux-zen root=UUID=ROOTUUID rw rootflags=subvol=@ systemd.unit=multi-user.target', output)
        self.assertIn('initrd /initramfs-linux-zen.img', output)
        self.assertNotIn('#!/bin/sh', output)

    def test_mkinitcpio_hooks(self):
        self.assertEqual(bash('mkinitcpio_hooks').stdout.split()[-2:], ['filesystems', 'fsck'])
        hooks = bash('BOOTLOADER=catnip SNAPSHOTS=yes; mkinitcpio_hooks').stdout.split()
        self.assertEqual(hooks[-3:], ['filesystems', 'sd-catnip-overlay', 'fsck'])
        self.assertIn('plymouth', hooks)
        self.assertNotIn('sd-catnip-overlay', bash('BOOTLOADER=grub SNAPSHOTS=yes; mkinitcpio_hooks').stdout)
        # Each splash hook right after systemd's, which Mlem's needs.
        for splash, after in (('plymouth', ['plymouth']), ('mlem', ['mlem']), ('none', [])):
            with self.subTest(splash=splash):
                hooks = bash(f'SPLASH={splash}; mkinitcpio_hooks').stdout.split()
                self.assertEqual(hooks[:2 + len(after)], ['base', 'systemd', *after, 'autodetect'][:2 + len(after)])
                self.assertEqual(hooks[2 + len(after)], 'autodetect')
                self.assertFalse({'plymouth', 'mlem'} - set(after) & set(hooks))

    def test_planned_packages(self):
        def planned(setup):
            result = bash(setup + '; planned_packages; printf "%s\\n" "${PLANNED_PACKAGES[@]}"')
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.split()
        packages = planned('BOOTLOADER=grub ROOT_FS=btrfs SWAP_MODE=zram FILE_MANAGER=dolphin PRINTING=yes '
                           'SNAPSHOTS=yes KERNEL=linux-lts EXTRA_PACKAGES="bat lazygit"')
        self.assertTrue({'grub', 'btrfs-progs', 'zram-generator', 'dolphin', 'archlinux-xdg-menu', 'cups',
                         'snapper', 'snap-pac', 'linux-lts', 'bat', 'lazygit', 'sof-firmware'} <= set(packages))
        self.assertNotIn('linux', packages)
        packages = planned('BOOTLOADER=catnip SOF_FIRMWARE=no')
        self.assertIn('rustup', packages)
        self.assertFalse({'refind', 'grub', 'limine', 'catnip', 'sof-firmware', 'btrfs-progs', 'dolphin'} & set(packages))
        self.assertIn('refind', planned('BOOTLOADER=refind'))
        self.assertIn('limine', planned('BOOTLOADER=limine'))
        # The login screen: SDDM from the repositories by default, Mrrp from source.
        packages = planned(':')
        self.assertIn('sddm', packages)
        self.assertNotIn('rustup', packages)
        packages = planned('GREETER=mrrp')
        self.assertIn('rustup', packages)
        self.assertNotIn('sddm', packages)
        # The boot splash: Plymouth from the repositories by default; Mlem, which conflicts with it,
        # from source.
        self.assertIn('plymouth', planned(':'))
        packages = planned('SPLASH=mlem')
        self.assertIn('rustup', packages)
        self.assertNotIn('plymouth', packages)
        packages = planned('SPLASH=none')
        self.assertFalse({'plymouth', 'rustup'} & set(packages))

    def test_target_fstab_drops_subvolid_and_adds_only_our_swap(self):
        result = bash("""
genfstab() {
    printf 'UUID=R / btrfs rw,noatime,compress=zstd:1,ssd,space_cache=v2,subvolid=256,subvol=/@ 0 0\\n'
    printf 'UUID=R /home btrfs rw,noatime,subvolid=257,subvol=/@home 0 0\\n'
    printf 'UUID=R /.snapshots btrfs rw,noatime,subvol=/@snapshots,subvolid=260 0 0\\n'
    printf '/dev/zram0 none swap defaults 0 0\\n'
}
blkid() { echo SWAPUUID; }
SWAP_PART=/dev/testdisk2; target_fstab
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('subvolid', result.stdout)
        self.assertIn('rw,noatime,compress=zstd:1,ssd,space_cache=v2,subvol=/@ 0 0', result.stdout)
        self.assertIn('rw,noatime,subvol=/@snapshots 0 0', result.stdout)
        self.assertNotIn('zram0', result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith('UUID=SWAPUUID none swap defaults 0 0'))
        self.assertNotIn('swap defaults', bash("genfstab() { :; }; SWAP_PART=''; target_fstab").stdout)

    @unittest.skipUnless(Path('/etc/pacman.conf').exists(), 'needs pacman.conf')
    def test_package_check_reports_missing_names(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, 'CHECK_DIR': str(Path(directory) / 'check')}
            mock = """
PACKAGE_CHECK_DIR=$CHECK_DIR
pacman() {
    if [[ " $* " == *' -Sy '* ]]; then
        mkdir -p "$PACKAGE_CHECK_DIR/db/sync"; : > "$PACKAGE_CHECK_DIR/db/sync/core.db"; return 0
    fi
    local argument status=0
    for argument; do
        if [[ $argument == *missing* ]]; then echo "error: target not found: $argument" >&2; status=1; fi
    done
    return $status
}
"""
            result = bash(mock + 'check_repo_packages bat lazygit', env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('[multilib]', (Path(directory) / 'check/pacman.conf').read_text())
            result = bash(mock + 'check_repo_packages bat missing-one also-missing', env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Not in the Arch repositories: missing-one also-missing', result.stderr)

    def test_snapper_and_catnip_snapshot_configuration(self):
        import tomllib
        with tempfile.TemporaryDirectory() as directory:
            template = Path(directory) / 'default'
            template.write_text('SUBVOLUME="/home"\nFSTYPE="ext4"\nNUMBER_LIMIT="50"\nTIMELINE_CREATE="yes"\n'
                                'TIMELINE_LIMIT_HOURLY="10"\nTIMELINE_LIMIT_YEARLY="10"\n')
            result = bash('snapper_root_config "$TEMPLATE"', env={**os.environ, 'TEMPLATE': str(template)})
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        for line in ('SUBVOLUME="/"', 'FSTYPE="btrfs"', 'NUMBER_LIMIT="20"', 'TIMELINE_CREATE="yes"',
                     'TIMELINE_LIMIT_HOURLY="5"', 'TIMELINE_LIMIT_YEARLY="0"'):
            self.assertIn(line, lines)
        group = tomllib.loads(bash('catnipctl_config').stdout)['snapshots']['group'][0]
        self.assertEqual((group['provider'], group['path'], group['subvolume']),
                         ('snapper', '/.snapshots', '/@snapshots/{name}/snapshot'))
        self.assertEqual(bash('printf "%s\\n" "${BTRFS_SUBVOLUMES[@]}"').stdout.split()[0], '@:/')


if __name__ == '__main__':
    unittest.main()
