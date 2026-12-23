# Boot themes

Run the boot prompts alone, without reinstalling the desktop:

```bash
./install.sh --boot-only
```

The normal installer and `--system-only` also offer these prompts. `--user-only` never touches boot files. All boot questions default to **No**, and noninteractive runs skip them.

## Bootloader and Plymouth setup

1. Look for [Catnip](https://github.com/TLia1/Catnip) on UEFI: firmware `LoaderInfo` must name Catnip, exactly one `EFI/catnip/catnipx64.efi` must be on the mounted FAT boot volumes, and you confirm that it reads the `catnip.toml` beside it. A confirmed Catnip boot skips the Limine, rEFInd and GRUB checks. If Catnip is on the ESP but another loader started this boot (for example right after `catnipctl install --bootnext`, before rebooting), you are asked whether to theme it anyway; `splash` is then left to the loader that did boot.
2. Ask whether to apply the Catnip theme. Copy `boot/catnip/` to `EFI/catnip/themes/penumbra/` and set `theme = "penumbra"` in the `[display]` table of `catnip.toml`, creating the table or the file if needed. Every other key stays as it was, which is checked by parsing the file before and after; `display` written as dotted keys or an inline table needs that one line set manually. Reapplying changes nothing. Preview it first with `catnip-preview boot/catnip` from a Catnip checkout.
3. Look for Limine 12 or newer: on UEFI, firmware `LoaderInfo` must name Limine; on BIOS, `limine-bios.sys` gives the deployed version. Exactly one `limine.conf` must exist on the mounted FAT boot volumes (`/boot`, `/efi`, `/boot/efi`), in the places Limine searches, including beside its EFI executable (for example, `/boot/EFI/arch-limine/limine.conf`), and you confirm that Limine reads it. A confirmed Limine boot skips the rEFInd and GRUB checks.
4. Ask whether to apply the Limine theme. Put a managed appearance block at the top of `limine.conf` and copy the wallpaper next to it (`penumbra/background.png`). Entries, timeout, default entry and every other line stay as they were; your own copies of the options the block sets are commented out with a `#penumbra-off#` prefix, because Limine reads the first copy of an option and picks a random wallpaper when several are given. Reapplying replaces only that block.
5. If Catnip and Limine were not detected, look for rEFInd on UEFI (`BootCurrent` or `PreviousBoot` identifying rEFInd, with a single `refind.conf` on the mounted boot volumes) and ask you to confirm its configuration path. If confirmed, ask whether to apply the rEFInd theme (`themes/penumbra/theme.conf`), preserving existing entries, timeout and scanning settings. A confirmed rEFInd boot skips the GRUB check.
6. Check GRUB tools and existing configuration. On UEFI, verify that the current firmware entry names GRUB. For a generic disk/fallback entry, accept firmware `LoaderInfo` identifying GRUB and ask you to confirm that it uses `/boot/grub/grub.cfg`. On legacy BIOS, check installed GRUB core/configuration and ask you to confirm GRUB is actually used; files alone cannot prove which bootloader ran.
7. Ask whether to apply the GRUB theme. Preserve the existing `grub.cfg` byte-for-byte and append a managed graphics block, using filesystem-relative asset paths. Reapplying replaces only that final block. This avoids losing UKI entries that `grub-mkconfig` cannot rediscover.
8. Before the steps above, `install.sh` looks for [Mlem](#mlem). With Mlem installed, Plymouth is never installed or offered, and step 9 is replaced by Mlem's. Otherwise it checks whether Plymouth is installed. If missing, it asks whether to install it with the distribution's package manager and its normal interactive prompts (`pacman -S --needed plymouth` on Arch).
9. Ask separately whether to apply the Plymouth theme. This adds `splash` to existing GRUB arguments, to `/boot/refind_linux.conf`, to each Linux entry's `cmdline` in `limine.conf`, or, for Catnip, to the `options` of each `[[entry]]` in `catnip.toml` that boots a kernel or UKI and of each Boot Loader Specification entry in `loader/entries/` (sub-entries inheriting their parent's options, and `systemd.unit=` rescue entries, are left alone), inserts `plymouth` after `udev` or `systemd` while retaining keyboard/encryption hooks, and rebuilds supported initramfs images. For supported UKIs, rebuild the EFI image instead, preserving its existing arguments and GRUB chainload, rEFInd or Limine entries. The installer backs up `/etc/kernel/cmdline`, appends `splash` if missing, and verifies that the rebuilt UKI embeds exactly those arguments. Explicit Plymouth-disable arguments require manual review.

No GRUB, Limine, rEFInd or Catnip installation, partition changes, EFI entry writes, boot-sector writes or automatic reboot are performed. Menu timeout, default entry and recovery settings remain yours. A hidden menu remains hidden. Plymouth uses its built-in `two-step` renderer, including native disk-unlock/password dialogs; Escape can show boot details. Its labels use Inter, which Arch's hook copies into the initramfs, and the keyboard layout name comes from Plymouth's own packaged image, whose layout table is compiled into Plymouth. The Limine wallpaper is centred on a matching backdrop rather than stretched, so the planet stays round on any screen; smaller screens see its centre. The assets are original Penumbra artwork, built with `python tools/build-boot-assets.py` (Pillow, `rsvg-convert` and the Inter font required only for rebuilding artwork).

The Catnip theme puts the OS icons in a glass dock at the centre of the screen, with the selected entry's title, then firmware setup, reboot and shut down, beneath it. It has icons for Arch (also used for CachyOS), EndeavourOS, Manjaro, Debian, Fedora, Ubuntu, NixOS and Windows, Tux for any other Linux, and a box for other EFI programs. To restyle it without editing the installed copy, add `[theme_overrides]` to `catnip.toml`: for example `palette.accent = "#f5c2e7"` recolours the selection and the countdown, and `palette.glass = "#00000080"` the dock and the tools capsule. Catnip's [theme guide](https://github.com/TLia1/Catnip/blob/main/docs/themes.md) lists every key.

## Supported layouts

Automatic integration supports conventional Arch GRUB, Limine, rEFInd or Catnip + mkinitcpio presets with existing `/boot/initramfs-*.img` and `/boot/vmlinuz-*` files. It also supports existing unsigned PE32+ UKIs in `/boot/EFI/Linux/*.efi` with Secure Boot disabled, a matching `/etc/kernel/cmdline`, and optional `--splash` bitmap / `-S autodetect` preset arguments. Disabled fallback preset assignments are allowed. UKI validation requires `objcopy` (binutils). It deliberately stops for unverified bootloaders, unconfirmed custom EFI chains, signed UKIs, custom UKI/signing settings, mixed UKI/initramfs outputs, dracut, custom preset options/config paths, mkinitcpio post hooks and configuration drop-ins that set more than `MODULES`, `BINARIES` or `FILES`, legacy Plymouth hooks, dynamic shell values and symlinked managed files. Limine setups whose entries are generated by limine-entry-tool (limine-mkinitcpio-hook, limine-snapper-sync) get the theme, but `splash` belongs in `KERNEL_CMDLINE` in `/etc/default/limine`; the installer stops and says so if it is missing. Limine command lines built from macros, several candidate `limine.conf` files and Limine releases before 12 also stop. These layouts need manual integration using the included `boot/grub/`, `boot/limine/`, `boot/refind/`, `boot/catnip/` and `boot/plymouth/` assets. A `catnip.toml` that does not parse, multi-line or escaped `options` strings, and a Catnip with no Linux entry in `catnip.toml` or `loader/entries/` also stop. Installing the Plymouth package alone does not enable its splash. Existing package-manager hooks remain under pacman's control.

## Restore a boot backup

Boot changes have separate backups in `/var/lib/penumbra/boot-backups/`. Before replacement, the themed GRUB configuration must pass `grub-script-check`; its existing menu and discovery commands are retained. For conventional initramfs Plymouth integration only, menu regeneration must also contain a Linux or chainloader entry and preserve kernel/initrd/chainloader command lines apart from `splash`. Kernel updates not yet reflected in the current GRUB menu will therefore cause a safe refusal; reconcile those independently first. Initramfs images and UKIs are built to temporary files and checked for Plymouth/theme contents before replacing existing images. UKIs also have their embedded command line checked against the intended command line (the original plus `splash` if missing). Errors or handled interruptions restore the transaction's saved files; power loss cannot be made transactional across multiple boot files.

To undo a boot transaction, use the exact directory printed by the installer:

```bash
sudo python3 tools/install-boot.py --restore /var/lib/penumbra/boot-backups/EXACT-DIRECTORY
```

Restore newest first if undoing Plymouth or Mlem and a boot-menu theme. This restores saved configuration, theme files and initramfs images without regeneration; newly installed packages stay installed. Only restore backups matching your current kernels—do not restore an old initramfs after upgrading its kernel. Backups can also be recovered from Arch installation media after mounting the installed system. Keep the backups until you have verified a reboot.

Validation: `python -m unittest discover -s tests -v` exercises configuration preservation, opt-in behavior, unsupported layouts, staged builds and rollback using isolated temporary files. These tests do not modify the running machine's boot files. Live firmware/boot appearance still needs a reboot test on the target machine.

Format references: [GNU GRUB theme manual](https://www.gnu.org/software/grub/manual/grub/html_node/Theme-file-format.html), [Limine configuration](https://github.com/limine-bootloader/limine/blob/trunk/CONFIG.md) (also `/usr/share/doc/limine/CONFIG.md`), [Arch Plymouth guidance](https://wiki.archlinux.org/title/Plymouth), [Plymouth's two-step plugin](https://gitlab.freedesktop.org/plymouth/plymouth/-/blob/main/src/plugins/splash/two-step/plugin.c), and the installed Arch Plymouth package's `two-step` themes and mkinitcpio hook.

## Mlem

[Mlem](https://github.com/TLia1/mlem) is a boot splash drawn with Slint that takes Plymouth's place: its package provides and conflicts with `plymouth`. `install.sh` finds it by the `mlem` command and `/usr/lib/mlem/mlemd`, and then asks whether to apply Penumbra to Mlem instead of offering Plymouth. Applying it:

- copies `boot/mlem/` to `/etc/mlem/themes/penumbra/` and runs `mlem theme apply penumbra --no-initramfs`, which checks that the theme compiles with the installed Mlem, then names it in `/etc/mlem/mlem.toml`;
- puts the `mlem` hook right after `systemd` in `HOOKS`, where `plymouth` was. Mlem needs the systemd hook, so a `udev`-based configuration stops with an explanation;
- when `catnip.toml` uses the Penumbra theme and sets no `display.handoff`, sets `display.handoff = "image"` (Catnip 1.1.0 and later), so Catnip leaves its planet on the screen. This comes first: `mlem bundle` copies that picture into the initramfs;
- rebuilds the initramfs images or UKIs to temporary files, checks that they contain Mlem and its bundle, and only then replaces them, with the same backups and rollback as Plymouth.

The kernel command line needs `quiet`; `splash` is not needed. `mlem.enable=0` boots without the splash. Without a mkinitcpio `mlem` hook (dracut, or another distribution), copy `boot/mlem` to `/etc/mlem/themes/penumbra` and run `sudo mlem theme apply penumbra`.

The theme follows Catnip's and leads into Mrrp's. After Catnip, Mlem's first frame is the boot menu's last, pixel for pixel. Then a moonlet comes out from behind the planet and orbits it while the system starts. Progress, such as an update or a disk check, fills the near side of the ring. A passphrase prompt raises the planet above a card. Each key lights the ring, and a wrong passphrase shakes the card and tints it rose. Shutting down, restarting and updating are named under the planet, and a read-only snapshot boot is labelled. After another boot loader, or the firmware's logo, the planet fades in over the backdrop instead. Mrrp 1.1.0 and later holds Mlem's last frame and fades the login screen in over it. In `/etc/mlem/mlem.toml`, `[theme_options]` can set `accent`, `backdrop`, `show-wordmark = false` and `motion = false`, which stills the moonlet and the card's shake.

Preview it with `mlem-preview boot/mlem --moment prompt` (from `mlem-preview-git`); `--bridge FILE` starts it from a screenshot of Catnip's handoff (`catnip-preview boot/catnip --handoff image --screenshot FILE`). Rebuild its pictures and Catnip's handoff picture together with `python3 tools/build-mlem-theme.py` (Pillow and `rsvg-convert`): they have to line up.

## Generic EFI disk entries and UKIs

If `--boot-only` previously printed `Active EFI entry is not clearly GRUB`, the
installer skipped both themes. This can happen when firmware boots GRUB through
its fallback path and labels the entry “Solid State Disk”. It does not indicate
an artwork or graphics-driver failure. The updated detection uses GRUB's
firmware identity as additional evidence and still asks you to confirm its
configuration path before applying anything.

A machine booting `/EFI/Linux/arch-linux.efi` also needs the Plymouth theme in
that UKI's embedded initramfs. Rebuilding a separate `initramfs-linux.img` will
not update that splash. The installer now handles the supported unsigned UKI
layout described above. These changes are tested with isolated fixtures; a
successful real installation and reboot are still needed to verify appearance.

References: [GRUB theme selection](https://www.gnu.org/software/grub/manual/grub/html_node/Simple-configuration.html)
and [systemd UKI resources](https://www.freedesktop.org/software/systemd/man/devel/systemd-stub.html).

## A logo appears around the Plymouth animation

The mkinitcpio preset option `--splash /usr/share/systemd/bootctl/splash-arch.bmp`
adds a separate static Arch logo to the UKI, displayed by systemd-stub before
Plymouth runs. It is independent of the selected Plymouth theme. Applying
Penumbra now removes this stock bitmap option from the UKI build and backs up
and updates its preset so kernel updates do not reintroduce it. Custom bitmap
paths are preserved. Rollback restores the preset alongside the original UKI.
Penumbra also explicitly disables Plymouth's firmware-background mode.

The machine's initial manufacturer/firmware logo can still appear before the
OS boots. These changes do not control that firmware screen. A logo that
reappears after Penumbra may need separate graphics-handoff investigation.
