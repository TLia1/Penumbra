#!/usr/bin/env bash
# Run from a UEFI-booted Arch ISO. This script ERASES ONE WHOLE DISK after confirmation.
# Its settings come from penumbra-install-tui.py, a full-screen interface installed beside it;
# this script checks every value again before using it.
set -Eeuo pipefail

PENUMBRA_URL=https://github.com/TLia1/Panumbra.git
PAWTH_URL=https://github.com/TLia1/Pawth.git
CATNIP_URL=https://github.com/TLia1/Catnip.git
MRRP_URL=https://github.com/TLia1/mrrp.git
MLEM_URL=https://github.com/TLia1/mlem.git
# The releases installed by default. Standalone ArchISO copies carry these pins with them.
RELEASE_TAG=v1.1.1
PAWTH_RELEASE_TAG=v1.0.0
# Catnip and Mrrp hand the screen over from and to Mlem since 1.1.0.
CATNIP_RELEASE_TAG=v1.1.1
MRRP_RELEASE_TAG=v1.1.0
MLEM_RELEASE_TAG=v1.0.1
# Penumbra's themes for Mrrp and Mlem, which older revisions lack.
MRRP_THEME=system/etc/mrrp/themes/penumbra/theme.slint
MLEM_THEME=boot/mlem/theme.toml
TARGET=/mnt/penumbra
TUI_NAME=penumbra-install-tui.py
# Where an ArchISO profile installs the interface, when it is not beside this script.
TUI_DIRS=(/usr/local/lib/penumbra)
# Package names are checked against a private copy of the repository databases (with multilib).
PACKAGE_CHECK_DIR=/tmp/penumbra-arch-pacman
MIN_ROOT_GIB=32
BTRFS_OPTIONS=noatime,compress=zstd:1
# Subvolume:mount point, mounted in this order. @snapshots is snapper's /.snapshots.
BTRFS_SUBVOLUMES=(@:/ @home:/home @log:/var/log @pkg:/var/cache/pacman/pkg @snapshots:/.snapshots)
WORK=''
MOUNTED=0
SWAP_ACTIVE=0
SWAP_PART=''
PHASE=preflight
CATNIP_COMMIT=''
PAWTH_COMMIT=''
MRRP_COMMIT=''
MLEM_COMMIT=''
# Set by detect_graphics.
GPU_INTEL=0 GPU_AMD=0 GPU_NVIDIA=0 GPU_EARLY_MODULES=''

# The settings penumbra-install-tui.py writes, one KEY=VALUE per line. The interface starts from
# these defaults; validate_settings checks every value it returns. The source refs default in main.
USER_SETTINGS=(DISK ROOT_FS SNAPSHOTS SWAP_MODE SWAP_GIB KERNEL BOOTLOADER SPLASH GPU_NVIDIA_DRIVER
    GPU_VIDEO_ACCEL SOF_FIRMWARE PRINTING TIMEZONE LOCALE KEYMAP LAYOUT HOSTNAME DESKTOP_USER
    SUDO_USER_ENABLED LOGIN_SHELL GREETER FILE_MANAGER EDITOR_CONFIG EXTRA_PACKAGES
    PENUMBRA_REF PAWTH_REF CATNIP_REF MRRP_REF MLEM_REF)
DISK=''
ROOT_FS=ext4
SNAPSHOTS=no
SWAP_MODE=partition
SWAP_GIB=8
KERNEL=linux
BOOTLOADER=refind
# The boot splash: plymouth, mlem (built from source) or none.
SPLASH=plymouth
GPU_NVIDIA_DRIVER=none
GPU_VIDEO_ACCEL=yes
SOF_FIRMWARE=yes
PRINTING=no
TIMEZONE=UTC
LOCALE=en_US.UTF-8
KEYMAP=us
LAYOUT=us
HOSTNAME=penumbra
DESKTOP_USER=''
SUDO_USER_ENABLED=no
LOGIN_SHELL=fish
GREETER=sddm
FILE_MANAGER=pawth
EDITOR_CONFIG=yes
EXTRA_PACKAGES=''
# What the chroot stage reads. No passwords: passwd asks for them there.
TARGET_SETTINGS=(TIMEZONE LOCALE KEYMAP LAYOUT HOSTNAME DESKTOP_USER SUDO_USER_ENABLED LOGIN_SHELL
    GREETER FILE_MANAGER EDITOR_CONFIG EXTRA_PACKAGES ROOT_FS SNAPSHOTS SWAP_MODE KERNEL BOOTLOADER SPLASH
    PENUMBRA_REF PENUMBRA_COMMIT PAWTH_COMMIT CATNIP_COMMIT MRRP_COMMIT MLEM_COMMIT GPU_INTEL GPU_AMD GPU_NVIDIA
    GPU_NVIDIA_DRIVER GPU_EARLY_MODULES GPU_VIDEO_ACCEL SOF_FIRMWARE PRINTING)

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
ask() {
    local reply
    read -r -p "$1 [y/N] " reply || return 1
    [[ ${reply,,} == y || ${reply,,} == yes ]]
}
usage() {
    cat <<EOF
Usage: penumbra-install [--penumbra-ref BRANCH_OR_TAG] [--pawth-ref BRANCH_TAG_OR_COMMIT]
                        [--catnip-ref BRANCH_OR_TAG] [--mrrp-ref BRANCH_OR_TAG]
                        [--mlem-ref BRANCH_OR_TAG]

Interactive x86_64 UEFI installation from ArchISO. Erases a whole disk and creates:
  1 GiB FAT32 EFI /boot, an optional swap partition, remaining space ext4 or btrfs /.
A full-screen interface (penumbra-install-tui.py, beside this script or in
/usr/local/lib/penumbra) asks for the network, disk, filesystem, snapshots, swap,
kernel, boot loader (rEFInd, GRUB, Limine, or Catnip built from source), boot
splash (Plymouth, Mlem built from source, or none), graphics drivers, hardware
support, locale, keyboard, hostname, user, login screen (SDDM, or Mrrp built from
source), file manager (Pawth or Dolphin), additional packages and the Penumbra,
Pawth, Catnip, Mrrp and Mlem revisions: by default Penumbra $RELEASE_TAG, Pawth
$PAWTH_RELEASE_TAG, Catnip $CATNIP_RELEASE_TAG, Mrrp $MRRP_RELEASE_TAG and Mlem $MLEM_RELEASE_TAG.
The --*-ref options preselect another revision there.

Sources are downloaded and checked, and every package name is looked up in the
Arch repositories, before you type the erase confirmation. Passwords are asked
by passwd on the new system. No unattended or erase-confirmation bypass.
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

# The EFI partition, the swap partition if any and 32 GiB of root must fit.
check_disk_size() {
    local bytes need
    bytes=$(blockdev --getsize64 "$DISK") || die 'Could not read the disk size.'
    need=$(( (SWAP_GIB + MIN_ROOT_GIB + 1) * 1024 * 1024 * 1024 ))
    (( bytes > need )) || die "The disk is too small for this layout: it needs more than $(( need / 1024 / 1024 / 1024 )) GiB."
}

# ─── Settings from the interface ─────────────────────────────────────────────

find_tui() {
    local dir
    for dir in "$(dirname -- "$SELF")" "${TUI_DIRS[@]}"; do
        if [[ -f $dir/$TUI_NAME ]]; then printf '%s\n' "$dir/$TUI_NAME"; return 0; fi
    done
    return 1
}

run_tui() {
    local tui status=0
    PHASE=settings
    tui=$(find_tui) || die "$TUI_NAME is missing: install it beside penumbra-install or in ${TUI_DIRS[0]} (see docs/archiso.md)."
    python3 -c 'import curses' 2>/dev/null || die 'Python curses is missing from this ISO.'
    python3 "$tui" --installer "$SELF" --output "$WORK/settings" \
        --release-tag "$RELEASE_TAG" --pawth-tag "$PAWTH_RELEASE_TAG" --catnip-tag "$CATNIP_RELEASE_TAG" \
        --mrrp-tag "$MRRP_RELEASE_TAG" --mlem-tag "$MLEM_RELEASE_TAG" \
        --penumbra-url "$PENUMBRA_URL" --pawth-url "$PAWTH_URL" --catnip-url "$CATNIP_URL" --mrrp-url "$MRRP_URL" \
        --mlem-url "$MLEM_URL" \
        --penumbra-ref "$PENUMBRA_REF" --pawth-ref "$PAWTH_REF" --catnip-ref "$CATNIP_REF" --mrrp-ref "$MRRP_REF" \
        --mlem-ref "$MLEM_REF" \
        --gpu "intel=$GPU_INTEL,amd=$GPU_AMD,nvidia=$GPU_NVIDIA" || status=$?
    case $status in
        0) ;;
        3) say 'Quit before changing anything.'; exit 0 ;;
        *) die "The installer interface stopped (status $status). No disk has been erased." ;;
    esac
}

