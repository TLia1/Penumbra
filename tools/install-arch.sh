#!/usr/bin/env bash
# Run from a UEFI-booted Arch ISO. This script ERASES ONE WHOLE DISK after confirmation.
set -Eeuo pipefail

PENUMBRA_URL=https://github.com/TLia1/Panumbra.git
PAWTH_URL=https://github.com/TLia1/Pawth.git
CATNIP_URL=https://github.com/TLia1/Catnip.git
CATNIP_DEFAULT_REF=main
# Standalone ArchISO copies carry the release pins with them.
RELEASE_TAG=v0.2.0
PAWTH_RELEASE_COMMIT=03f9dce408753fecc090833ec573255a5093a225
TARGET=/mnt/penumbra
WORK=''
MOUNTED=0
SWAP_ACTIVE=0
PHASE=preflight
BOOTLOADER=refind
CATNIP_COMMIT=''

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
ask() {
    local reply
    read -r -p "$1 [y/N] " reply || return 1
    [[ ${reply,,} == y || ${reply,,} == yes ]]
}
prompt() {
    local reply
    read -r -p "$2 [$3]: " reply || die 'Input closed.'
    printf -v "$1" '%s' "${reply:-$3}"
}
usage() {
    cat <<'EOF'
Usage: install-arch [--penumbra-ref BRANCH_OR_TAG] [--pawth-ref BRANCH_OR_TAG]
                    [--catnip-ref BRANCH_OR_TAG]

Interactive x86_64 UEFI installation from ArchISO. Erases a whole disk and creates:
  1 GiB FAT32 EFI /boot, configurable swap, remaining space ext4 /.
Installs Arch, a boot loader (rEFInd, or Catnip built from source), Plymouth,
Pawth and Penumbra. Prompts for networking, the boot loader, disk, locale,
timezone, keyboard, hostname, user, passwords and sudo membership.
Detects Intel/AMD/NVIDIA graphics; asks which NVIDIA driver to use before erasure.
Uses the pinned Penumbra release and Pawth commit by default. Sources are
downloaded and checked before disk erasure. No unattended or erase-confirmation bypass.
See docs/archiso.md for ISO building, limitations and recovery instructions.
EOF
}

cleanup() {
    local status=$?
    trap - EXIT
    if (( SWAP_ACTIVE )); then swapoff "$SWAP_PART" || true; fi
    if (( status != 0 )); then
        printf '\nStopped during %s. No reboot will occur.\n' "$PHASE" >&2
        if (( MOUNTED )); then
            printf 'The partial installation remains mounted at %s for inspection.\nDo not rerun this installer to resume: it repartitions the disk. See docs/archiso.md.\n' "$TARGET" >&2
        fi
    fi
    [[ -z $WORK ]] || rm -rf -- "$WORK"
    exit "$status"
}

online() { curl -fsSL --connect-timeout 8 --max-time 20 https://archlinux.org/ -o /dev/null; }
connect_network() {
    local choice
    until online; do
        cat <<'EOF'
No working HTTPS connection to archlinux.org (DNS, clock or network may be wrong).
Plug in Ethernet, or choose:
  1) Open iwctl for Wi-Fi
  2) Open a shell for network/clock repair (exit to retry)
  3) Retry
  q) Quit
In iwctl: device list; station wlan0 scan; station wlan0 get-networks;
          station wlan0 connect YOUR_SSID; exit
Replace wlan0 with your device. iwctl asks for the Wi-Fi password itself.
EOF
        read -r -p '> ' choice || die 'Input closed.'
        case $choice in
            1) systemctl start iwd; iwctl || true ;;
            2) bash --noprofile --norc || true ;;
            3) ;;
            q|Q) exit 0 ;;
        esac
    done
    say 'Internet connection verified'
    timedatectl set-ntp true
    # Pacman signatures and HTTPS need a sensible clock before source/package downloads.
    until [[ $(timedatectl show -p NTPSynchronized --value) == yes ]]; do
        say 'Waiting for time synchronization'
        sleep 2
        if [[ $(timedatectl show -p NTPSynchronized --value) != yes ]]; then
            date -u
            ask 'Is this UTC time correct? Continue without waiting for NTP?' && break
        fi
    done
}

partition_path() {
    if [[ $1 =~ [0-9]$ ]]; then printf '%sp%s\n' "$1" "$2"; else printf '%s%s\n' "$1" "$2"; fi
}

validate_disk() {
    [[ -b $DISK && $(lsblk -dnro TYPE "$DISK") == disk ]] || die 'Select a whole disk, not a partition or mapped device.'
    [[ $(lsblk -dnro RO "$DISK") == 0 ]] || die 'This disk is read-only.'
    check_disk_usage
}

