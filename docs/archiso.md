# Install Arch Linux with Penumbra

`tools/install-arch.sh` is an interactive installer for a **64-bit x86 UEFI machine
booted from ArchISO**, with Secure Boot disabled. It **erases one whole disk**.
It does not preserve Windows, other installations or existing partitions.

The installer checks HTTPS connectivity and offers `iwctl` or a repair shell if
offline. It asks for the disk, swap size, hostname, timezone, locale, console and
desktop keyboard layouts, a desktop username, and whether that user should have
password-protected sudo. Root and user passwords are entered directly into
`passwd`, never stored in script arguments or a settings file.

The resulting GPT layout is:

| Partition | Size | Format | Mount |
|---|---|---|---|
| EFI System | 1 GiB | FAT32 | `/boot` |
| Swap | Prompted; default 8 GiB | Linux swap | swap |
| Root | Remaining space; at least 32 GiB | ext4 | `/` |

It installs the standard `linux` kernel, firmware, CPU microcode, NetworkManager,
detected GPU drivers, multilib, a boot loader (rEFInd or Catnip, asked before
erasure), Plymouth, Pawth and Penumbra. SDDM and the network/audio services are enabled for the next boot.
Pawth builds as the new user; root installs its dependencies and resulting
package. Choosing **no sudo** never grants that user temporary sudo privileges.

Encryption, dual boot, BIOS boot, legacy proprietary NVIDIA drivers and hibernation
configuration are outside this installer's scope. Swap is enabled, but it does
not add a `resume=` configuration. Allow time and disk space for the Rust build.
The ISO's Wi-Fi credentials are not copied: reconnect in the installed desktop.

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
  generations. It installs `nvidia-open-dkms`, `linux-headers`, `nvidia-utils`,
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

Both GPUs stay available on hybrid systems; no global setting forces every
application to use NVIDIA. After reboot, launch an application on NVIDIA with
`prime-run APPLICATION`. Check the installed driver with `nvidia-smi` and
`cat /sys/module/nvidia_drm/parameters/modeset` (expected `Y`). The selected
packages are recorded in `/root/penumbra-install/graphics.txt`.