# Read KEY=VALUE lines without evaluating them. Every key must appear exactly once.
load_settings() {
    local line key value seen=' '
    while IFS= read -r line || [[ -n $line ]]; do
        [[ -n $line && $line != '#'* ]] || continue
        [[ $line == *=* ]] || die "Malformed settings line: $line"
        key=${line%%=*} value=${line#*=}
        [[ $key =~ ^[A-Z_]+$ && " ${USER_SETTINGS[*]} " == *" $key "* ]] || die "Unknown setting: $key"
        [[ $seen != *" $key "* ]] || die "Duplicate setting: $key"
        seen+="$key "
        printf -v "$key" '%s' "$value"
    done < "$1"
    for key in "${USER_SETTINGS[@]}"; do
        [[ $seen == *" $key "* ]] || die "Missing setting: $key"
    done
}

one_of() {
    local value=$1 option
    shift
    for option; do [[ $value == "$option" ]] && return 0; done
    return 1
}

# A branch or tag name git and GitHub accept; with commit_ok, also a full commit id.
valid_ref() {
    local ref=$1 commit_ok=${2:-no}
    if [[ $ref =~ ^[0-9a-f]{40}$ ]]; then [[ $commit_ok == yes ]]; return; fi
    [[ $ref =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$ && $ref != *..* && $ref != *//* \
        && $ref != */ && $ref != *. && $ref != *.lock ]]
}

valid_package_name() { [[ $1 =~ ^[a-z0-9@_+][a-z0-9@._+-]{0,99}$ ]]; }

supported_locale() {
    local file
    for file in /etc/locale.gen /usr/share/i18n/SUPPORTED; do
        [[ -r $file ]] && grep -Eq "^#?${1//./\\.}[[:space:]]+UTF-8" "$file" && return 0
    done
    return 1
}

known_keymap() {
    local maps
    maps=$(localectl list-keymaps --no-pager 2>/dev/null) || return 0  # Cannot list: trust the name.
    [[ -z $maps ]] || grep -qxF -- "$1" <<< "$maps"
}

known_layout() {
    local rules=/usr/share/X11/xkb/rules/base.lst
    [[ -r $rules ]] || return 0
    awk -v want="$1" '/^!/ { section = $2 } section == "layout" && $1 == want { found = 1 } END { exit !found }' "$rules"
}

# The interface already checked these; check again before anything uses them.
validate_settings() {
    local yes_no package packages=() layout
    DISK=$(readlink -f -- "$DISK")
    validate_disk
    one_of "$ROOT_FS" ext4 btrfs || die "Invalid root filesystem: $ROOT_FS"
    one_of "$SNAPSHOTS" yes no || die "Invalid snapshot setting: $SNAPSHOTS"
    [[ $SNAPSHOTS == no || $ROOT_FS == btrfs ]] || die 'Snapshots need a btrfs root filesystem.'
    one_of "$SWAP_MODE" partition zram none || die "Invalid swap mode: $SWAP_MODE"
    if [[ $SWAP_MODE == partition ]]; then
        [[ $SWAP_GIB =~ ^[1-9][0-9]{0,3}$ ]] || die 'Swap size must be a whole number of GiB, 1-9999.'
    else
        SWAP_GIB=0
    fi
    check_disk_size
    one_of "$KERNEL" linux linux-lts linux-zen || die "Invalid kernel: $KERNEL"
    one_of "$BOOTLOADER" refind grub limine catnip || die "Invalid boot loader: $BOOTLOADER"
    one_of "$SPLASH" plymouth mlem none || die "Invalid boot splash: $SPLASH"
    one_of "$GPU_NVIDIA_DRIVER" open nouveau none || die "Invalid NVIDIA driver: $GPU_NVIDIA_DRIVER"
    graphics_packages  # Stops when the NVIDIA choice does not match the detected hardware.
    for yes_no in GPU_VIDEO_ACCEL SOF_FIRMWARE PRINTING SUDO_USER_ENABLED EDITOR_CONFIG; do
        one_of "${!yes_no}" yes no || die "$yes_no must be yes or no."
    done
    [[ $TIMEZONE != /* && $TIMEZONE != *..* && -f /usr/share/zoneinfo/$TIMEZONE ]] || die "Unknown timezone: $TIMEZONE"
    [[ $LOCALE =~ ^[a-z]{2,3}_[A-Z]{2}\.UTF-8$ ]] && supported_locale "$LOCALE" || die "Unsupported locale: $LOCALE"
    [[ $KEYMAP =~ ^[a-zA-Z0-9_-]+$ ]] && known_keymap "$KEYMAP" || die "Unknown console keymap: $KEYMAP"
    loadkeys "$KEYMAP" >/dev/null 2>&1 || true  # Only possible on a virtual console.
    [[ $LAYOUT =~ ^[a-z0-9_]+(,[a-z0-9_]+)*$ ]] || die "Invalid desktop layout: $LAYOUT"
    for layout in ${LAYOUT//,/ }; do known_layout "$layout" || die "Unknown desktop layout: $layout"; done
    [[ $HOSTNAME =~ ^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$ ]] || die "Invalid hostname: $HOSTNAME"
    [[ $DESKTOP_USER =~ ^[a-z_][a-z0-9_-]{0,30}$ && $DESKTOP_USER != root ]] || die "Invalid username: $DESKTOP_USER"
    # The new system has the same system accounts and groups as the ISO; useradd -U needs both free.
    ! getent passwd "$DESKTOP_USER" >/dev/null && ! getent group "$DESKTOP_USER" >/dev/null \
        || die "$DESKTOP_USER is a system account or group name."
    one_of "$LOGIN_SHELL" fish bash || die "Invalid login shell: $LOGIN_SHELL"
    one_of "$GREETER" sddm mrrp || die "Invalid login screen: $GREETER"
    one_of "$FILE_MANAGER" pawth dolphin || die "Invalid file manager: $FILE_MANAGER"
    read -ra packages <<< "$EXTRA_PACKAGES"
    (( ${#packages[@]} <= 200 )) || die 'Select at most 200 additional packages.'
    for package in "${packages[@]}"; do
        valid_package_name "$package" || die "Invalid package name: $package"
    done
    valid_ref "$PENUMBRA_REF" || die "Penumbra needs a branch or tag, not: $PENUMBRA_REF"
    valid_ref "$PAWTH_REF" yes || die "Invalid Pawth branch, tag or commit: $PAWTH_REF"
    valid_ref "$CATNIP_REF" || die "Catnip needs a branch or tag, not: $CATNIP_REF"
    valid_ref "$MRRP_REF" || die "Mrrp needs a branch or tag, not: $MRRP_REF"
    valid_ref "$MLEM_REF" || die "Mlem needs a branch or tag, not: $MLEM_REF"
    if [[ $ROOT_FS == btrfs ]]; then require_tools mkfs.btrfs btrfs; fi
}

require_tools() {
    local command
    for command; do
        command -v "$command" >/dev/null || die "Missing ISO tool: $command (see docs/archiso.md)."
    done
}

# ─── Packages ────────────────────────────────────────────────────────────────

base_packages() {
    BASE_PACKAGES=(base base-devel "$KERNEL" linux-firmware mkinitcpio intel-ucode amd-ucode
        networkmanager sudo git curl nano man-db man-pages efibootmgr dosfstools
        e2fsprogs python dbus pciutils)
    # Catnip is built from source in the chroot; the others come from the repositories.
    case $BOOTLOADER in
        refind|grub|limine) BASE_PACKAGES+=("$BOOTLOADER") ;;
    esac
    # So is Mlem, whose package takes Plymouth's place and conflicts with it.
    if [[ $SPLASH == plymouth ]]; then BASE_PACKAGES+=(plymouth); fi
    if [[ $ROOT_FS == btrfs ]]; then BASE_PACKAGES+=(btrfs-progs); fi
    if [[ $SWAP_MODE == zram ]]; then BASE_PACKAGES+=(zram-generator); fi
    if [[ $SOF_FIRMWARE == yes ]]; then BASE_PACKAGES+=(sof-firmware); fi
}

# Packages a chosen feature needs; a failure to install them stops the installation.
feature_packages() {
    FEATURE_PACKAGES=()
    # Penumbra's installer themes the login screen it finds, so it has to be there first. Mrrp is
    # built from source in the chroot.
    if [[ $GREETER == sddm ]]; then FEATURE_PACKAGES+=(sddm); fi
    if [[ $FILE_MANAGER == dolphin ]]; then FEATURE_PACKAGES+=(dolphin archlinux-xdg-menu); fi
    if [[ $PRINTING == yes ]]; then FEATURE_PACKAGES+=(cups cups-pdf system-config-printer); fi
    if [[ $SNAPSHOTS == yes ]]; then FEATURE_PACKAGES+=(snapper snap-pac); fi
}

planned_packages() {
    local extra=()
    base_packages
    graphics_packages
    feature_packages
    read -ra extra <<< "$EXTRA_PACKAGES"
    PLANNED_PACKAGES=("${BASE_PACKAGES[@]}" "${GPU_PACKAGES[@]}" "${FEATURE_PACKAGES[@]}" "${extra[@]}")
    if needs_rustup; then PLANNED_PACKAGES+=(rustup); fi
}

# They pin their compiler in rust-toolchain.toml, which only rustup's cargo follows.
needs_rustup() { [[ $BOOTLOADER == catnip || $GREETER == mrrp || $SPLASH == mlem ]]; }

# Look the names up in fresh copies of the core, extra and multilib databases, kept apart from
# the ISO's own. Prints the names that are missing.
check_repo_packages() {
    local dir=$PACKAGE_CHECK_DIR output missing
    (( $# )) || return 0
    # Readable by all: pacman downloads as its unprivileged DownloadUser.
    [[ -d $dir ]] || mkdir -m 755 -- "$dir"
    [[ -O $dir && ! -L $dir ]] || die "Unsafe package check directory: $dir"
    mkdir -p -- "$dir/db"
    cp /etc/pacman.conf "$dir/pacman.conf"
    if ! grep -q '^\[multilib\]' "$dir/pacman.conf"; then
        printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> "$dir/pacman.conf"
    fi
    local pacman=(pacman --config "$dir/pacman.conf" --dbpath "$dir/db" --logfile /dev/null)
    if [[ -z $(find "$dir/db/sync" -name core.db -mmin -60 2>/dev/null) ]]; then
        "${pacman[@]}" -Sy --noconfirm >/dev/null || die 'Could not download the package databases.'
    fi
    if output=$("${pacman[@]}" -Sp --noconfirm --print-format %n -- "$@" 2>&1 >/dev/null < /dev/null); then
        return 0
    fi
    missing=$(sed -n 's/^error: target not found: //p' <<< "$output" | tr '\n' ' ')
    if [[ -n $missing ]]; then
        printf 'Not in the Arch repositories: %s\n' "${missing% }" >&2
    else
        printf '%s\n' "$output" >&2
    fi
    return 1
}

# ─── Graphics ────────────────────────────────────────────────────────────────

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

graphics_packages() {
    GPU_PACKAGES=(mesa lib32-mesa vulkan-icd-loader lib32-vulkan-icd-loader mesa-utils vulkan-tools)
    if (( GPU_INTEL )); then GPU_PACKAGES+=(vulkan-intel lib32-vulkan-intel); fi
    if (( GPU_AMD )); then GPU_PACKAGES+=(vulkan-radeon lib32-vulkan-radeon); fi
    case $GPU_NVIDIA_DRIVER in
        open)
            (( GPU_NVIDIA )) || die 'NVIDIA driver selected without a detected NVIDIA GPU.'
            GPU_PACKAGES+=("${KERNEL:-linux}-headers" nvidia-open-dkms nvidia-utils lib32-nvidia-utils
                           nvidia-settings egl-wayland nvidia-prime) ;;
        nouveau) GPU_PACKAGES+=(vulkan-nouveau lib32-vulkan-nouveau) ;;
        none) (( ! GPU_NVIDIA )) || die 'No driver selected for the detected NVIDIA GPU.' ;;
        *) die 'Invalid NVIDIA driver selection.' ;;
    esac
    # Hardware video decoding: Mesa covers AMD and Nouveau; Intel and NVIDIA need a VA-API driver.
    if [[ ${GPU_VIDEO_ACCEL:-no} == yes ]]; then
        GPU_PACKAGES+=(libva-utils)
        if (( GPU_INTEL )); then GPU_PACKAGES+=(intel-media-driver); fi
        if [[ $GPU_NVIDIA_DRIVER == open ]]; then GPU_PACKAGES+=(libva-nvidia-driver); fi
    fi
}

graphics_label() {
    local parts=()
    if (( GPU_INTEL )); then parts+=(Intel); fi
    if (( GPU_AMD )); then parts+=(AMD); fi
    case $GPU_NVIDIA_DRIVER in
        open) parts+=('NVIDIA (open driver)') ;;
        nouveau) parts+=('NVIDIA (Nouveau)') ;;
    esac
    (( ${#parts[@]} )) || parts=('Mesa defaults')
    local IFS=,
    printf '%s' "${parts[*]}"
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
            [[ -f $base && $(<"$base") == "$KERNEL" ]] || continue
            kernel=${base%/pkgbase}; kernel=${kernel##*/}
            dkms autoinstall -k "$kernel"
            modinfo -k "$kernel" nvidia_drm >/dev/null
            found=1
        done
        (( found )) || die "Cannot find the installed $KERNEL kernel for NVIDIA DKMS."
    fi
    printf 'Intel=%s\nAMD=%s\nNVIDIA=%s\nNVIDIA_DRIVER=%s\nVIDEO_ACCEL=%s\nPackages=%s\n' \
        "$GPU_INTEL" "$GPU_AMD" "$GPU_NVIDIA" "$GPU_NVIDIA_DRIVER" "$GPU_VIDEO_ACCEL" "${GPU_PACKAGES[*]}" \
        > /root/penumbra-install/graphics.txt
}

# ─── Login screen ────────────────────────────────────────────────────────────

greeter_label() {
    case $GREETER in
        sddm) printf 'SDDM' ;;
        mrrp) printf 'Mrrp' ;;
        *) die "Invalid login screen: $GREETER" ;;
    esac
}