check_disk_usage() {
    local node kind swap backing source mounts nodes swaps loops holders
    # Includes the ISO USB, root/home mounts, mounted children and active swap partitions.
    mounts=$(lsblk -nrpo MOUNTPOINTS "$DISK") || die 'Could not inspect disk mounts.'
    [[ -z $(tr -d '[:space:]' <<< "$mounts") ]] || die 'Disk or one of its children is mounted/in use (possibly the installer USB).'
    nodes=$(lsblk -nrpo NAME,TYPE "$DISK") || die 'Could not inspect disk children.'
    [[ -n $nodes ]] || die 'Disk disappeared during inspection.'
    swaps=$(swapon --noheadings --raw --show=NAME) || die 'Could not inspect active swap.'
    loops=$(losetup --list --noheadings --output BACK-FILE) || die 'Could not inspect loop devices.'
    while read -r node kind; do
        [[ $kind == disk || $kind == part ]] || die "Active mapped device on disk: $node ($kind)."
        holders=$(find "/sys/class/block/${node##*/}/holders" -mindepth 1 -maxdepth 1 -print -quit) \
            || die "Could not inspect holders of $node."
        [[ -z $holders ]] || die "Device has active holders: $node."
        while read -r swap; do
            [[ -n $swap ]] || continue
            source=$(findmnt -nro SOURCE -T "$swap" 2>/dev/null || true)
            [[ $swap != "$node" && $source != "$node" ]] || die 'Disk contains active swap.'
        done <<< "$swaps"
        # A live ISO can also be backed by a file on this disk.
        while IFS= read -r backing; do
            [[ -n $backing ]] || continue
            source=$(findmnt -nro SOURCE -T "$backing" 2>/dev/null || true)
            [[ $source != "$node" ]] || die 'Disk backs an active loop device.'
        done <<< "$loops"
    done <<< "$nodes"
}

collect_settings() {
    say 'Installation disk (all existing partitions will be erased)'
    lsblk -dpo NAME,SIZE,MODEL,TRAN,RM,RO
    read -r -p 'Whole disk path (for example /dev/nvme0n1): ' DISK
    DISK=$(readlink -f -- "$DISK")
    validate_disk
    local bytes
    bytes=$(blockdev --getsize64 "$DISK")
    while true; do
        prompt SWAP_GIB 'Swap size in whole GiB' 8
        [[ $SWAP_GIB =~ ^[1-9][0-9]{0,3}$ ]] || { echo 'Use a positive integer (1–9999).'; continue; }
        (( bytes > (SWAP_GIB + 33) * 1024 * 1024 * 1024 )) && break
        echo 'Leave at least 32 GiB for root, plus the 1 GiB EFI partition.'
    done
    while true; do
        prompt HOSTNAME 'Hostname' penumbra
        [[ $HOSTNAME =~ ^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$ ]] && break
        echo 'Use 1–63 letters/digits/hyphens; no leading or trailing hyphen.'
    done
    while true; do
        prompt TIMEZONE 'Timezone (for example Europe/Paris)' UTC
        [[ $TIMEZONE != /* && $TIMEZONE != *..* && -f /usr/share/zoneinfo/$TIMEZONE ]] && break
        echo 'Use a name from /usr/share/zoneinfo.'
    done
    while true; do
        prompt LOCALE 'UTF-8 locale (for example fr_FR.UTF-8)' en_US.UTF-8
        [[ $LOCALE =~ ^[a-z]{2,3}_[A-Z]{2}\.UTF-8$ ]] \
            && grep -Eq "^#?${LOCALE//./\\.}[[:space:]]+UTF-8" /etc/locale.gen && break
        echo 'Choose a UTF-8 locale listed in /etc/locale.gen.'
    done
    while true; do
        prompt KEYMAP 'Console keymap (for example fr)' us
        [[ $KEYMAP =~ ^[a-zA-Z0-9_-]+$ ]] && loadkeys "$KEYMAP" && break
    done
    while true; do
        prompt LAYOUT 'Desktop XKB layout (for example fr or us,fr)' us
        [[ $LAYOUT =~ ^[a-z0-9_]+(,[a-z0-9_]+)*$ ]] && break
    done
    while true; do
        prompt DESKTOP_USER 'Create desktop user' lia
        [[ $DESKTOP_USER =~ ^[a-z_][a-z0-9_-]{0,30}$ && $DESKTOP_USER != root ]] && break
        echo 'Use a lowercase username, other than root, up to 31 characters.'
    done
    SUDO_USER_ENABLED=no
    if ask "Allow $DESKTOP_USER to use sudo (password required)?"; then SUDO_USER_ENABLED=yes; fi
}

detect_graphics() {
    local devices=${1:-/sys/bus/pci/devices} device class vendor driver
    GPU_INTEL=0 GPU_AMD=0 GPU_NVIDIA=0 GPU_NVIDIA_DRIVER=none
    GPU_EARLY_MODULES=''
    for device in "$devices"/*; do
        [[ -r $device/class && -r $device/vendor ]] || continue
        class=$(<"$device/class")
        [[ $class == 0x03* ]] || continue # VGA, 3D and other display controllers only.
        vendor=$(<"$device/vendor")
        case $vendor in
            0x8086) GPU_INTEL=1 ;;
            0x1002) GPU_AMD=1 ;;
            0x10de) GPU_NVIDIA=1 ;;
        esac
        # Preserve the iGPU driver actually selected by the live kernel (including Intel xe).
        driver=$(readlink "$device/driver" 2>/dev/null || true)
        driver=${driver##*/}
        case $driver in
            i915|xe|amdgpu|radeon)
                [[ " $GPU_EARLY_MODULES " == *" $driver "* ]] || GPU_EARLY_MODULES+=" $driver" ;;
        esac
    done
}

select_bootloader() {
    say 'Boot loader'
    cat <<'EOF'
  1) rEFInd - the packaged Arch boot manager.
  2) Catnip - a boot manager built from source on the new system, themed by
     text files, with snapshot boot and a command-line editor. Building it
     downloads a pinned Rust toolchain, which adds time and about 1.5 GiB.
