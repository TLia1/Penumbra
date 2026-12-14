# Penumbra on Arch Linux and the distributions built on it (EndeavourOS, CachyOS, Manjaro...).
# install.sh sources this file; EXTENDING.md lists what a distribution's file must define.

DISTRO_NAME='Arch Linux'
# The bar's launcher button: a JetBrainsMono Nerd Font glyph (nf-md-arch).
DISTRO_GLYPH='󰣇'
# What fish's `update` abbreviation runs.
DISTRO_UPDATE_COMMAND='sudo pacman -Syu'

PACKAGES=(
    # Desktop. Not the login screen: install.sh sets up SDDM or Mrrp, whichever you installed.
    mangowm wlr-randr quickshell awww swaylock swayidle wlsunset rofi
    xdg-desktop-portal-wlr xdg-desktop-portal-gtk
    # Terminal and editor
    kitty fish starship fastfetch btop git ripgrep
    # Applications
    pavucontrol blueman network-manager-applet xdg-utils firefox gtk3 # gtk-launch reopens saved workspace apps
    # Themes and fonts
    breeze breeze-cursors breeze-icons breeze-gtk papirus-icon-theme
    qt6ct ttf-jetbrains-mono-nerd inter-font
    # Hardware and services
    networkmanager bluez bluez-utils pipewire-pulse wireplumber brightnessctl playerctl cava
    # Drives, phones (Android, iPhone) and cameras in the file manager, mounted when plugged in
    gvfs gvfs-mtp gvfs-afc gvfs-gphoto2 udisks2 python-gobject
    # Notification sounds (Settings → Notifications)
    sound-theme-freedesktop
    # Passwords apps save, unlocked when you sign in
    gnome-keyring seahorse
    # Screenshots, screen recording, clipboard, color picker, emoji and symbols
    grim slurp satty wf-recorder cliphist wl-clipboard wtype unicode-emoji noto-fonts-emoji
    # Your own GIF and video wallpapers: the shell plays them, ffmpeg takes their first frame
    qt6-multimedia qt6-multimedia-ffmpeg ffmpeg
    # Video and audio downloads (the Downloads panel, Super+D)
    yt-dlp
    # Casting the screen to a TV: Chromecast and Google TV (DLNA TVs need nothing more)
    python-pychromecast
    # Used by the helper scripts and build tools
    pacman-contrib flatpak libnotify librsvg python-pillow xorg-xcursorgen
)
# The source bundle includes the editor. Packaged users select it separately.
if [[ -d ${ROOT:-.}/config/nvim ]]; then
    PACKAGES+=(neovim fd unzip nodejs npm tree-sitter-cli gcc)
fi
# Previous desktop components, offered for removal after their replacements are installed.
LEGACY_PACKAGES=(waybar mako swaybg
    xdg-desktop-portal-hyprland hypridle hyprlock hyprsunset hyprpicker hyprland
)
# The boot splash, offered by ./install.sh --boot-only.
PLYMOUTH_PACKAGES=(plymouth)

# pkg_install PACKAGE...: install what is missing. Uses the currently synced repositories; never
# refresh the database alone. pacman asks about conflicts and replacements itself, unless nobody is
# there to answer.
pkg_install() {
    local confirm=()
    interactive || confirm=(--noconfirm)
    pacman -S --needed "${confirm[@]}" "$@"
}

# pkg_installed PACKAGE... → the ones that are installed, one per line.
pkg_installed() { pacman -Qq "$@" 2>/dev/null || true; }

# pkg_versions PACKAGE... → "name version" per line, kept in the backup before removing them.
pkg_versions() { pacman -Q "$@"; }

# pkg_remove PACKAGE...: remove them without asking (the installer already asked). -s also drops
# their now-unneeded dependencies, never explicitly installed packages.
pkg_remove() { pacman -Rns --noconfirm "$@"; }

# Power profiles (Power saver, Balanced, Performance) for the control center, unless a power
# manager that conflicts with power-profiles-daemon is installed: pacman would stop the whole
# install to ask about it.
if [[ -z $(pkg_installed tlp auto-cpufreq tuned-ppd system76-power) ]]; then
    PACKAGES+=(power-profiles-daemon)
    SERVICES=(bluetooth NetworkManager power-profiles-daemon)
fi
