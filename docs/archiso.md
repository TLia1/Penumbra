# Install Arch Linux with Penumbra

`tools/penumbra-install.sh` installs Arch Linux and Penumbra on a **64-bit x86 UEFI
machine booted from ArchISO**, with Secure Boot disabled. It **erases one whole
disk**. It does not preserve Windows, other installations or existing partitions.

It has two parts, which must be copied to the ISO together (see
[Put the installer in your Arch ISO](#put-the-installer-in-your-arch-iso)):

| File | Role |
|---|---|
| `tools/penumbra-install.sh` | The installer itself: checks, partitioning, installation and the chroot stage. Installed as `penumbra-install`. |
| `tools/penumbra-install-tui.py` | The full-screen settings interface. It only writes a settings file; it never touches a disk. Python's standard library only (curses), since the stock ISO has Python but no `dialog`. Found beside `penumbra-install` or in `/usr/local/lib/penumbra/`. |

`penumbra-install` runs the interface, then checks **every** setting again itself,
reads the settings file as plain `KEY=VALUE` text (it is never executed), looks
up every package in the Arch repositories and downloads the sources. Only then
does it show the final summary and ask you to type `ERASE /dev/your-disk`.

Root and user passwords are entered directly into `passwd` on the new system,
at the start of the chroot stage, never stored in arguments or a settings file.
Everything after the passwords runs without questions.

> **Two commands are named `penumbra-install`.** On the ISO, it is this
> installer, which erases a disk; it refuses to run anywhere but on ArchISO. On
> an installed system, it is the command of the `penumbra-desktop` package, which
> applies or updates the desktop and never touches partitions (see the
> [release guide](releases.md)).

## The interface

```
 Disk
   Installation disk       /dev/nvme0n1  1.0 TB  Samsung SSD 980
   Root filesystem         Btrfs (zstd, subvolumes)
   Snapshots               snapper + Catnip boot menu
   Swap                    zram (in memory)
 System
   Kernel                  linux
   Boot loader             Catnip (built from source)
 ...
 Up/Down move   Enter change   I install   Q quit
```

The main screen lists every setting with its current value and a description of
the selected row. **Enter** changes a setting, **I** goes to the review page,
**Q** leaves without changing anything. Long lists (disks, timezones, locales,
keymaps, layouts, revisions) can be searched by typing. Settings that are not
filled in yet, such as the disk and the username, are reported when you try to
install, and the cursor moves to the first one.

Before the settings, the interface checks HTTPS connectivity. Offline, it offers
`iwctl` for Wi-Fi, a shell for other repairs, a retry (after plugging in
Ethernet) or quitting. It then waits for NTP to set the clock, since TLS and
pacman need a correct time.

Preview the interface on any Linux machine. The demo invents disks and changes
nothing, then prints the settings it would have passed to the installer:

```bash
python3 tools/penumbra-install-tui.py --demo
```

The terminal must be at least 64×18; the Linux console's 80×25 is enough.

### Settings

| Section | Setting | Choices (default first) |
|---|---|---|
| Disk | Installation disk | Every disk is listed; disks too small for the 1 GiB EFI partition and a 32 GiB root, mounted disks, the ISO's own USB and disks used by swap, loop or mapped devices cannot be selected. |
| | Root filesystem | **ext4**, or **Btrfs** with subvolumes (see [Btrfs and snapshots](#btrfs-and-snapshots)) |
| | Snapshots | With Btrfs: snapper on (default) or off |
| | Swap | **Swap partition** (size in GiB, 8 by default), **zram** (compressed in RAM, half of it up to 8 GiB, through `zram-generator`) or **none** |
| System | Kernel | **linux**, linux-lts or linux-zen. The NVIDIA DKMS driver gets that kernel's headers. |
| | Boot loader | **rEFInd**, GRUB, Limine or Catnip (see [Boot setup](#boot-setup)) |
| | Boot splash | **Plymouth**, [Mlem](https://github.com/TLia1/mlem) (built from source) or none (see [Boot splash](#boot-splash)) |
| | Timezone, language (locale) | Searchable lists |
| | Console keyboard | Searchable list. The keymap is loaded at once on the ISO console, and suggests the desktop layout until you choose one. |
| | Hostname | `penumbra` by default |
| Drivers and hardware | NVIDIA driver | Only when an NVIDIA GPU is detected, with no default (see [Graphics drivers](#graphics-drivers)) |
| | Video decoding | VA-API drivers for Intel and NVIDIA open: on by default |
| | Audio firmware | `sof-firmware`, needed by the audio of most recent laptops: on by default |
| | Printing | CUPS, a PDF printer and `system-config-printer`: off by default |
| Account | Username | Required; checked against system accounts and groups |
| | Administrator (sudo) | Password-protected sudo through `wheel`: on by default |
| | Login shell | **fish** (Penumbra's) or bash (fish stays installed for the terminal) |
| Desktop | Login screen | **SDDM** from the repositories, or [Mrrp](https://github.com/TLia1/mrrp) (built from source), each with its Penumbra theme (see [Login screen](#login-screen)) |
| | File manager | **Pawth** (built from source) or Dolphin |
| | Desktop keyboard | Searchable list of layouts, or several such as `us,fr` |
| | Neovim setup | On by default (`penumbra-editor`) |
| | Additional packages | See [Additional packages](#additional-packages) |
| Sources | Penumbra, Pawth, Catnip, Mrrp, Mlem | The default (a pinned release), a branch or tag listed from GitHub, or one you type (see [Choose the revisions](#choose-the-revisions)) |

Choosing **no sudo** never grants that user temporary sudo privileges; the root
password administers the system instead.

## Disk layout

| Partition | Size | Format | Mount |
|---|---|---|---|
| EFI System | 1 GiB | FAT32 | `/boot` |
| Swap (only with "Swap partition") | Chosen; default 8 GiB | Linux swap | swap |
| Root | Remaining space; at least 32 GiB | ext4 or Btrfs | `/` |

Kernels and initramfs images live on the FAT32 `/boot`, so no boot loader needs a
filesystem driver for the root partition.

It installs the chosen kernel, firmware, CPU microcode, NetworkManager, detected
GPU drivers, multilib, the boot loader, the boot splash, the file manager and Penumbra.
The login screen and the network/audio services are enabled for the next boot.
Programs built from source (Pawth, Catnip, Mrrp, Mlem) build as the new user; root installs their
dependencies and the resulting packages.

Encryption, dual boot, BIOS boot, legacy proprietary NVIDIA drivers and
hibernation are outside this installer's scope. Swap is enabled, but no
`resume=` is configured. Allow time and disk space for the Rust builds. The
ISO's Wi-Fi credentials are not copied: reconnect in the installed desktop.

## Login screen

**SDDM** comes from the Arch repositories. **Mrrp** is built on the new system,
as the new user, from the commit fetched before erasure. It needs `rustup`, which
downloads Mrrp's pinned Rust toolchain, so allow extra time and about 2.5 GiB while it
builds. Only the display manager is packaged (`mrrp-git`), not its theme preview,
and Mrrp's own test suite is not run.

Two things to know before choosing Mrrp:

- It is young, and mostly tried in virtual machines. If the login screen doesn't
  come up, press Ctrl+Alt+F3, sign in there, and run
  `sudo pacman -S sddm`, `sudo systemctl disable mrrp` and
  `sudo systemctl enable sddm`, then `./install.sh --system-only` in `~/Penumbra`.
- The Penumbra revision must contain the Mrrp theme
  (`system/etc/mrrp/themes/penumbra`), which came with `v1.1.0`. The interface
  checks this before the review, and the installer again before erasing the disk.
- The theme fades in from Mlem's last frame, which needs Mrrp `v1.1.0` or newer;
  the interface refuses an older Mrrp release.

## Btrfs and snapshots

With Btrfs, the root partition holds five subvolumes in a flat layout, mounted
with `noatime,compress=zstd:1`:

| Subvolume | Mount | Why separate |
|---|---|---|
| `@` | `/` | The system, which snapshots capture |
| `@home` | `/home` | Rolling back the system keeps your files |
| `@log` | `/var/log` | Logs survive a rollback, to see what went wrong |
| `@pkg` | `/var/cache/pacman/pkg` | The package cache is not copied into every snapshot |
| `@snapshots` | `/.snapshots` | Snapper's snapshots, outside `@` so `@` can be replaced |

`/etc/fstab` mounts them by `subvol=` only, never `subvolid=`, so a rollback that
replaces `@` takes effect. Every boot entry passes `rootflags=subvol=@`
(GRUB's `grub-mkconfig` adds it itself).

With snapshots on, the installer writes `/etc/snapper/configs/root` from
snapper's template (keeping 5 hourly, 7 daily and 2 weekly snapshots, and at most
20 numbered ones), enables `snapper-timeline.timer` and `snapper-cleanup.timer`,
installs `snap-pac` for a pair of snapshots around each pacman transaction, and
takes a first snapshot named "Penumbra installation". List them with
`sudo snapper list`.

Only **Catnip** boots snapshots from its menu: the installer adds its
`sd-catnip-overlay` hook to the initramfs, so a read-only snapshot boots with a
temporary writable layer, and writes `/etc/catnip/catnipctl.toml` so
`catnipctl snapshots sync` lists them. See Catnip's `docs/snapshots.md`. With the
other boot loaders, restore files from `/.snapshots` or roll back from the ISO.

## Graphics drivers

Before disk erasure, the installer lists PCI display controllers and detects
Intel, AMD and NVIDIA GPUs, including hybrid laptops. Intel/AMD get Mesa and
their Vulkan drivers, including the 32-bit libraries for Steam/Wine. Other
devices, such as virtual GPUs, get Mesa and the kernel's built-in drivers.
Only hardware visible to the ISO is detected: a VM needs GPU passthrough to
detect a physical NVIDIA card.

If NVIDIA is present, you must choose a driver; there is no automatic default:

- **NVIDIA open kernel modules:** for **Turing and newer** (GTX 16, RTX 20/30/40/50
  and supported newer/workstation models). You confirm that **all** NVIDIA cards
  in the machine support this driver. The installer detects vendors, not GPU
  generations. It installs `nvidia-open-dkms`, the headers of the chosen kernel
  (`linux-headers`, `linux-lts-headers` or `linux-zen-headers`), `nvidia-utils`,
  `lib32-nvidia-utils`, `nvidia-settings`, `egl-wayland` and `nvidia-prime`.
- **Nouveau:** the open-source kernel/Mesa driver, including NVK Vulkan packages.
  This also covers older NVIDIA hardware, although acceleration, Vulkan and
  Wayland compatibility depend on the card. It does not promise that old
  hardware can run the desktop. Legacy proprietary branches such as
  `nvidia-580xx-dkms` require separate AUR setup and are not installed here.

For the NVIDIA option, the installer enables DRM modesetting/framebuffer support,
builds DKMS modules against the **installed** kernel (not the ISO kernel), and
adds NVIDIA modules to the initramfs. Detected Intel/AMD modules load first on
hybrid systems. The `mkinitcpio` configuration lives in
`/etc/mkinitcpio.conf.d/20-penumbra-graphics.conf`, so the subsequent Plymouth
setup does not erase it. The final boot image is checked for `nvidia_drm`.
DKMS handles driver rebuilding on later kernel upgrades while headers remain
installed. NVIDIA's package supplies the Nouveau/Nova blacklist.

**Video decoding** adds `libva-utils` (`vainfo`), plus `intel-media-driver` for
Intel GPUs and `libva-nvidia-driver` with the NVIDIA open driver. Mesa already
decodes video on AMD and Nouveau.

Both GPUs stay available on hybrid systems; no global setting forces every
application to use NVIDIA. After reboot, launch an application on NVIDIA with
`prime-run APPLICATION`. Check the installed driver with `nvidia-smi` and
`cat /sys/module/nvidia_drm/parameters/modeset` (expected `Y`). The selected
packages are recorded in `/root/penumbra-install/graphics.txt`.

References: [NVIDIA's supported GPUs](https://github.com/NVIDIA/open-gpu-kernel-modules#compatible-gpus),
[Arch NVIDIA driver selection](https://wiki.archlinux.org/title/NVIDIA),
[hardware video acceleration](https://wiki.archlinux.org/title/Hardware_video_acceleration) and
[mkinitcpio configuration](https://man.archlinux.org/man/mkinitcpio.conf.5.en).

## Additional packages

The **Additional packages** screen offers a checklist of common applications
from the Arch repositories, grouped by use, and an **Other packages** field for
any other names from `core`, `extra` or `multilib` (AUR packages are not
supported). The group **Themed by Penumbra** holds apps that Penumbra has
colours for in `apps/`: `bat`, `git-delta`, `lazygit`, `yazi`, `mpv`, `zathura`
and `code` (Code - OSS). They are installed before Penumbra sets up the desktop
user, so they are themed on the first login. btop, cava, Firefox and Kitty are
always installed and themed.

Names are looked up when you leave the screen, and again by `penumbra-install`
before erasure, in fresh copies of the repository databases kept in
`/tmp/penumbra-arch-pacman` (the ISO's own database is not touched). A missing
name stops before any disk is erased.

A package can still conflict with something the installation chose. The
additional packages are installed together, then one by one if that fails; the
names that could not be installed are written to
`/root/penumbra-install/extra-packages-failed.txt` and the installation goes on.

## Choose the revisions

By default the installer uses Penumbra `v1.1.1`, Pawth `v1.0.0`, Catnip `v1.1.1`,
Mrrp `v1.1.0` and Mlem `v1.0.1`: the tags `RELEASE_TAG` (matching `VERSION`),
`PAWTH_RELEASE_TAG`, `CATNIP_RELEASE_TAG`, `MRRP_RELEASE_TAG` and
`MLEM_RELEASE_TAG` in `tools/penumbra-install.sh`. Catnip and Mrrp `v1.1.0` are
the first to hand the screen over from and to Mlem. The
**Sources** section of the interface can select, for each project, the default, a
branch or tag listed from GitHub with `git ls-remote`, or one you type. Pawth also accepts a
full commit hash. Revisions are checked like Git ref names before anything is
fetched. The options below preselect a revision in the interface:

```bash
penumbra-install --penumbra-ref YOUR_BRANCH_OR_TAG --pawth-ref REF --catnip-ref REF --mrrp-ref REF --mlem-ref REF
```

The default tags must be published before using a standalone ISO; to test a
packaging branch before tagging, select it as above. The installer fetches every
source and checks the Penumbra packaging recipe and the chosen boot loader's
theme before partitioning. The target builds the same four Arch packages as an
existing desktop install, installs them together with pacman, then applies the
packaged system, user and boot files.

Pawth (when chosen) is fetched from **<https://github.com/TLia1/Pawth>**,
including `build-aux/PKGBUILD`. The recipe itself always downloads its release's
archive, without a checksum, so the installer uses it with a local `git archive`
of the **same commit** it fetched, replacing only `source`, `sha256sums` and
`_srcdir` in its build copy. The original recipe is preserved as
`PKGBUILD.upstream`. With another revision than the release, the package still
carries the recipe's version. The checksum checks archive integrity; it is not
an independent authenticity signature. GitHub is the source of trust for every
project. You can review the recipes and installer before confirming disk erasure.

Catnip (when chosen) is cloned from **<https://github.com/TLia1/Catnip>** before
erasure, and the target builds its `packaging/aur/catnip-boot-git` recipe
(`catnip-git` before Catnip 1.1.1) from that **same commit**: the build copy's
`source` points at the fetched clone. The recipe is offered for review with the
others.

Mrrp (when chosen) is cloned from **<https://github.com/TLia1/mrrp>** in the same
way, and the target builds its `packaging/PKGBUILD` from that **same commit**. Two
lines added at the end of the build copy limit it to `mrrp-git` and point `source`
at the fetched clone. Mlem (when chosen) is cloned from
**<https://github.com/TLia1/mlem>** and built the same way, limited to `mlem-git`
(not `mlem-preview-git`).

Source commits are recorded in `/root/penumbra-install/sources.txt` on the target.
The Penumbra checkout remains at `~/Penumbra` for source upgrades. The initial
Arch packages are in `~/.cache/penumbra-packages`, Pawth's build files in
`~/.cache/pawth-build`, Catnip's in `~/.cache/catnip-build`, Mrrp's in
`~/.cache/mrrp-build` and Mlem's in `~/.cache/mlem-build`. See the
[release guide](releases.md) for later upgrades and rollback.

## Put the installer in your Arch ISO

Run these commands from your Penumbra checkout on your Arch build machine, where
`archiso` is already installed. Use a **new profile/work directory** for this
build. Building the ISO does not run the installer or partition anything.

```bash
mkdir -p ~/penumbra-iso
cp -a /usr/share/archiso/configs/releng ~/penumbra-iso/profile

install -Dm755 tools/penumbra-install.sh \
  ~/penumbra-iso/profile/airootfs/usr/local/bin/penumbra-install
install -Dm644 tools/penumbra-install-tui.py \
  ~/penumbra-iso/profile/airootfs/usr/local/lib/penumbra/penumbra-install-tui.py

# ArchISO resets file modes: declare them in the profile.
cat >> ~/penumbra-iso/profile/profiledef.sh <<'EOF'

file_permissions["/usr/local/bin/penumbra-install"]="0:0:755"
file_permissions["/usr/local/lib/penumbra/penumbra-install-tui.py"]="0:0:644"
EOF

# releng already provides most of these; ensure every installer tool is included.
for pkg in arch-install-scripts curl git less iwd parted gptfdisk dosfstools \
           e2fsprogs btrfs-progs util-linux kbd efibootmgr python pciutils; do
  grep -qxF "$pkg" ~/penumbra-iso/profile/packages.x86_64 || \
    printf '%s\n' "$pkg" >> ~/penumbra-iso/profile/packages.x86_64
done

sudo mkarchiso -v \
  -w ~/penumbra-iso/work \
  -o ~/penumbra-iso/out \
  ~/penumbra-iso/profile
```

The resulting `.iso` is in `~/penumbra-iso/out/`. When rebuilding, use a fresh
work directory (for example `-w ~/penumbra-iso/work-2`). If a build was interrupted,
check `findmnt` for remaining mounts before removing any old work directory.

Boot the ISO in **UEFI mode**, then at its root prompt run:

```bash
penumbra-install
```

The installer does not auto-start or reboot. After the interface, it prints the
selected disk and settings and requires typing `ERASE /dev/your-disk` exactly.
Mounted disks, active mapped devices, and disks backing swap or loop devices are
rejected. Test your ISO in a UEFI VM with a disposable virtual disk before using
it on a physical machine.

The profile uses ArchISO's documented `airootfs` overlay and `file_permissions`
mechanism: [official profile documentation](https://github.com/archlinux/archiso/blob/master/docs/README.profile.rst).
See also [mkarchiso](https://man.archlinux.org/man/mkarchiso.1).

## Boot setup

| Choice | What it installs |
|---|---|
| **rEFInd** (default) | The `refind` package, with explicit entries. |
| **GRUB** | The `grub` package; `grub-mkconfig` writes the menu. |
| **Limine** | The `limine` package, with a pacman hook that keeps its EFI files current. |
| **Catnip** | [Catnip](https://github.com/TLia1/Catnip), built from source as the new user. It needs `rustup`, which downloads Catnip's pinned Rust toolchain and its UEFI target (allow extra time and about 1.5 GiB); Pawth then builds with rustup's stable toolchain instead of Arch's `rust` package, which conflicts with `rustup`. |

Every loader gets the Penumbra theme, a graphical entry (`quiet`, plus `splash`
for Plymouth) and a console recovery entry (`systemd.unit=multi-user.target`) for the chosen kernel,
using the **installed root's UUID**. Each is also copied to the fallback path
`/boot/EFI/BOOT/BOOTX64.EFI`. The installer attempts an NVRAM entry named
"Penumbra (loader)"; if firmware rejects it, choose the disk's fallback boot
option or the EFI file in firmware.

### rEFInd

The main binary is `/boot/EFI/refind/refind_x64.efi`, with its own
`refind.conf` and the theme in `themes/penumbra/`; the fallback copy has its own
configuration. Future rEFInd binary upgrades require refreshing both installed
EFI copies from `/usr/share/refind/refind_x64.efi`.

Manual-entry icons use paths from the EFI partition root, with separate paths
for the main and fallback copies. Menu labels use ASCII for rEFInd's built-in
font. The relative paths inside the shared theme remain relative to rEFInd's
directory. See [rEFInd's manual stanza documentation](https://www.rodsbooks.com/refind/configfile.html#stanzas).

### GRUB

`grub-install` runs twice, without touching NVRAM: once to
`/boot/EFI/grub/grubx64.efi` and once with `--removable` for the fallback path.
The theme goes to `/boot/grub/themes/penumbra/`. The installer appends its
settings to `/etc/default/grub`: a 5-second timeout, `quiet` (and `splash` for Plymouth), the theme
in the same `BEGIN/END PENUMBRA GRUB` block that `tools/install-boot.py` manages,
and no separate microcode image (it is in the initramfs). The console recovery
entry is `/etc/grub.d/41_penumbra_console`. Run `grub-mkconfig -o
/boot/grub/grub.cfg` after changing either. After a `grub` package upgrade, run
both `grub-install` commands again, as the Arch wiki recommends.

### Limine

Limine 12 reads `/boot/limine/limine.conf` (`/limine/limine.conf` on the EFI
partition) from both its main copy, `/boot/EFI/limine/BOOTX64.EFI`, and the
fallback copy. The file starts with the `BEGIN/END PENUMBRA LIMINE` appearance
block that `tools/install-boot.py` manages (wallpaper in
`/boot/limine/penumbra/`, colours), followed by the two entries. The pacman hook
`/etc/pacman.d/hooks/95-penumbra-limine.hook` copies the new binary to both
places when `limine` is upgraded.

### Catnip

`catnipctl install --no-nvram --removable` copies Catnip to
`/boot/EFI/catnip/catnipx64.efi` and to the fallback path, along with Catnip's
bundled themes. Penumbra's theme goes to `/boot/EFI/catnip/themes/penumbra/`,
and the installer writes `/boot/EFI/catnip/catnip.toml`, which selects it with
`display.theme = "penumbra"`, sets the two entries (the console one is a
sub-entry of the main one), and hides the fallback copy from the menu.
`catnipctl check` then reports any problem. The package's pacman hook keeps the
ESP copy up to date when you rebuild Catnip; see Catnip's `docs/installing.md`.
With snapshots on, Catnip also lists them (see
[Btrfs and snapshots](#btrfs-and-snapshots)). With Mlem, `catnip.toml` also sets
`display.handoff = "image"`: Catnip leaves the theme's planet on the screen, and
Mlem goes on from it.

### Boot splash

The initramfs uses a `systemd` mkinitcpio configuration with `microcode` and
`kms` hooks (and `sd-catnip-overlay` for Catnip snapshots), and the splash's hook
right after `systemd`. `mkinitcpio -P` regenerates it, after Catnip is set up,
and the installer checks what went in. CPU microcode is included in the
initramfs, so the boot entries do not need a separate microcode image.

| Choice | What it installs |
|---|---|
| **Plymouth** (default) | The `plymouth` package and hook, with Penumbra's theme, checked in the initramfs. |
| **Mlem** | [Mlem](https://github.com/TLia1/mlem), built from source as the new user, like Mrrp (allow extra time and disk space). Its package takes Plymouth's place, which is then not installed. Penumbra's theme goes to `/etc/mlem/themes/penumbra/` and `mlem theme apply penumbra` names it in `/etc/mlem/mlem.toml`, after checking that it compiles. The `mlem` hook follows `systemd`; the installer checks that Mlem and its bundle are in the initramfs. |
| **None** | No splash hook; `quiet` still hides the kernel's messages. |

Mlem's Penumbra theme is made to follow Catnip's and to lead into Mrrp's: after
Catnip it starts from the boot menu's last picture, pixel for pixel, and Mrrp
fades in from its last frame. It works after any boot loader, though. If the
splash ever keeps the system from booting, add `mlem.enable=0` to the kernel
command line from the boot menu's editor, or boot the console recovery entry.
See [Plymouth](https://wiki.archlinux.org/title/Plymouth),
[Boot themes](boot-themes.md#mlem) and
[microcode](https://wiki.archlinux.org/title/Microcode).

## If installation stops

Leaving the interface (**Q**, or Ctrl-C) changes nothing, and nothing is written
to a disk before you type the erase confirmation.

After partitioning, the script stops on command failure and never reboots
automatically. It leaves the target mounted at `/mnt/penumbra` so you can inspect
it. It disables only the swap partition it activated. The base package manager
log is `/mnt/penumbra/var/log/pacman.log`.

**Do not rerun `penumbra-install` as a resume command:** it starts again with disk
partitioning. From the same live session you can enter the partial installation:

```bash
arch-chroot /mnt/penumbra
```

Inspect the failed step and repair it manually. The copied installer and settings
are under `/root/penumbra-install`; `--inside-chroot` is an internal first-install
stage, not a resumable repair command. If you want a clean restart, exit the
chroot, unmount `/mnt/penumbra` with `umount -R /mnt/penumbra`, then run the
installer and confirm erasure again.