Both get the Penumbra theme, a console recovery entry and the Plymouth splash.
EOF
    local answer
    while true; do
        read -r -p 'Boot loader [1/2, default 1]: ' answer || die 'Input closed.'
        case ${answer:-1} in
            1) BOOTLOADER=refind; break ;;
            2) BOOTLOADER=catnip; break ;;
        esac
    done
    printf 'Boot loader: %s\n' "$(bootloader_label)"
}

bootloader_label() {
    case $BOOTLOADER in
        refind) printf 'rEFInd' ;;
        catnip) printf 'Catnip' ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
}

bootloader_path() {
    case $BOOTLOADER in
        refind) printf '\\EFI\\refind\\refind_x64.efi' ;;
        catnip) printf '\\EFI\\catnip\\catnipx64.efi' ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
}

select_graphics() {
    say 'Graphics hardware'
    detect_graphics
    lspci -nn -d ::03xx
    if (( GPU_NVIDIA )); then
        cat <<'EOF'
NVIDIA driver choice (applies to ALL detected NVIDIA GPUs):
  1) NVIDIA open kernel driver — Turing or newer ONLY
     GTX 16 / RTX 20, 30, 40, 50 series and supported newer/workstation models.
     Installs nvidia-open-dkms, Linux headers, NVIDIA utilities and PRIME support.
  2) Nouveau — open-source kernel/Mesa driver, also for older NVIDIA cards.
     Older cards can have limited performance or Wayland support.
  q) Stop to check your GPU model/driver requirements.
Maxwell/Pascal (such as GTX 900/1000) cannot use nvidia-open. Their proprietary
legacy drivers need a separate AUR setup; this installer does not build those.
EOF
        local answer
        while true; do
            read -r -p 'NVIDIA driver [1/2/q, no default]: ' answer || die 'Input closed.'
            case $answer in
                1)
                    if ask 'Are ALL your NVIDIA cards Turing or newer, supported by nvidia-open?'; then
                        GPU_NVIDIA_DRIVER=open
                        break
                    fi ;;
                2) GPU_NVIDIA_DRIVER=nouveau; break ;;
                q|Q) die 'Stopped before partitioning. Check the NVIDIA GPU model before installing.' ;;
            esac
        done
    fi
    graphics_packages
    printf 'Graphics packages: %s\n' "${GPU_PACKAGES[*]}"
}

graphics_packages() {
    GPU_PACKAGES=(mesa lib32-mesa vulkan-icd-loader lib32-vulkan-icd-loader mesa-utils vulkan-tools)
    if (( GPU_INTEL )); then GPU_PACKAGES+=(vulkan-intel lib32-vulkan-intel); fi
    if (( GPU_AMD )); then GPU_PACKAGES+=(vulkan-radeon lib32-vulkan-radeon); fi
    case $GPU_NVIDIA_DRIVER in
        open)
            (( GPU_NVIDIA )) || die 'NVIDIA driver selected without a detected NVIDIA GPU.'
            GPU_PACKAGES+=(linux-headers nvidia-open-dkms nvidia-utils lib32-nvidia-utils
                           nvidia-settings egl-wayland nvidia-prime) ;;
        nouveau) GPU_PACKAGES+=(vulkan-nouveau lib32-vulkan-nouveau) ;;
        none) (( ! GPU_NVIDIA )) || die 'No driver selected for the detected NVIDIA GPU.' ;;
        *) die 'Invalid NVIDIA driver selection.' ;;
    esac
}

graphics_initramfs_config() {
    # Append to MODULES after the main config, so configure_boot's MODULES=() cannot erase it.
    printf '# Written by the Penumbra Arch installer.\nMODULES+=('
    local module
    for module in $GPU_EARLY_MODULES; do
        case $module in
            i915|xe|amdgpu|radeon) printf '%s ' "$module" ;;
            *) die "Unexpected graphics kernel module: $module" ;;
        esac
    done
    if [[ $GPU_NVIDIA_DRIVER == open ]]; then printf 'nvidia nvidia_modeset nvidia_uvm nvidia_drm'; fi
    printf ')\n'
}

install_graphics() {
    PHASE='installing graphics drivers'
    graphics_packages
    pacman -S --needed --noconfirm -- "${GPU_PACKAGES[@]}"
    install -d /etc/mkinitcpio.conf.d /etc/modprobe.d
    graphics_initramfs_config > /etc/mkinitcpio.conf.d/20-penumbra-graphics.conf
    if [[ $GPU_NVIDIA_DRIVER == open ]]; then
        printf 'options nvidia_drm modeset=1 fbdev=1\n' > /etc/modprobe.d/penumbra-nvidia.conf
        # The ISO's uname -r can differ from the installed kernel. Check the target kernel.
        local base kernel found=0
        for base in /usr/lib/modules/*/pkgbase; do
            [[ -f $base && $(<"$base") == linux ]] || continue
            kernel=${base%/pkgbase}; kernel=${kernel##*/}
            dkms autoinstall -k "$kernel"
            modinfo -k "$kernel" nvidia_drm >/dev/null
            found=1
        done
        (( found )) || die 'Cannot find the installed Linux kernel for NVIDIA DKMS.'
    fi
    printf 'Intel=%s\nAMD=%s\nNVIDIA=%s\nNVIDIA_DRIVER=%s\nPackages=%s\n' \
        "$GPU_INTEL" "$GPU_AMD" "$GPU_NVIDIA" "$GPU_NVIDIA_DRIVER" "${GPU_PACKAGES[*]}" \
        > /root/penumbra-install/graphics.txt
}