# check_penumbra_file REF PATH WHY: whether a published Penumbra revision has a file, without
# downloading its files. The interface asks this before the review; fetch_sources looks again in
# the checkout.
check_penumbra_file() {
    local ref=$1 dir found=''
    valid_ref "$ref" || die "Penumbra needs a branch or tag, not: $ref"
    dir=$(mktemp -d /tmp/penumbra-theme.XXXXXXXX)
    if GIT_TERMINAL_PROMPT=0 git clone --quiet --depth 1 --filter=blob:none --no-checkout \
        --branch "$ref" -- "$PENUMBRA_URL" "$dir/Penumbra" 2> "$dir/errors"; then
        found=$(git -C "$dir/Penumbra" ls-tree --name-only HEAD -- "$2")
        rm -rf -- "$dir"
        [[ -n $found ]] || die "$3"
        return 0
    fi
    found=$(tail -n 1 "$dir/errors")
    rm -rf -- "$dir"
    die "Could not look into Penumbra $ref: $found"
}

check_mrrp_theme() { check_penumbra_file "$1" "$MRRP_THEME" "$(no_mrrp_theme "$1")"; }
check_mlem_theme() { check_penumbra_file "$1" "$MLEM_THEME" "$(no_mlem_theme "$1")"; }

no_mrrp_theme() {
    printf 'Penumbra %s has no theme for Mrrp. Choose a newer Penumbra revision, or SDDM.' "$1"
}

no_mlem_theme() {
    printf 'Penumbra %s has no theme for Mlem. Choose a newer Penumbra revision, or Plymouth.' "$1"
}

# ─── Boot splash ─────────────────────────────────────────────────────────────

splash_label() {
    case $SPLASH in
        plymouth) printf 'Plymouth' ;;
        mlem) printf 'Mlem' ;;
        none) printf 'none' ;;
        *) die "Invalid boot splash: $SPLASH" ;;
    esac
}

# What the kernel is told in the main boot entry. Only Plymouth reads splash; quiet keeps the
# kernel's messages off the screen, so Mlem takes Catnip's picture over as it is.
splash_args() {
    if [[ ${SPLASH:-plymouth} == plymouth ]]; then printf 'quiet splash'; else printf 'quiet'; fi
}

# ─── Boot loaders ────────────────────────────────────────────────────────────

bootloader_label() {
    case $BOOTLOADER in
        refind) printf 'rEFInd' ;;
        grub) printf 'GRUB' ;;
        limine) printf 'Limine' ;;
        catnip) printf 'Catnip' ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
}

bootloader_path() {
    case $BOOTLOADER in
        refind) printf '\\EFI\\refind\\refind_x64.efi' ;;
        grub) printf '\\EFI\\grub\\grubx64.efi' ;;
        limine) printf '\\EFI\\limine\\BOOTX64.EFI' ;;
        catnip) printf '\\EFI\\catnip\\catnipx64.efi' ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
}

# Kernel arguments that mount the installed root: root_args UUID.
root_args() {
    printf 'root=UUID=%s rw' "$1"
    if [[ ${ROOT_FS:-ext4} == btrfs ]]; then printf ' rootflags=subvol=@'; fi
}

refind_config() {
    local root_uuid=$1 efi_dir=${2:-/EFI/refind} kernel=${KERNEL:-linux} args
    args=$(root_args "$root_uuid")
    # Manual-entry icons are relative to the ESP root, unlike theme.conf assets.
    # Keep labels ASCII: rEFInd's default font/parser cannot display a UTF-8 em dash.
    cat <<EOF
timeout 5
scanfor manual
include themes/penumbra/theme.conf
menuentry "Arch Linux - Penumbra" {
    icon $efi_dir/themes/penumbra/icons/os_arch.png
    loader /vmlinuz-$kernel
    initrd /initramfs-$kernel.img
    options "$args $(splash_args)"
}
menuentry "Arch Linux - console recovery" {
    icon $efi_dir/themes/penumbra/icons/os_arch.png
    loader /vmlinuz-$kernel
    initrd /initramfs-$kernel.img
    options "$args systemd.unit=multi-user.target"
}
EOF
}