References: [NVIDIA's supported GPUs](https://github.com/NVIDIA/open-gpu-kernel-modules#compatible-gpus),
[Arch NVIDIA driver selection](https://wiki.archlinux.org/title/NVIDIA), and
[mkinitcpio configuration](https://man.archlinux.org/man/mkinitcpio.conf.5.en).

## Choose the desktop revision

The standalone installer pins Penumbra to `v0.1.0` and Pawth to a specific
commit. It fetches both sources and checks the Penumbra packaging recipe before
partitioning. The target builds the same four Arch packages as an existing
desktop install, installs them together with pacman, then applies the packaged
system, user and boot files. The default tag must be published before using
a standalone ISO. To test a packaging branch before tagging, select it explicitly:

```bash
install-arch --penumbra-ref YOUR_BRANCH_OR_TAG
```

Pawth is fetched from **<https://github.com/TLia1/Pawth>**, including
`build-aux/PKGBUILD`. At implementation time its recipe referenced an unpublished
`v1.0.0` tag. The installer uses the fetched recipe with a local `git archive` of
that **same commit**, replacing only `source`, `sha256sums` and `_srcdir` in its
build copy. The original recipe is preserved as `PKGBUILD.upstream`. This is a
snapshot build with the recipe's package version, not a claimed release build.
The checksum checks archive integrity; it is not an independent authenticity
signature. GitHub is the source of trust for both projects. You can review the
recipe and installer before confirming disk erasure.

Use `--pawth-ref REF` to select another published Pawth branch, tag or commit.
If you choose Catnip, it is cloned from **<https://github.com/TLia1/Catnip>**
(branch `main`, or `--catnip-ref REF`) before erasure, and the target builds its
`packaging/aur/catnip-git` recipe from that **same commit**: the build copy's
`source` points at the fetched clone. The recipe is offered for review with the
others.
Source commits are recorded in `/root/penumbra-install/sources.txt` on the target.
The Penumbra checkout remains at `~/Penumbra` for source upgrades. The initial
Arch packages are in `~/.cache/penumbra-packages` and Pawth's build files are in
`~/.cache/pawth-build` (Catnip's, when chosen, in `~/.cache/catnip-build`). See the [release guide](releases.md) for later upgrades and rollback.

## Put the script in your Arch ISO

Run these commands on your Arch build machine, where `archiso` is already
installed. Use a **new profile/work directory** for this build. Building the ISO
does not run the installer or partition anything.

```bash
mkdir -p ~/penumbra-iso
cp -a /usr/share/archiso/configs/releng ~/penumbra-iso/profile

install -Dm755 \
  /home/lia/Documents/Codes-project/Penumbra/tools/install-arch.sh \
  ~/penumbra-iso/profile/airootfs/usr/local/bin/install-arch

# ArchISO resets file modes: declare the executable permission in the profile.
cat >> ~/penumbra-iso/profile/profiledef.sh <<'EOF'

file_permissions["/usr/local/bin/install-arch"]="0:0:755"
EOF

# releng already provides most of these; ensure every installer tool is included.
for pkg in arch-install-scripts curl git less iwd parted gptfdisk dosfstools \
           e2fsprogs util-linux kbd efibootmgr python pciutils; do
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
install-arch
```

The installer does not auto-start or reboot. It displays the selected disk and
requires typing `ERASE /dev/your-disk` exactly. Mounted disks, active mapped
devices, and disks backing swap or loop devices are rejected. Test your ISO in
a UEFI VM with a disposable virtual disk before using it on a physical machine.

The profile uses ArchISO's documented `airootfs` overlay and `file_permissions`
mechanism: [official profile documentation](https://github.com/archlinux/archiso/blob/master/docs/README.profile.rst).
See also [mkarchiso](https://man.archlinux.org/man/mkarchiso.1).

## Boot setup

Before erasure, the installer asks which boot loader to install:

| Choice | What it installs |
|---|---|
| **1) rEFInd** (default) | The `refind` package, as described below. |
| **2) Catnip** | [Catnip](https://github.com/TLia1/Catnip), built from source as the new user. It needs `rustup`, which downloads Catnip's pinned Rust toolchain and its UEFI target (allow extra time and about 1.5 GiB); Pawth then builds with rustup's stable toolchain instead of Arch's `rust` package, which conflicts with `rustup`. |

The EFI partition holds `vmlinuz-linux` and `initramfs-linux.img` either way, and
both loaders get the Penumbra theme, a graphical entry with `splash` and a console
recovery entry using the **installed root's UUID**.

### rEFInd

rEFInd has
explicit graphical and console-recovery entries using the **installed root's
UUID**, plus the Penumbra theme. Its main binary is
`/boot/EFI/refind/refind_x64.efi`; a separate fallback copy lives at
`/boot/EFI/BOOT/BOOTX64.EFI`. The installer attempts an NVRAM entry; if firmware
rejects it, choose the disk's fallback boot option or the EFI file in firmware.
Future rEFInd binary upgrades require refreshing both installed EFI copies from
`/usr/share/refind/refind_x64.efi`.

Manual-entry icons use paths from the EFI partition root, with separate paths
for the main and fallback copies. Menu labels use ASCII for rEFInd's built-in
font. The relative paths inside the shared theme remain relative to rEFInd's
directory. See [rEFInd's manual stanza documentation](https://www.rodsbooks.com/refind/configfile.html#stanzas).

### Catnip

`catnipctl install --no-nvram --removable` copies Catnip to
`/boot/EFI/catnip/catnipx64.efi` and to the fallback path
`/boot/EFI/BOOT/BOOTX64.EFI`, along with Catnip's bundled themes. Penumbra's theme
goes to `/boot/EFI/catnip/themes/penumbra/`, and the installer writes
`/boot/EFI/catnip/catnip.toml`, which selects it with `display.theme = "penumbra"`, sets the
two entries (the console one is a sub-entry of the main one), and hides the
fallback copy from the menu. `catnipctl check` then reports any problem.
The NVRAM entry is "Penumbra (Catnip)". The package's pacman hook keeps the ESP
copy up to date when you rebuild Catnip; see Catnip's `docs/installing.md`.

### Plymouth

Plymouth uses Penumbra's theme and a `systemd` mkinitcpio configuration with
`plymouth`, `microcode` and `kms` hooks. `mkinitcpio -P` regenerates the initramfs;
the installer checks that it contains the theme. CPU microcode is included in
the initramfs, so the boot entries do not need a separate microcode image.
See [Plymouth](https://wiki.archlinux.org/title/Plymouth) and
[microcode](https://wiki.archlinux.org/title/Microcode).

## If installation stops

The script stops on command failure and never reboots automatically. After
partitioning, it leaves the target mounted at `/mnt/penumbra` so you can inspect
it. It disables only the swap partition it activated. The base package manager
log is `/mnt/penumbra/var/log/pacman.log`.

**Do not rerun `install-arch` as a resume command:** it starts again with disk
partitioning. From the same live session you can enter the partial installation:

```bash
arch-chroot /mnt/penumbra
```

Inspect the failed step and repair it manually. The copied installer and settings
are under `/root/penumbra-install`; `--inside-chroot` is an internal first-install
stage, not a resumable repair command. If you want a clean restart, exit the
chroot, unmount `/mnt/penumbra` with `umount -R /mnt/penumbra`, then run the
installer and confirm erasure again.