fetch_sources() {
    PHASE='GitHub source preflight'
    WORK=$(mktemp -d /tmp/penumbra-arch.XXXXXXXX)
    chmod 755 "$WORK"
    git clone --depth 1 --branch "$PENUMBRA_REF" -- "$PENUMBRA_URL" "$WORK/Penumbra"
    git init -q "$WORK/Pawth"
    git -C "$WORK/Pawth" fetch --depth 1 -- "$PAWTH_URL" "$PAWTH_REF"
    git -C "$WORK/Pawth" checkout --detach FETCH_HEAD
    [[ -x $WORK/Penumbra/tools/build-arch-packages.sh && -f $WORK/Penumbra/packaging/arch/PKGBUILD.in ]] \
        || die 'The selected Penumbra revision lacks Arch release packaging.'
    if [[ $PENUMBRA_REF == "$RELEASE_TAG" ]]; then
        local tag_commit
        tag_commit=$(git -C "$WORK/Penumbra" rev-parse --verify "refs/tags/$RELEASE_TAG^{commit}") || die 'The release tag is missing.'
        [[ $tag_commit == "$(git -C "$WORK/Penumbra" rev-parse HEAD)" && v$(cat "$WORK/Penumbra/VERSION") == "$RELEASE_TAG" ]] \
            || die 'Release tag, checkout and VERSION disagree.'
    fi
    [[ -f $WORK/Penumbra/install.sh && -f $WORK/Pawth/build-aux/PKGBUILD ]] || die 'GitHub checkout is missing an installer or PKGBUILD.'
    grep -q -- '--offline)' "$WORK/Penumbra/install.sh" \
        || die 'Publish the Penumbra install.sh --offline change to GitHub first, or use --penumbra-ref with a branch containing it. No disk has been erased.'
    [[ -f $WORK/Penumbra/config/mango/config.conf && -f $WORK/Penumbra/config/systemd/user/penumbra-idle.service ]] \
        || die 'Select a published MangoWM-only desktop revision with --penumbra-ref. No disk has been erased.'
    PENUMBRA_COMMIT=$(git -C "$WORK/Penumbra" rev-parse HEAD)
    PAWTH_COMMIT=$(git -C "$WORK/Pawth" rev-parse HEAD)
    if [[ $BOOTLOADER == catnip ]]; then fetch_catnip; fi
    mkdir "$WORK/pawth-build"
    cp "$WORK/Pawth/build-aux/PKGBUILD" "$WORK/pawth-build/PKGBUILD.upstream"
    cp "$WORK/pawth-build/PKGBUILD.upstream" "$WORK/pawth-build/PKGBUILD"
    # The published recipe currently references a nonexistent v1.0.0 tag. Build its matching
    # fetched source instead, without executing a GitHub PKGBUILD as root or trusting SKIP.
    git -C "$WORK/Pawth" archive --format=tar.gz --prefix="Pawth-$PAWTH_COMMIT/" \
        -o "$WORK/pawth-build/pawth-$PAWTH_COMMIT.tar.gz" HEAD
    local checksum
    checksum=$(sha256sum "$WORK/pawth-build/pawth-$PAWTH_COMMIT.tar.gz")
    cat >> "$WORK/pawth-build/PKGBUILD" <<EOF

# install-arch: use a verified local snapshot of the same GitHub commit as this recipe.
source=('pawth-$PAWTH_COMMIT.tar.gz')
sha256sums=('${checksum%% *}')
_srcdir='Pawth-$PAWTH_COMMIT'
EOF
    say "Penumbra commit: $PENUMBRA_COMMIT"
    say "Pawth commit: $PAWTH_COMMIT"
    if [[ $BOOTLOADER == catnip ]]; then say "Catnip commit: $CATNIP_COMMIT"; fi
    echo 'The GitHub installer and PKGBUILD execute code during installation.'
    if ask 'Review the build recipes and Penumbra installer?'; then
        local review=("$WORK/pawth-build/PKGBUILD" "$WORK/Penumbra/install.sh")
        if [[ $BOOTLOADER == catnip ]]; then review+=("$WORK/catnip-build/PKGBUILD"); fi
        less "${review[@]}"
    fi
}

fetch_catnip() {
    [[ -f $WORK/Penumbra/boot/catnip/theme.toml ]] \
        || die 'The selected Penumbra revision has no Catnip theme: choose rEFInd, or a newer revision with --penumbra-ref. No disk has been erased.'
    # A full clone: makepkg mirrors it, and its pkgver counts the commits.
    git clone --branch "$CATNIP_REF" -- "$CATNIP_URL" "$WORK/catnip-build/Catnip.git"
    CATNIP_COMMIT=$(git -C "$WORK/catnip-build/Catnip.git" rev-parse HEAD)
    [[ -f $WORK/catnip-build/Catnip.git/packaging/aur/catnip-git/PKGBUILD && -f $WORK/catnip-build/Catnip.git/rust-toolchain.toml ]] \
        || die 'The selected Catnip revision lacks its Arch package recipe. No disk has been erased.'
    cp "$WORK/catnip-build/Catnip.git/packaging/aur/catnip-git/"* "$WORK/catnip-build/"
}