catnip_config() {
    local root_uuid=$1 kernel=${KERNEL:-linux} args handoff=''
    args=$(root_args "$root_uuid")
    # Catnip leaves the theme's planet on the screen, and Mlem goes on from it.
    if [[ ${SPLASH:-plymouth} == mlem ]]; then handoff=$'\nhandoff = "image"'; fi
    # Kernels live on the FAT32 ESP, which Catnip reads directly; microcode is in the initramfs.
    cat <<EOF
# Written by the Penumbra Arch installer.
# Reference: /usr/share/doc/catnip/docs/configuration.md
version = 1

[boot]
timeout = 5
default = "arch"

[display]
theme = "penumbra"$handoff

[discovery]
# Catnip's own fallback copy, EFI/BOOT/BOOTX64.EFI.
hide = ["auto-efi-boot-bootx64"]

[[entry]]
id = "arch"
title = "Arch Linux - Penumbra"
icon = "arch"
kernel = "/vmlinuz-$kernel"
initrd = ["/initramfs-$kernel.img"]
options = "$args $(splash_args)"

[[entry]]
id = "arch-console"
parent = "arch"
title = "Arch Linux - console recovery"
options = "$args systemd.unit=multi-user.target"
EOF
}

# The managed block matches tools/install-boot.py's limine_theme, so a later
# `install.sh --boot-only` replaces it in place. Global options precede the first entry.
limine_config() {
    local root_uuid=$1 kernel=${KERNEL:-linux} args
    args=$(root_args "$root_uuid")
    cat <<EOF
# BEGIN PENUMBRA LIMINE
# Appearance only: entries, timeout and default entry are unchanged.
wallpaper: boot():/limine/penumbra/background.png
wallpaper_style: centered
backdrop: 07070b
interface_branding: P E N U M B R A
interface_branding_colour: b8a4cf
interface_help_colour: b69af7
interface_help_colour_bright: dac5ff
term_palette: 0d0a12;ef8fa4;a5ccb3;e5c89a;a1a5e9;b69af7;9ccbd2;ded5e8
term_palette_bright: 71637f;f7a3b6;b9e0c6;f4dab0;b8bdf5;ceb4ff;b4e0e5;faf5ff
term_foreground: c8bbde
term_foreground_bright: f3eaff
term_background: ff000000
term_background_bright: ff000000
term_margin: 0
term_margin_gradient: 0
# END PENUMBRA LIMINE

# Written by the Penumbra Arch installer. Reference: /usr/share/doc/limine/CONFIG.md
timeout: 5

/Arch Linux - Penumbra
    protocol: linux
    path: boot():/vmlinuz-$kernel
    cmdline: $args $(splash_args)
    module_path: boot():/initramfs-$kernel.img

/Arch Linux - console recovery
    protocol: linux
    path: boot():/vmlinuz-$kernel
    cmdline: $args systemd.unit=multi-user.target
    module_path: boot():/initramfs-$kernel.img
EOF
}

# Limine is a standalone EFI file: refresh both ESP copies when the package changes.
limine_pacman_hook() {
    cat <<'EOF'
# Written by the Penumbra Arch installer.
[Trigger]
Operation = Install
Operation = Upgrade
Type = Package
Target = limine

[Action]
Description = Deploying Limine to the EFI system partition...
When = PostTransaction
Exec = /bin/sh -c 'cp /usr/share/limine/BOOTX64.EFI /boot/EFI/limine/BOOTX64.EFI && cp /usr/share/limine/BOOTX64.EFI /boot/EFI/BOOT/BOOTX64.EFI'
EOF
}

# Installer defaults, then the same managed theme block tools/install-boot.py writes.
grub_defaults() {
    cat <<EOF

# Written by the Penumbra Arch installer. The CPU microcode is in the initramfs.
GRUB_TIMEOUT=5
GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 $(splash_args)"
GRUB_GFXMODE=auto
GRUB_EARLY_INITRD_LINUX_STOCK=''

# BEGIN PENUMBRA GRUB
GRUB_THEME="/boot/grub/themes/penumbra/theme.txt"
GRUB_TERMINAL_OUTPUT="gfxterm"
# END PENUMBRA GRUB
EOF
}

# /etc/grub.d script: grub-mkconfig copies everything after its first three lines.
grub_console_entry() {
    local root_uuid=$1 esp_uuid=$2 kernel=${KERNEL:-linux} args
    args=$(root_args "$root_uuid")
    cat <<EOF
#!/bin/sh
# Written by the Penumbra Arch installer: a console boot without the desktop or the splash.
exec tail -n +4 "\$0"
menuentry 'Arch Linux - console recovery' --class arch --class gnu-linux --class os {
	search --no-floppy --fs-uuid --set=root $esp_uuid
	linux /vmlinuz-$kernel $args systemd.unit=multi-user.target
	initrd /initramfs-$kernel.img
}
EOF
}

copy_boot_tree() {
    # The ESP is FAT32: it cannot preserve Unix ownership/modes. Copy contents into an
    # explicit destination so retrying a partial copy cannot nest another theme folder.
    mkdir -p -- "$2"
    cp -r --no-preserve=ownership,mode -- "$1/." "$2/"
}

# One file onto the ESP, without the chmod that FAT refuses.
copy_to_esp() {
    mkdir -p -- "${2%/*}"
    cp --no-preserve=ownership,mode -- "$1" "$2"
}

# ─── Live ISO stage ──────────────────────────────────────────────────────────

fetch_sources() {
    PHASE='GitHub source preflight'
    if [[ -z $WORK ]]; then
        WORK=$(mktemp -d /tmp/penumbra-arch.XXXXXXXX)
        chmod 755 "$WORK"
    fi
    git clone --depth 1 --branch "$PENUMBRA_REF" -- "$PENUMBRA_URL" "$WORK/Penumbra"
    [[ -x $WORK/Penumbra/tools/build-arch-packages.sh && -f $WORK/Penumbra/packaging/arch/PKGBUILD.in ]] \
        || die 'The selected Penumbra revision lacks Arch release packaging.'
    if [[ $PENUMBRA_REF == "$RELEASE_TAG" ]]; then
        local tag_commit
        tag_commit=$(git -C "$WORK/Penumbra" rev-parse --verify "refs/tags/$RELEASE_TAG^{commit}") || die 'The release tag is missing.'
        [[ $tag_commit == "$(git -C "$WORK/Penumbra" rev-parse HEAD)" && v$(cat "$WORK/Penumbra/VERSION") == "$RELEASE_TAG" ]] \
            || die 'Release tag, checkout and VERSION disagree.'
    fi
    [[ -f $WORK/Penumbra/install.sh ]] || die 'The Penumbra checkout is missing its installer.'
    grep -q -- '--offline)' "$WORK/Penumbra/install.sh" \
        || die 'Publish the Penumbra install.sh --offline change to GitHub first, or choose a revision containing it. No disk has been erased.'
    [[ -f $WORK/Penumbra/config/mango/config.conf && -f $WORK/Penumbra/config/systemd/user/penumbra-idle.service ]] \
        || die 'Choose a published MangoWM-only desktop revision. No disk has been erased.'
    [[ -d $WORK/Penumbra/boot/$BOOTLOADER ]] \
        || die "The selected Penumbra revision has no $(bootloader_label) theme: choose another boot loader or a newer revision. No disk has been erased."
    PENUMBRA_COMMIT=$(git -C "$WORK/Penumbra" rev-parse HEAD)
    if [[ $FILE_MANAGER == pawth ]]; then fetch_pawth; fi
    if [[ $BOOTLOADER == catnip ]]; then fetch_catnip; fi
    if [[ $GREETER == mrrp ]]; then fetch_mrrp; fi
    if [[ $SPLASH == mlem ]]; then fetch_mlem; fi
    say "Penumbra commit: $PENUMBRA_COMMIT"
    if [[ $FILE_MANAGER == pawth ]]; then say "Pawth commit: $PAWTH_COMMIT"; fi
    if [[ $BOOTLOADER == catnip ]]; then say "Catnip commit: $CATNIP_COMMIT"; fi
    if [[ $GREETER == mrrp ]]; then say "Mrrp commit: $MRRP_COMMIT"; fi
    if [[ $SPLASH == mlem ]]; then say "Mlem commit: $MLEM_COMMIT"; fi
    echo 'The GitHub installer and PKGBUILDs execute code during installation.'
    if ask 'Review the build recipes and Penumbra installer?'; then
        local review=("$WORK/Penumbra/install.sh")
        if [[ $FILE_MANAGER == pawth ]]; then review=("$WORK/pawth-build/PKGBUILD" "${review[@]}"); fi
        if [[ $BOOTLOADER == catnip ]]; then review+=("$WORK/catnip-build/PKGBUILD"); fi
        if [[ $GREETER == mrrp ]]; then review+=("$WORK/mrrp-build/PKGBUILD"); fi
        if [[ $SPLASH == mlem ]]; then review+=("$WORK/mlem-build/PKGBUILD"); fi
        less "${review[@]}"
    fi
}