partition_disk() {
    PHASE=partitioning
    validate_disk
    [[ ! -L $TARGET ]] || die 'Target mount path is a symlink.'
    [[ -z $(findmnt -rn -o TARGET | awk -v p="$TARGET" '$0 == p || index($0, p "/") == 1') ]] \
        || die "$TARGET or a child is already mounted."
    if [[ -d $TARGET ]]; then
        [[ -z $(find "$TARGET" -mindepth 1 -maxdepth 1 -print -quit) ]] || die "$TARGET is not empty."
    fi
    say 'Final disk-erasure confirmation'
    lsblk -po NAME,SIZE,MODEL,FSTYPE,MOUNTPOINTS "$DISK"
    printf 'ERASE %s → GPT: 1 GiB EFI /boot + %s GiB swap + ext4 root\n' "$DISK" "$SWAP_GIB"
    printf 'Host: %s | User: %s | Sudo: %s | Locale: %s | Zone: %s | Boot: %s\n' \
        "$HOSTNAME" "$DESKTOP_USER" "$SUDO_USER_ENABLED" "$LOCALE" "$TIMEZONE" "$(bootloader_label)"
    local confirmation
    read -r -p "Type ERASE $DISK exactly to continue: " confirmation
    [[ $confirmation == "ERASE $DISK" ]] || die 'Erasure cancelled.'
    validate_disk
    wipefs --all "$DISK"
    sfdisk --wipe always "$DISK" <<EOF
label: gpt
size=1GiB, type=U, name="EFI System"
size=${SWAP_GIB}GiB, type=S, name="Linux swap"
type=L, name="Arch Linux"
EOF
    partprobe "$DISK"
    udevadm settle
    BOOT_PART=$(partition_path "$DISK" 1)
    SWAP_PART=$(partition_path "$DISK" 2)
    ROOT_PART=$(partition_path "$DISK" 3)
    [[ -b $BOOT_PART && -b $SWAP_PART && -b $ROOT_PART ]] || die 'New partition devices did not appear.'
    mkfs.fat -F 32 -n PENUMBRAEFI "$BOOT_PART"
    mkswap -L penumbra-swap "$SWAP_PART"
    mkfs.ext4 -F -L penumbra-root "$ROOT_PART"
    mkdir -p "$TARGET"
    mount "$ROOT_PART" "$TARGET"
    MOUNTED=1
    mkdir -p "$TARGET/boot"
    mount -o umask=0077 "$BOOT_PART" "$TARGET/boot"
    swapon "$SWAP_PART"
    SWAP_ACTIVE=1
}

install_base() {
    PHASE='base installation'
    # Catnip is built from source in the chroot; rEFInd comes from the repositories.
    local loader_packages=()
    if [[ $BOOTLOADER == refind ]]; then loader_packages=(refind); fi
    pacstrap -K "$TARGET" base base-devel linux linux-firmware mkinitcpio intel-ucode amd-ucode \
        networkmanager sudo git curl nano man-db man-pages efibootmgr plymouth \
        dosfstools e2fsprogs python dbus pciutils "${loader_packages[@]}"
    # Generate only our mounts and our swap, never unrelated live-environment swap entries.
    genfstab -U "$TARGET" | awk '$3 != "swap"' > "$TARGET/etc/fstab"
    printf 'UUID=%s none swap defaults 0 0\n' "$(blkid -s UUID -o value "$SWAP_PART")" >> "$TARGET/etc/fstab"
    install -d -m 700 "$TARGET/root/penumbra-install"
    cp -a "$WORK/pawth-build" "$TARGET/root/penumbra-install/"
    cp -a "$WORK/Penumbra" "$TARGET/root/penumbra-install/"
    if [[ $BOOTLOADER == catnip ]]; then cp -a "$WORK/catnip-build" "$TARGET/root/penumbra-install/"; fi
    # Configuration contains no passwords, and is shell-escaped before being sourced in chroot.
    local key
    for key in TIMEZONE LOCALE KEYMAP LAYOUT HOSTNAME DESKTOP_USER SUDO_USER_ENABLED PENUMBRA_COMMIT PAWTH_COMMIT \
        BOOTLOADER CATNIP_COMMIT GPU_INTEL GPU_AMD GPU_NVIDIA GPU_NVIDIA_DRIVER GPU_EARLY_MODULES; do
        printf '%s=%q\n' "$key" "${!key}"
    done > "$TARGET/root/penumbra-install/settings"
    install -m 700 "${BASH_SOURCE[0]}" "$TARGET/root/penumbra-install/install-arch.sh"
    PHASE='system configuration and desktop installation'
    arch-chroot "$TARGET" /bin/bash /root/penumbra-install/install-arch.sh --inside-chroot
}