fetch_pawth() {
    git init -q "$WORK/Pawth"
    git -C "$WORK/Pawth" fetch --depth 1 -- "$PAWTH_URL" "$PAWTH_REF"
    git -C "$WORK/Pawth" checkout --detach FETCH_HEAD
    [[ -f $WORK/Pawth/build-aux/PKGBUILD ]] || die 'The Pawth checkout is missing its PKGBUILD.'
    PAWTH_COMMIT=$(git -C "$WORK/Pawth" rev-parse HEAD)
    mkdir "$WORK/pawth-build"
    cp "$WORK/Pawth/build-aux/PKGBUILD" "$WORK/pawth-build/PKGBUILD.upstream"
    cp "$WORK/pawth-build/PKGBUILD.upstream" "$WORK/pawth-build/PKGBUILD"
    # The published recipe downloads its release's tarball without a checksum (SKIP), whatever
    # revision was chosen. Build the source fetched with it instead, checked by its checksum.
    git -C "$WORK/Pawth" archive --format=tar.gz --prefix="Pawth-$PAWTH_COMMIT/" \
        -o "$WORK/pawth-build/pawth-$PAWTH_COMMIT.tar.gz" HEAD
    local checksum
    checksum=$(sha256sum "$WORK/pawth-build/pawth-$PAWTH_COMMIT.tar.gz")
    cat >> "$WORK/pawth-build/PKGBUILD" <<EOF

# penumbra-install: use a verified local snapshot of the same GitHub commit as this recipe.
source=('pawth-$PAWTH_COMMIT.tar.gz')
sha256sums=('${checksum%% *}')
_srcdir='Pawth-$PAWTH_COMMIT'
EOF
}

fetch_catnip() {
    [[ -f $WORK/Penumbra/boot/catnip/theme.toml ]] \
        || die 'The selected Penumbra revision has no Catnip theme: choose another boot loader, or a newer revision. No disk has been erased.'
    # A full clone: makepkg mirrors it, and its pkgver counts the commits.
    git clone --branch "$CATNIP_REF" -- "$CATNIP_URL" "$WORK/catnip-build/Catnip.git"
    CATNIP_COMMIT=$(git -C "$WORK/catnip-build/Catnip.git" rev-parse HEAD)
    # The recipe is catnip-boot-git since Catnip 1.1.1, and catnip-git before.
    local recipe=$WORK/catnip-build/Catnip.git/packaging/aur/catnip-boot-git
    [[ -d $recipe ]] || recipe=${recipe%/*}/catnip-git
    [[ -f $recipe/PKGBUILD && -f $WORK/catnip-build/Catnip.git/rust-toolchain.toml ]] \
        || die 'The selected Catnip revision lacks its Arch package recipe. No disk has been erased.'
    cp "$recipe/"* "$WORK/catnip-build/"
}

fetch_mrrp() {
    local build=$WORK/mrrp-build
    [[ -f $WORK/Penumbra/$MRRP_THEME ]] || die "$(no_mrrp_theme "$PENUMBRA_REF") No disk has been erased."
    # A full clone: makepkg mirrors it, and its pkgver counts the commits.
    git clone --branch "$MRRP_REF" -- "$MRRP_URL" "$build/mrrp.git"
    MRRP_COMMIT=$(git -C "$build/mrrp.git" rev-parse HEAD)
    [[ -f $build/mrrp.git/packaging/PKGBUILD && -f $build/mrrp.git/packaging/mrrp.install && -f $build/mrrp.git/rust-toolchain.toml ]] \
        || die 'The selected Mrrp revision lacks its Arch package recipe. No disk has been erased.'
    cp "$build/mrrp.git/packaging/PKGBUILD" "$build/mrrp.git/packaging/mrrp.install" "$build/"
}

fetch_mlem() {
    local build=$WORK/mlem-build
    [[ -f $WORK/Penumbra/$MLEM_THEME ]] || die "$(no_mlem_theme "$PENUMBRA_REF") No disk has been erased."
    # A full clone: makepkg mirrors it, and its pkgver counts the commits.
    git clone --branch "$MLEM_REF" -- "$MLEM_URL" "$build/mlem.git"
    MLEM_COMMIT=$(git -C "$build/mlem.git" rev-parse HEAD)
    [[ -f $build/mlem.git/packaging/PKGBUILD && -f $build/mlem.git/packaging/mlem.install && -f $build/mlem.git/rust-toolchain.toml ]] \
        || die 'The selected Mlem revision lacks its Arch package recipe. No disk has been erased.'
    cp "$build/mlem.git/packaging/PKGBUILD" "$build/mlem.git/packaging/mlem.install" "$build/"
}

partition_layout() {
    printf 'label: gpt\nsize=1GiB, type=U, name="EFI System"\n'
    if [[ $SWAP_MODE == partition ]]; then printf 'size=%sGiB, type=S, name="Linux swap"\n' "$SWAP_GIB"; fi
    printf 'type=L, name="Arch Linux"\n'
}

layout_label() {
    local swap root
    case $SWAP_MODE in
        partition) swap=" + $SWAP_GIB GiB swap" ;;
        zram) swap=' (swap on zram)' ;;
        *) swap='' ;;
    esac
    root="ext4 root"
    if [[ $ROOT_FS == btrfs ]]; then root="btrfs root (@ @home @log @pkg @snapshots)"; fi
    printf '1 GiB EFI /boot%s + %s' "$swap" "$root"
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
    printf 'ERASE %s -> GPT: %s\n' "$DISK" "$(layout_label)"
    printf 'Host: %s | User: %s | Sudo: %s | Shell: %s | Locale: %s | Zone: %s\n' \
        "$HOSTNAME" "$DESKTOP_USER" "$SUDO_USER_ENABLED" "$LOGIN_SHELL" "$LOCALE" "$TIMEZONE"
    printf 'Kernel: %s | Boot: %s | Splash: %s | Graphics: %s | Login: %s | Files: %s | Snapshots: %s\n' \
        "$KERNEL" "$(bootloader_label)" "$(splash_label)" "$(graphics_label)" "$(greeter_label)" "$FILE_MANAGER" "$SNAPSHOTS"
    if [[ -n $EXTRA_PACKAGES ]]; then printf 'Additional packages: %s\n' "$EXTRA_PACKAGES"; fi
    local confirmation
    read -r -p "Type ERASE $DISK exactly to continue: " confirmation
    [[ $confirmation == "ERASE $DISK" ]] || die 'Erasure cancelled.'
    validate_disk
    wipefs --all "$DISK"
    partition_layout | sfdisk --wipe always "$DISK"
    partprobe "$DISK"
    udevadm settle
    BOOT_PART=$(partition_path "$DISK" 1)
    if [[ $SWAP_MODE == partition ]]; then
        SWAP_PART=$(partition_path "$DISK" 2)
        ROOT_PART=$(partition_path "$DISK" 3)
        [[ -b $SWAP_PART ]] || die 'New partition devices did not appear.'
    else
        ROOT_PART=$(partition_path "$DISK" 2)
    fi
    [[ -b $BOOT_PART && -b $ROOT_PART ]] || die 'New partition devices did not appear.'
    mkfs.fat -F 32 -n PENUMBRAEFI "$BOOT_PART"
    if [[ -n $SWAP_PART ]]; then mkswap -L penumbra-swap "$SWAP_PART"; fi
    mkdir -p "$TARGET"
    if [[ $ROOT_FS == btrfs ]]; then
        mkfs.btrfs -f -L penumbra-root "$ROOT_PART"
        mount_btrfs
    else
        mkfs.ext4 -F -L penumbra-root "$ROOT_PART"
        mount "$ROOT_PART" "$TARGET"
        MOUNTED=1
    fi
    mkdir -p "$TARGET/boot"
    mount -o umask=0077 "$BOOT_PART" "$TARGET/boot"
    if [[ -n $SWAP_PART ]]; then
        swapon "$SWAP_PART"
        SWAP_ACTIVE=1
    fi
}

mount_btrfs() {
    local entry
    mount "$ROOT_PART" "$TARGET"
    MOUNTED=1
    for entry in "${BTRFS_SUBVOLUMES[@]}"; do btrfs subvolume create "$TARGET/${entry%%:*}"; done
    umount "$TARGET"
    # @ first, so the other mount points are created inside it.
    for entry in "${BTRFS_SUBVOLUMES[@]}"; do
        mkdir -p "$TARGET${entry#*:}"
        mount -o "$BTRFS_OPTIONS,subvol=${entry%%:*}" "$ROOT_PART" "$TARGET${entry#*:}"
    done
}

# genfstab output for our mounts only. subvolid= would pin a btrfs mount to the original
# subvolume even after a snapshot rollback replaces it, so only subvol= is kept.
target_fstab() {
    genfstab -U "$TARGET" | awk '$3 != "swap"' | sed -E 's/subvolid=[0-9]+,//; s/,subvolid=[0-9]+//'
    if [[ -n $SWAP_PART ]]; then
        printf 'UUID=%s none swap defaults 0 0\n' "$(blkid -s UUID -o value "$SWAP_PART")"
    fi
}

install_base() {
    PHASE='base installation'
    base_packages
    pacstrap -K "$TARGET" "${BASE_PACKAGES[@]}"
    # Generate only our mounts and our swap, never unrelated live-environment swap entries.
    target_fstab > "$TARGET/etc/fstab"
    install -d -m 700 "$TARGET/root/penumbra-install"
    cp -a "$WORK/Penumbra" "$TARGET/root/penumbra-install/"
    if [[ $FILE_MANAGER == pawth ]]; then cp -a "$WORK/pawth-build" "$TARGET/root/penumbra-install/"; fi
    if [[ $BOOTLOADER == catnip ]]; then cp -a "$WORK/catnip-build" "$TARGET/root/penumbra-install/"; fi
    if [[ $GREETER == mrrp ]]; then cp -a "$WORK/mrrp-build" "$TARGET/root/penumbra-install/"; fi
    if [[ $SPLASH == mlem ]]; then cp -a "$WORK/mlem-build" "$TARGET/root/penumbra-install/"; fi
    # Configuration contains no passwords, and is shell-escaped before being sourced in chroot.
    local key
    for key in "${TARGET_SETTINGS[@]}"; do
        printf '%s=%q\n' "$key" "${!key}"
    done > "$TARGET/root/penumbra-install/settings"
    install -m 700 "$SELF" "$TARGET/root/penumbra-install/penumbra-install.sh"
    PHASE='system configuration and desktop installation'
    arch-chroot "$TARGET" /bin/bash /root/penumbra-install/penumbra-install.sh --inside-chroot
}

register_boot_entry() {
    PHASE='registering firmware boot entry'
    if ! efibootmgr --create --disk "$DISK" --part 1 --label "Penumbra ($(bootloader_label))" \
        --loader "$(bootloader_path)"; then
        echo 'NVRAM entry could not be created. Use the firmware disk/fallback boot option.'
    fi
}

# ─── Chroot stage ────────────────────────────────────────────────────────────

load_target_settings() {
    [[ $EUID == 0 && -f /root/penumbra-install/settings ]] || die 'Internal chroot stage only.'
    systemd-detect-virt --chroot --quiet || die 'Refusing to run the target stage outside a chroot.'
    # shellcheck disable=SC1091
    source /root/penumbra-install/settings
}

file_manager_id() {
    case $FILE_MANAGER in
        pawth) printf 'io.github.TLia1.Pawth' ;;
        dolphin) printf 'org.kde.dolphin' ;;
        *) die "Invalid file manager: $FILE_MANAGER" ;;
    esac
}

# install.sh keeps the shell useradd gave (bash) with "keep".
shell_option() { if [[ $LOGIN_SHELL == fish ]]; then printf fish; else printf keep; fi; }

configure_target() {
    load_target_settings
    PHASE='creating the user'
    # Accounts and passwords first: everything after them runs unattended.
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
    say 'The rest of the installation runs without questions.'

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
    configure_zram
    systemctl enable NetworkManager systemd-timesyncd

    local home=/home/$DESKTOP_USER repo
    repo=$home/Penumbra
    install -d -o "$DESKTOP_USER" -g "$DESKTOP_USER" "$home/.cache"
    mv /root/penumbra-install/Penumbra "$repo"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$repo"
    if needs_rustup; then prepare_rustup; fi
    if [[ $FILE_MANAGER == pawth ]]; then build_pawth "$home"; fi
    install_dolphin
    install_printing
    if [[ $BOOTLOADER == catnip ]]; then build_catnip "$home"; fi
    if [[ $SPLASH == mlem ]]; then build_mlem "$home"; fi
    install_greeter "$home"
    install_penumbra "$repo" "$home"
    repo=/usr/share/penumbra-desktop
    bash "$repo/install.sh" --system-only --offline --user "$DESKTOP_USER" --distro arch \
        --layout "$LAYOUT" --shell "$(shell_option)" --file-manager "$(file_manager_id)" \
        --remove-legacy no --yes < /dev/null
    # Before the desktop user's pass, which themes every installed app it has colours for.
    install_extra_packages
    configure_desktop_user "$repo" "$home"
    configure_boot "$repo"
    configure_snapshots
    {
        printf 'Penumbra %s (%s)\n' "$PENUMBRA_COMMIT" "$PENUMBRA_REF"
        if [[ $FILE_MANAGER == pawth ]]; then printf 'Pawth %s\n' "$PAWTH_COMMIT"; fi
        if [[ $BOOTLOADER == catnip ]]; then printf 'Catnip %s\n' "$CATNIP_COMMIT"; fi
        if [[ $GREETER == mrrp ]]; then printf 'Mrrp %s\n' "$MRRP_COMMIT"; fi
        if [[ $SPLASH == mlem ]]; then printf 'Mlem %s\n' "$MLEM_COMMIT"; fi
    } > /root/penumbra-install/sources.txt
}

configure_zram() {
    [[ $SWAP_MODE == zram ]] || return 0
    # Half the RAM, at most 8 GiB, compressed; tuning from the Arch wiki's zram page.
    printf '[zram0]\nzram-size = min(ram / 2, 8192)\ncompression-algorithm = zstd\n' \
        > /etc/systemd/zram-generator.conf
    printf 'vm.swappiness = 180\nvm.watermark_boost_factor = 0\nvm.watermark_scale_factor = 125\nvm.page-cluster = 0\n' \
        > /etc/sysctl.d/99-penumbra-zram.conf
}

prepare_rustup() {
    PHASE='installing rustup'
    # Catnip, Mrrp and Mlem pin their compiler with rustup (Catnip its UEFI targets too), which conflicts
    # with Arch's rust package; Pawth's cargo then comes from rustup's stable toolchain.
    pacman -S --needed --noconfirm rustup
    runuser -u "$DESKTOP_USER" -- rustup default stable
}

# makepkg_deps BUILD_DIR NAME: install a recipe's dependencies that are not yet provided.
# A PKGBUILD is shell code: only makepkg as the unprivileged user evaluates it.
makepkg_deps() {
    local build=$1 name=$2 deps=()
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && makepkg --printsrcinfo' _ "$build" > "/root/penumbra-install/$name.SRCINFO"
    mapfile -t deps < <(awk '$1 ~ /^(depends|makedepends|checkdepends)(_x86_64)?$/ && $2 == "=" {print $3}' \
        "/root/penumbra-install/$name.SRCINFO" | sort -u)
    (( ${#deps[@]} )) || die "No $name dependencies found in the fetched recipe."
    # Skip what is already provided, such as cargo by rustup.
    mapfile -t deps < <(pacman -T -- "${deps[@]}" || true)
    if (( ${#deps[@]} )); then pacman -S --needed --noconfirm -- "${deps[@]}"; fi
}

# makepkg_install BUILD_DIR NAME [OPTION...]: build as the desktop user, with more of makepkg's
# options if any, then install the result.
makepkg_install() {
    local build=$1 name=$2 packages=()
    shift 2
    # shellcheck disable=SC2016 # Expanded by the unprivileged inner shell.
    runuser -u "$DESKTOP_USER" -- bash -c 'cd "$1" && shift && makepkg --cleanbuild --noconfirm "$@"' _ "$build" "$@"
    mapfile -t packages < <(find "$build" -maxdepth 1 -type f -name '*.pkg.tar.*' ! -name '*.sig')
    (( ${#packages[@]} )) || die "$name build produced no package."
    pacman -U --noconfirm -- "${packages[@]}"
}

build_pawth() {
    local build=$1/.cache/pawth-build
    PHASE='installing Pawth dependencies'
    mv /root/penumbra-install/pawth-build "$build"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build"
    makepkg_deps "$build" pawth
    pacman -S --needed --noconfirm gvfs gvfs-mtp gvfs-smb udisks2
    PHASE='building Pawth'
    makepkg_install "$build" Pawth
    command -v pawth >/dev/null || die 'The built package did not install pawth.'
}

build_catnip() {
    local build=$1/.cache/catnip-build
    PHASE='building Catnip'
    mv /root/penumbra-install/catnip-build "$build"
    # Build the commit fetched and shown before erasure, not whatever GitHub has now.
    printf '\n# penumbra-install: build the commit fetched before disk erasure.\nsource=("Catnip::git+file://%s/Catnip.git#commit=%s")\n' \
        "$build" "$CATNIP_COMMIT" >> "$build/PKGBUILD"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build"
    makepkg_deps "$build" catnip
    makepkg_install "$build" Catnip
    command -v catnipctl >/dev/null || die 'The built package did not install catnipctl.'
}

# Before Penumbra's own installer, which themes and enables the login screen it finds.
install_greeter() {
    PHASE="installing $(greeter_label)"
    case $GREETER in
        sddm) pacman -S --needed --noconfirm sddm ;;
        mrrp) build_mrrp "$1" ;;
    esac
}

build_mrrp() {
    local build=$1/.cache/mrrp-build
    PHASE='building Mrrp'
    mv /root/penumbra-install/mrrp-build "$build"
    mrrp_recipe "$build" >> "$build/PKGBUILD"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build"
    makepkg_deps "$build" mrrp
    # Its tests are for Mrrp's developers, and some want more than a chroot has.
    makepkg_install "$build" Mrrp --nocheck
    [[ -x /usr/lib/mrrp/mrrpd ]] && command -v mrrp >/dev/null || die 'The built package did not install Mrrp.'
}

# What goes at the end of Mrrp's recipe: the commit fetched and shown before erasure, not whatever
# GitHub has now, and without the program that shows themes in a window.
mrrp_recipe() {
    printf '\n# penumbra-install: build the commit fetched before disk erasure, and only the display manager.\n'
    printf 'pkgname=(mrrp-git)\nsource=("mrrp::git+file://%s/mrrp.git#commit=%s")\n' "$1" "$MRRP_COMMIT"
}

# The boot splash in Plymouth's place, before the initramfs is made with its hook.
build_mlem() {
    local build=$1/.cache/mlem-build
    PHASE='building Mlem'
    mv /root/penumbra-install/mlem-build "$build"
    mlem_recipe "$build" >> "$build/PKGBUILD"
    chown -R "$DESKTOP_USER:$DESKTOP_USER" "$build"
    makepkg_deps "$build" mlem
    # Its tests are for Mlem's developers, and some want a virtual machine.
    makepkg_install "$build" Mlem --nocheck
    [[ -x /usr/lib/mlem/mlemd && -f /usr/lib/initcpio/install/mlem ]] && command -v mlem >/dev/null \
        || die 'The built package did not install Mlem.'
}

# What goes at the end of Mlem's recipe: the commit fetched and shown before erasure, and without
# the program that shows themes in a window.
mlem_recipe() {
    printf '\n# penumbra-install: build the commit fetched before disk erasure, and only the boot splash.\n'
    printf 'pkgname=(mlem-git)\nsource=("mlem::git+file://%s/mlem.git#commit=%s")\n' "$1" "$MLEM_COMMIT"
}

install_dolphin() {
    [[ $FILE_MANAGER == dolphin ]] || return 0
    PHASE='installing Dolphin'
    pacman -S --needed --noconfirm dolphin archlinux-xdg-menu
    # Outside Plasma, KDE applications find "Open with" programs through this menu.
    grep -qx 'XDG_MENU_PREFIX=arch-' /etc/environment 2>/dev/null \
        || printf 'XDG_MENU_PREFIX=arch-\n' >> /etc/environment
}

install_printing() {
    [[ $PRINTING == yes ]] || return 0
    PHASE='installing printing support'
    pacman -S --needed --noconfirm cups cups-pdf system-config-printer
    systemctl enable cups.socket
}

install_penumbra() {
    local repo=$1 artifacts=$2/.cache/penumbra-packages part file packages=() parts=(desktop apps boot)
    PHASE='installing Penumbra'
    runuser -u "$DESKTOP_USER" -- "$repo/tools/build-arch-packages.sh" "$artifacts"
    if [[ $EDITOR_CONFIG == yes ]]; then parts+=(editor); fi
    for part in "${parts[@]}"; do
        file=$(find "$artifacts" -maxdepth 1 -type f -name "penumbra-$part-[0-9]*.pkg.tar.zst" -print -quit)
        [[ -n $file ]] || die "The Penumbra build produced no penumbra-$part package."
        packages+=("$file")
    done
    pacman -U --noconfirm -- "${packages[@]}"
}

# Additional packages were looked up before erasure, but one can still conflict with what the
# installation chose. Install what can be installed and report the rest instead of stopping.
install_extra_packages() {
    local packages=() failed=() package
    read -ra packages <<< "$EXTRA_PACKAGES"
    (( ${#packages[@]} )) || return 0
    PHASE='installing additional packages'
    if pacman -S --needed --noconfirm -- "${packages[@]}"; then return 0; fi
    echo 'Retrying the additional packages one at a time.'
    for package in "${packages[@]}"; do
        pacman -S --needed --noconfirm -- "$package" || failed+=("$package")
    done
    if (( ${#failed[@]} )); then
        printf '%s\n' "${failed[@]}" > /root/penumbra-install/extra-packages-failed.txt
        warn "these additional packages were not installed: ${failed[*]}"
    fi
}

configure_desktop_user() {
    local repo=$1 home=$2
    # A private D-Bus session lets gsettings/dconf save settings without a desktop login.
    runuser -u "$DESKTOP_USER" -- env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME \
        -u XDG_CACHE_HOME -u XDG_RUNTIME_DIR -u MANGO_INSTANCE_SIGNATURE \
        HOME="$home" USER="$DESKTOP_USER" LOGNAME="$DESKTOP_USER" \
        dbus-run-session -- bash "$repo/install.sh" --user-only --offline --distro arch \
        --layout "$LAYOUT" --shell "$(shell_option)" --file-manager "$(file_manager_id)" --yes < /dev/null
}

mkinitcpio_hooks() {
    local splash=''
    # Both splash hooks come right after systemd's; Mlem's needs it.
    case ${SPLASH:-plymouth} in
        plymouth) splash=' plymouth' ;;
        mlem) splash=' mlem' ;;
    esac
    local hooks="base systemd$splash autodetect microcode modconf kms keyboard sd-vconsole block filesystems"
    # Catnip boots read-only snapper snapshots through its overlay, after filesystems.
    if [[ $BOOTLOADER == catnip && $SNAPSHOTS == yes ]]; then hooks+=' sd-catnip-overlay'; fi
    printf '%s fsck' "$hooks"
}

configure_boot() {
    local repo=$1 kernel=$KERNEL
    PHASE="configuring $(bootloader_label) and the boot splash"
    [[ $(findmnt -nro FSTYPE -M /boot) == vfat ]] || die 'Mount the installation EFI partition at /boot first.'
    [[ -d $repo/boot/$BOOTLOADER && -s /boot/vmlinuz-$kernel ]] \
        || die 'The desktop checkout or installed kernel is missing; boot repair cannot continue.'
    # Write a fresh known configuration: do not inherit the ISO's root= or archisodevice=.
    local root_uuid
    root_uuid=$(findmnt -nro UUID /)
    [[ -n $root_uuid ]] || die 'Cannot determine installed root UUID.'
    cat > /etc/mkinitcpio.conf <<EOF
MODULES=()
BINARIES=()
FILES=()
HOOKS=($(mkinitcpio_hooks))
EOF
    configure_splash "$repo"
    # Catnip first: Mlem's hook puts Catnip's handoff picture into the images.
    if [[ $BOOTLOADER == catnip ]]; then install_catnip "$repo" "$root_uuid"; fi
    mkinitcpio -P
    # All kernels/initramfs live on FAT32 /boot; no EFI filesystem driver is needed.
    case $BOOTLOADER in
        refind) install_refind "$repo" "$root_uuid" ;;
        grub) install_grub "$repo" "$root_uuid" ;;
        limine) install_limine "$repo" "$root_uuid" ;;
        catnip) ;;
        *) die "Invalid boot loader: $BOOTLOADER" ;;
    esac
    [[ -s /boot/vmlinuz-$kernel && -s /boot/initramfs-$kernel.img ]] || die 'Kernel or initramfs missing.'
    lsinitcpio "/boot/initramfs-$kernel.img" > /root/penumbra-install/initramfs-contents.txt
    check_splash_initramfs /root/penumbra-install/initramfs-contents.txt
    if [[ ${GPU_NVIDIA_DRIVER:-none} == open ]]; then
        grep -Eq '/nvidia[-_]drm\.ko(\.|$)' /root/penumbra-install/initramfs-contents.txt \
            || die 'NVIDIA DRM module missing from initramfs.'
    fi
}

# The splash's theme, before the images are made.
configure_splash() {
    local repo=$1
    case $SPLASH in
        plymouth)
            [[ -d $repo/boot/plymouth ]] || die 'The desktop package has no Plymouth theme.'
            copy_boot_tree "$repo/boot/plymouth" /usr/share/plymouth/themes/penumbra
            if [[ -f /usr/share/plymouth/themes/spinner/keymap-render.png ]]; then
                cp /usr/share/plymouth/themes/spinner/keymap-render.png /usr/share/plymouth/themes/penumbra/
            fi
            plymouth-set-default-theme penumbra
            ;;
        mlem)
            [[ -f $repo/$MLEM_THEME ]] || die 'The desktop package has no Mlem theme.'
            copy_boot_tree "$repo/boot/mlem" /etc/mlem/themes/penumbra
            # It checks that the theme compiles with this Mlem, then names it in /etc/mlem/mlem.toml.
            # Mlem boots with its own theme otherwise, so go on.
            mlem theme apply penumbra --no-initramfs \
                || warn 'Mlem did not take the Penumbra theme and keeps its own; see above. Later: sudo mlem theme apply penumbra'
            ;;
    esac
}

# check_splash_initramfs LISTING: the splash made it into the image that lsinitcpio listed.
check_splash_initramfs() {
    case $SPLASH in
        plymouth) grep -q 'penumbra.plymouth' "$1" || die 'Plymouth theme missing from initramfs.' ;;
        mlem)
            grep -q 'usr/lib/mlem/mlemd' "$1" || die 'Mlem is missing from the initramfs.'
            # Without its bundle Mlem starts with its defaults, which still boots.
            grep -q 'usr/lib/mlem/bundle' "$1" \
                || warn "Mlem's settings and theme are missing from the initramfs; after the first boot: sudo mlem apply"
            ;;
    esac
}

install_refind() {
    local repo=$1 root_uuid=$2
    copy_to_esp /usr/share/refind/refind_x64.efi /boot/EFI/refind/refind_x64.efi
    copy_boot_tree "$repo/boot/refind" /boot/EFI/refind/themes/penumbra
    refind_config "$root_uuid" > /boot/EFI/refind/refind.conf
    printf '"Boot with splash" "%s %s initrd=\\initramfs-%s.img"\n' \
        "$(root_args "$root_uuid")" "$(splash_args)" "$KERNEL" > /boot/refind_linux.conf
    # The fallback path works even when firmware rejects/forgets an NVRAM boot entry.
    copy_to_esp /boot/EFI/refind/refind_x64.efi /boot/EFI/BOOT/BOOTX64.EFI
    refind_config "$root_uuid" /EFI/BOOT > /boot/EFI/BOOT/refind.conf
    copy_boot_tree /boot/EFI/refind/themes /boot/EFI/BOOT/themes
}

install_grub() {
    local repo=$1 root_uuid=$2 esp_uuid
    # The firmware entry is made outside the chroot; --removable adds the fallback path.
    grub-install --target=x86_64-efi --efi-directory=/boot --boot-directory=/boot --bootloader-id=grub --no-nvram
    grub-install --target=x86_64-efi --efi-directory=/boot --boot-directory=/boot --removable --no-nvram
    [[ -f /boot/grub/fonts/unicode.pf2 ]] || die 'GRUB did not install its Unicode font, which the theme uses.'
    copy_boot_tree "$repo/boot/grub" /boot/grub/themes/penumbra
    grub_defaults >> /etc/default/grub
    esp_uuid=$(findmnt -nro UUID /boot)
    [[ -n $esp_uuid ]] || die 'Cannot determine the EFI partition UUID.'
    grub_console_entry "$root_uuid" "$esp_uuid" > /etc/grub.d/41_penumbra_console
    chmod 755 /etc/grub.d/41_penumbra_console
    grub-mkconfig -o /boot/grub/grub.cfg
    grep -q 'themes/penumbra/theme.txt' /boot/grub/grub.cfg || die 'The generated GRUB menu does not use the theme.'
    grep -qF -- "$(splash_args)" /boot/grub/grub.cfg || die 'The generated GRUB menu lacks the boot splash arguments.'
}

install_limine() {
    local repo=$1 root_uuid=$2
    copy_to_esp /usr/share/limine/BOOTX64.EFI /boot/EFI/limine/BOOTX64.EFI
    # The fallback path works even when firmware rejects/forgets an NVRAM boot entry. Both
    # copies read /limine/limine.conf, since neither directory has a configuration of its own.
    copy_to_esp /usr/share/limine/BOOTX64.EFI /boot/EFI/BOOT/BOOTX64.EFI
    copy_boot_tree "$repo/boot/limine" /boot/limine/penumbra
    limine_config "$root_uuid" > /boot/limine/limine.conf
    install -d /etc/pacman.d/hooks
    limine_pacman_hook > /etc/pacman.d/hooks/95-penumbra-limine.hook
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

# Snapper on the flat layout: @snapshots is already mounted at /.snapshots, so the config is
# written from snapper's template instead of `create-config`, which would make its own subvolume.
snapper_root_config() {
    sed -E -e 's/^SUBVOLUME=.*/SUBVOLUME="\/"/' -e 's/^FSTYPE=.*/FSTYPE="btrfs"/' \
        -e 's/^NUMBER_LIMIT=.*/NUMBER_LIMIT="20"/' -e 's/^TIMELINE_LIMIT_HOURLY=.*/TIMELINE_LIMIT_HOURLY="5"/' \
        -e 's/^TIMELINE_LIMIT_DAILY=.*/TIMELINE_LIMIT_DAILY="7"/' -e 's/^TIMELINE_LIMIT_WEEKLY=.*/TIMELINE_LIMIT_WEEKLY="2"/' \
        -e 's/^TIMELINE_LIMIT_MONTHLY=.*/TIMELINE_LIMIT_MONTHLY="0"/' -e 's/^TIMELINE_LIMIT_YEARLY=.*/TIMELINE_LIMIT_YEARLY="0"/' \
        "$1"
}

catnipctl_config() {
    cat <<'EOF'
# Written by the Penumbra Arch installer. Reference: /usr/share/doc/catnip/docs/snapshots.md
[[snapshots.group]]
id = "root"
provider = "snapper"
path = "/.snapshots"
attach = "@default"
subvolume = "/@snapshots/{name}/snapshot"
EOF
}

configure_snapshots() {
    [[ $SNAPSHOTS == yes ]] || return 0
    PHASE='configuring snapshots'
    local template=/usr/share/snapper/config-templates/default
    pacman -S --needed --noconfirm snapper
    [[ -f $template ]] || die "snapper's configuration template is missing: $template"
    install -d -m 755 /etc/snapper/configs
    snapper_root_config "$template" > /etc/snapper/configs/root
    chmod 640 /etc/snapper/configs/root
    grep -qx 'SUBVOLUME="/"' /etc/snapper/configs/root || die 'Could not write the snapper configuration.'
    if [[ -f /etc/conf.d/snapper ]] && grep -q '^SNAPPER_CONFIGS=' /etc/conf.d/snapper; then
        sed -i 's/^SNAPPER_CONFIGS=.*/SNAPPER_CONFIGS="root"/' /etc/conf.d/snapper
    else
        install -d /etc/conf.d
        printf 'SNAPPER_CONFIGS="root"\n' >> /etc/conf.d/snapper
    fi
    chmod 750 /.snapshots
    systemctl enable snapper-timeline.timer snapper-cleanup.timer
    if [[ $BOOTLOADER == catnip ]]; then
        install -d /etc/catnip
        catnipctl_config > /etc/catnip/catnipctl.toml
        systemctl enable catnip-snapshots-sync.path || true
    fi
    # Last, so the installation's own transactions do not each leave a pre/post pair.
    pacman -S --needed --noconfirm snap-pac
    snapper --no-dbus -c root create --description 'Penumbra installation' \
        || warn 'Could not take the first snapshot; snapper takes them from the next boot.'
    if [[ $BOOTLOADER == catnip ]]; then
        catnipctl snapshots sync || warn 'catnipctl could not list the snapshots yet; it does after the next pacman transaction.'
    fi
}

main() {
    PENUMBRA_REF=$RELEASE_TAG PAWTH_REF=$PAWTH_RELEASE_TAG CATNIP_REF=$CATNIP_RELEASE_TAG MRRP_REF=$MRRP_RELEASE_TAG
    MLEM_REF=$MLEM_RELEASE_TAG
    SELF=$(readlink -f -- "${BASH_SOURCE[0]}")
    while (( $# )); do
        case $1 in
            -h|--help) usage; return ;;
            --penumbra-ref) PENUMBRA_REF=${2:?Missing branch/tag}; shift ;;
            --pawth-ref) PAWTH_REF=${2:?Missing branch/tag/commit}; shift ;;
            --catnip-ref) CATNIP_REF=${2:?Missing branch/tag}; shift ;;
            --mrrp-ref) MRRP_REF=${2:?Missing branch/tag}; shift ;;
            --mlem-ref) MLEM_REF=${2:?Missing branch/tag}; shift ;;
            --inside-chroot) configure_target; return ;;
            # Read-only checks for the interface; the final ones run again below.
            --check-disk) DISK=$(readlink -f -- "${2:?Missing disk}"); validate_disk; return ;;
            --check-packages) shift; check_repo_packages "$@"; return ;;
            --check-mrrp-theme) check_mrrp_theme "${2:?Missing Penumbra branch/tag}"; return ;;
            --check-mlem-theme) check_mlem_theme "${2:?Missing Penumbra branch/tag}"; return ;;
            *) die "Unknown option: $1" ;;
        esac
        shift
    done
    [[ $EUID == 0 ]] || die 'Run as root from the Arch ISO.'
    [[ -t 0 && -t 1 ]] || die 'An interactive terminal is required.'
    [[ $(uname -m) == x86_64 && -d /run/archiso ]] || die 'Boot the x86_64 Arch ISO first.'
    [[ -d /sys/firmware/efi && $(cat /sys/firmware/efi/fw_platform_size) == 64 ]] \
        || die 'Boot the ISO in 64-bit UEFI mode; every boot loader offered here requires UEFI.'
    require_tools curl git less iwctl timedatectl pacstrap arch-chroot genfstab sfdisk wipefs \
        partprobe udevadm mkfs.fat mkfs.ext4 mkswap swapon swapoff lsblk findmnt blockdev \
        losetup loadkeys localectl efibootmgr python3 lspci pacman
    local secureboot
    for secureboot in /sys/firmware/efi/efivars/SecureBoot-*; do
        [[ -f $secureboot ]] || continue
        [[ $(od -An -j4 -N1 -tu1 "$secureboot" | tr -d ' ') == 0 ]] \
            || die 'Disable Secure Boot in firmware first; this installer does not sign boot binaries.'
    done
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    WORK=$(mktemp -d /tmp/penumbra-arch.XXXXXXXX)
    chmod 755 "$WORK"
    detect_graphics
    run_tui
    load_settings "$WORK/settings"
    validate_settings
    online || die 'The internet connection was lost. No disk has been erased.'
    PHASE='package preflight'
    say 'Looking up every package in the Arch repositories'
    planned_packages
    check_repo_packages "${PLANNED_PACKAGES[@]}" \
        || die 'Change the package selection and run penumbra-install again. No disk has been erased.'
    fetch_sources
    partition_disk
    install_base
    register_boot_entry
    sync
    if (( SWAP_ACTIVE )); then
        swapoff "$SWAP_PART"
        SWAP_ACTIVE=0
    fi
    umount -R "$TARGET"
    MOUNTED=0
    say 'Installation complete. Remove the ISO/USB and reboot when ready.'
    echo 'Log in to Penumbra with your new account. Reconnect Wi-Fi in the desktop if needed.'
    echo 'The installer does not copy live-ISO Wi-Fi credentials. Source checkout: ~/Penumbra.'
    if [[ $SNAPSHOTS == yes ]]; then echo 'Snapper keeps snapshots of / in /.snapshots: sudo snapper list'; fi
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