refind_config() {
    local root_uuid=$1 efi_dir=${2:-/EFI/refind}
    # Manual-entry icons are relative to the ESP root, unlike theme.conf assets.
    # Keep labels ASCII: rEFInd's default font/parser cannot display a UTF-8 em dash.
    cat <<EOF
timeout 5
scanfor manual
include themes/penumbra/theme.conf
menuentry "Arch Linux - Penumbra" {
    icon $efi_dir/themes/penumbra/icons/os_arch.png
    loader /vmlinuz-linux
    initrd /initramfs-linux.img
EOF
    printf '    options "root=UUID=%s rw quiet splash"\n}\n' "$root_uuid"
    cat <<EOF
menuentry "Arch Linux - console recovery" {
    icon $efi_dir/themes/penumbra/icons/os_arch.png
    loader /vmlinuz-linux
    initrd /initramfs-linux.img
EOF
    printf '    options "root=UUID=%s rw systemd.unit=multi-user.target"\n}\n' "$root_uuid"
}

catnip_config() {
    local root_uuid=$1
    # Kernels live on the FAT32 ESP, which Catnip reads directly; microcode is in the initramfs.
    cat <<'EOF'
# Written by the Penumbra Arch installer.
# Reference: /usr/share/doc/catnip/docs/configuration.md
version = 1

[boot]
timeout = 5
default = "arch"

[display]
theme = "penumbra"

[discovery]
# Catnip's own fallback copy, EFI/BOOT/BOOTX64.EFI.
hide = ["auto-efi-boot-bootx64"]

[[entry]]
id = "arch"
title = "Arch Linux - Penumbra"
icon = "arch"
kernel = "/vmlinuz-linux"
initrd = ["/initramfs-linux.img"]
EOF
    printf 'options = "root=UUID=%s rw quiet splash"\n' "$root_uuid"
    cat <<'EOF'

[[entry]]
id = "arch-console"
parent = "arch"
title = "Arch Linux - console recovery"
EOF
    printf 'options = "root=UUID=%s rw systemd.unit=multi-user.target"\n' "$root_uuid"
}

copy_boot_tree() {
    # The ESP is FAT32: it cannot preserve Unix ownership/modes. Copy contents into an
    # explicit destination so retrying a partial copy cannot nest another theme folder.
    mkdir -p -- "$2"
    cp -r --no-preserve=ownership,mode -- "$1/." "$2/"
}

load_target_settings() {
    [[ $EUID == 0 && -f /root/penumbra-install/settings ]] || die 'Internal chroot stage only.'
    systemd-detect-virt --chroot --quiet || die 'Refusing to run the target stage outside a chroot.'
    # shellcheck disable=SC1091
    source /root/penumbra-install/settings
}

configure_target() {
    load_target_settings
    PHASE='target configuration'
    ln -sf "/usr/share/zoneinfo/$TIMEZONE" /etc/localtime
    hwclock --systohc || echo 'No writable hardware clock; NTP will set time at boot.'
    printf '%s UTF-8\nen_US.UTF-8 UTF-8\n' "$LOCALE" | sort -u > /etc/locale.gen
    locale-gen
    printf 'LANG=%s\n' "$LOCALE" > /etc/locale.conf
    printf 'KEYMAP=%s\n' "$KEYMAP" > /etc/vconsole.conf
    printf '%s\n' "$HOSTNAME" > /etc/hostname
    printf '127.0.0.1 localhost\n::1 localhost\n127.0.1.1 %s.localdomain %s\n' "$HOSTNAME" "$HOSTNAME" > /etc/hosts
    if ! grep -q '^\[multilib\]' /etc/pacman.conf; then
        printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> /etc/pacman.conf
    fi
    pacman -Syu --noconfirm
    install_graphics
    useradd -m -U -s /bin/bash "$DESKTOP_USER"
    if [[ $SUDO_USER_ENABLED == yes ]]; then
        usermod -aG wheel "$DESKTOP_USER"
        printf '%%wheel ALL=(ALL:ALL) ALL\n' > /etc/sudoers.d/10-wheel
        chmod 440 /etc/sudoers.d/10-wheel
        visudo -cf /etc/sudoers
    fi
    say 'Set the root password (also provides administration when sudo is disabled)'
    until passwd root; do echo 'Please retry.'; done
    say "Set the password for $DESKTOP_USER"
    until passwd "$DESKTOP_USER"; do echo 'Please retry.'; done
    systemctl enable NetworkManager systemd-timesyncd

    local home=/home/$DESKTOP_USER build repo
    build=$home/.cache/pawth-build
    repo=$home/Penumbra
    install -d -o "$DESKTOP_USER" -g "$DESKTOP_USER" "$home/.cache"
    mv /root/penumbra-install/pawth-build "$build"
    mv /root/penumbra-install/Penumbra "$repo"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build" "$repo"
    # A PKGBUILD is shell code: only makepkg as the unprivileged user evaluates it.
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && makepkg --printsrcinfo' _ "$build" > /root/penumbra-install/pawth.SRCINFO
    local deps=() packages=()
    mapfile -t deps < <(awk '$1 ~ /^(depends|makedepends|checkdepends)(_x86_64)?$/ && $2 == "=" {print $3}' \
        /root/penumbra-install/pawth.SRCINFO | sort -u)
    (( ${#deps[@]} )) || die 'No Pawth dependencies found in the fetched recipe.'
    if [[ $BOOTLOADER == catnip ]]; then prepare_rustup; fi
    # Skip what is already provided, such as cargo by rustup.
    mapfile -t deps < <(pacman -T -- "${deps[@]}" || true)
    pacman -S --needed --noconfirm -- "${deps[@]}" gvfs gvfs-mtp gvfs-smb udisks2
    PHASE='building Pawth's
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && makepkg --cleanbuild --noconfirm' _ "$build"
    mapfile -t packages < <(find "$build" -maxdepth 1 -type f -name '*.pkg.tar.*' ! -name '*.sig')
    (( ${#packages[@]} )) || die 'Pawth build produced no package.'
    pacman -U --noconfirm -- "${packages[@]}"
    command -v pawth >/dev/null || die 'The built package did not install pawth.'
    if [[ $BOOTLOADER == catnip ]]; then build_catnip "$home"; fi

    PHASE='installing Penumbra'
    local artifacts=$home/.cache/penumbra-packages
    runuser -u "$DESKTOP_USER" -- "$repo/tools/build-arch-packages.sh" "$artifacts"
    pacman -U --noconfirm -- "$artifacts"/*.pkg.tar.zst
    repo=/usr/share/penumbra-desktop
    bash "$repo/install.sh" --system-only --offline --user "$DESKTOP_USER" --distro arch \
        --layout "$LAYOUT" --shell fish --remove-legacy no --yes < /dev/null
    configure_desktop_user "$repo" "$home"
    configure_boot "$repo"
}

prepare_rustup() {
    PHASE='installing rustup'
    # Catnip pins its compiler and UEFI targets with rustup, which conflicts with Arch's rust
    # package; Pawth's cargo then comes from rustup's stable toolchain.
    pacman -S --needed --noconfirm rustup
    runuser -u "$DESKTOP_USER" -- rustup default stable
}

build_catnip() {
    local home=$1 build=$1/.cache/catnip-build
    PHASE='building Catnip'
    mv /root/penumbra-install/catnip-build "$build"
    # Build the commit fetched and shown before erasure, not whatever GitHub has now.
    printf '\n# install-arch: build the commit fetched before disk erasure.\nsource=("Catnip::git+file://%s/Catnip.git#commit=%s")\n' \
        "$build" "$CATNIP_COMMIT" >> "$build/PKGBUILD"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build"
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && makepkg --printsrcinfo' _ "$build" > /root/penumbra-install/catnip.SRCINFO
    local deps=() packages=()
    mapfile -t deps < <(awk '$1 ~ /^(depends|makedepends|checkdepends)(_x86_64)?$/ && $2 == "=" {print $3}' \
        /root/penumbra-install/catnip.SRCINFO | sort -u)
    (( ${#deps[@]} )) || die 'No Catnip dependencies found in the fetched recipe.'
    mapfile -t deps < <(pacman -T -- "${deps[@]}" || true)
    if (( ${#deps[@]} )); then pacman -S --needed --noconfirm -- "${deps[@]}"; fi
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && makepkg --cleanbuild --noconfirm' _ "$build"
    mapfile -t packages < <(find "$build" -maxdepth 1 -type f -name '*.pkg.tar.*' ! -name '*.sig')
    (( ${#packages[@]} )) || die 'Catnip build produced no package.'
    pacman -U --noconfirm -- "${packages[@]}"
    command -v catnipctl >/dev/null || die 'The built package did not install catnipctl.'
}

configure_desktop_user() {
    local repo=$1 home=$2
    # A private D-Bus session lets gsettings/dconf save settings without a desktop login.
    runuser -u "$DESKTOP_USER" -- env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME \
        -u XDG_CACHE_HOME -u XDG_RUNTIME_DIR -u MANGO_INSTANCE_SIGNATURE \
        HOME="$home" USER="$DESKTOP_USER" LOGNAME="$DESKTOP_USER" \
        dbus-run-session -- bash "$repo/install.sh" --user-only --offline --distro arch \
        --layout "$LAYOUT" --shell fish --file-manager io.github.TLia1.Pawth --yes < /dev/null
}

configure_boot() {
    local repo=$1
    PHASE="configuring $(bootloader_label) and Plymouth"
    [[ $(findmnt -nro FSTYPE -M /boot) == vfat ]] || die 'Mount the installation EFI partition at /boot first.'
    [[ -d $repo/boot/$BOOTLOADER && -d $repo/boot/plymouth && -s /boot/vmlinuz-linux ]] \
        || die 'The desktop checkout or installed kernel is missing; boot repair cannot continue.'
    # Write a fresh known configuration: do not inherit the ISO's root= or archisodevice=.
    local root_uuid
    root_uuid=$(findmnt -nro UUID /)
    [[ -n $root_uuid ]] || die 'Cannot determine installed root UUID.'
    cat > /etc/mkinitcpio.conf <<'EOF'
MODULES=()
BINARIES=()
FILES=()
HOOKS=(base systemd plymouth autodetect microcode modconf kms keyboard sd-vconsole block filesystems fsck)
EOF
    copy_boot_tree "$repo/boot/plymouth" /usr/share/plymouth/themes/penumbra
    if [[ -f /usr/share/plymouth/themes/spinner/keymap-render.png ]]; then
        cp /usr/share/plymouth/themes/spinner/keymap-render.png /usr/share/plymouth/themes/penumbra/
    fi
    plymouth-set-default-theme penumbra
    mkinitcpio -P
    # All kernels/initramfs live on FAT32 /boot; no EFI filesystem driver is needed.
    case $BOOTLOADER in
        refind) install_refind "$repo" "$root_uuid" ;;
        catnip) install_catnip "$repo" "$root_uuid" ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
    [[ -s /boot/vmlinuz-linux && -s /boot/initramfs-linux.img ]] || die 'Kernel or initramfs missing.'
    lsinitcpio /boot/initramfs-linux.img > /root/penumbra-install/initramfs-contents.txt
    grep -q 'penumbra.plymouth' /root/penumbra-install/initramfs-contents.txt || die 'Plymouth theme missing from initramfs.'
    if [[ ${GPU_NVIDIA_DRIVER:-none} == open ]]; then
        grep -Eq '/nvidia[-_]drm\.ko(\.|$)' /root/penumbra-install/initramfs-contents.txt \
            || die 'NVIDIA DRM module missing from initramfs.'
    fi
    printf 'Penumbra %s\nPawth %s\n' "$PENUMBRA_COMMIT" "$PAWTH_COMMIT" > /root/penumbra-install/sources.txt
    if [[ $BOOTLOADER == catnip ]]; then printf 'Catnip %s\n' "$CATNIP_COMMIT" >> /root/penumbra-install/sources.txt; fi
}

install_refind() {
    local repo=$1 root_uuid=$2
    install -Dm644 /usr/share/refind/refind_x64.efi /boot/EFI/refind/refind_x64.efi
    copy_boot_tree "$repo/boot/refind" /boot/EFI/refind/themes/penumbra
    refind_config "$root_uuid" > /boot/EFI/refind/refind.conf
    printf '"Boot with splash" "root=UUID=%s rw quiet splash initrd=\\initramfs-linux.img"\n' \
        "$root_uuid" > /boot/refind_linux.conf
    # The fallback path works even when firmware rejects/forgets an NVRAM boot entry.
    mkdir -p /boot/EFI/BOOT
    cp /boot/EFI/refind/refind_x64.efi /boot/EFI/BOOT/BOOTX64.EFI
    refind_config "$root_uuid" /EFI/BOOT > /boot/EFI/BOOT/refind.conf
    copy_boot_tree /boot/EFI/refind/themes /boot/EFI/BOOT/themes
}

install_catnip() {
    local repo=$1 root_uuid=$2
    # The firmware entry is made outside the chroot, as for rEFInd; --removable also installs
    # the fallback path, which works when firmware rejects/forgets an NVRAM boot entry.
    catnipctl install --esp /boot --no-nvram --removable
    copy_boot_tree "$repo/boot/catnip" /boot/EFI/catnip/themes/penumbra
    catnip_config "$root_uuid" > /boot/EFI/catnip/catnip.toml
    # Catnip still boots with a broken configuration (built-in defaults), so report and go on.
    catnipctl check --esp /boot || echo 'Warning: catnipctl check reported problems; Catnip will list them behind P.'
}

main() {
    PENUMBRA_REF=$RELEASE_TAG PAWTH_REF=$PAWTH_RELEASE_COMMIT CATNIP_REF=$CATNIP_DEFAULT_REF
    while (( $# )); do
        case $1 in
            -h|--help) usage; return ;;
            --penumbra-ref) PENUMBRA_REF=${2:?Missing branch/tag}; shift ;;
            --pawth-ref) PAWTH_REF=${2:?Missing branch/tag}; shift ;;
            --catnip-ref) CATNIP_REF=${2:?Missing branch/tag}; shift ;;
            --inside-chroot) configure_target; return ;;
            *) die "Unknown option: $1" ;;
        esac
        shift
    done
    [[ $EUID == 0 ]] || die 'Run as root from the Arch ISO.'
    [[ -t 0 && -t 1 ]] || die 'An interactive terminal is required.'
    [[ $(uname -m) == x86_64 && -d /run/archiso ]] || die 'Boot the x86_64 Arch ISO first.'
    [[ -d /sys/firmware/efi && $(cat /sys/firmware/efi/fw_platform_size) == 64 ]] \
        || die 'Boot the ISO in 64-bit UEFI mode; rEFInd and Catnip require UEFI.'
    local command secureboot
    for command in curl git less iwctl timedatectl pacstrap arch-chroot genfstab sfdisk wipefs \
        partprobe udevadm mkfs.fat mkfs.ext4 mkswap swapon swapoff lsblk findmnt blockdev \
        losetup loadkeys efibootmgr python3 lspci; do
        command -v "$command" >/dev/null || die "Missing ISO tool: $command (see docs/archiso.md)."
    done
    for secureboot in /sys/firmware/efi/efivars/SecureBoot-*; do
        [[ -f $secureboot ]] || continue
        [[ $(od -An -j4 -N1 -tu1 "$secureboot" | tr -d ' ') == 0 ]] \
            || die 'Disable Secure Boot in firmware first; this installer does not sign boot binaries.'
    done
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    connect_network
    collect_settings
    select_bootloader
    select_graphics
    fetch_sources
    partition_disk
    install_base
    PHASE='registering firmware boot entry'
    if ! efibootmgr --create --disk "$DISK" --part 1 --label "Penumbra ($(bootloader_label))" \
        --loader "$(bootloader_path)"; then
        echo 'NVRAM entry could not be created. Use the firmware disk/fallback boot option.'
    fi
    sync
    swapoff "$SWAP_PART"
    SWAP_ACTIVE=0
    umount -R "$TARGET"
    MOUNTED=0
    say 'Installation complete. Remove the ISO/USB and reboot when ready.'
    echo 'Log in to Penumbra with your new account. Reconnect Wi-Fi in the desktop if needed.'
    echo 'The installer does not copy live-ISO Wi-Fi credentials. Source checkout: ~/Penumbra.'
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
