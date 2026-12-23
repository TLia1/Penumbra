# Penumbra project file guide

This guide describes the repository as it exists in the checkout. The tracked inventory contains 1,242 files before adding this guide. Most are source code, desktop configuration, generated colour files, or artwork. To keep the guide usable, repeated files are documented as exact filename families: the shared explanation applies to every listed size, frame, or alias in that family.

Penumbra is a Wayland desktop bundle for Arch Linux and derivatives. MangoWM manages windows, Quickshell provides the desktop shell, and the installer deploys settings, helper commands, artwork, and optional themes for other applications. See [README.md](../README.md) for setup and [EXTENDING.md](../EXTENDING.md) for how the parts fit together.

## Repository map

| Path | Purpose |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions workflow: installs the Arch test toolchain, runs Python and Node tests, runs ShellCheck, builds packages, checks installer compatibility and release pins, and publishes packages for version tags. |
| `.gitignore` | Excludes Python bytecode caches and local `dist/arch` package build output. |
| `README.md` | Project introduction, installation paths, first-login shortcuts, preview links, and guide index. |
| `VERSION` | Current source release version (`1.1.1` in this checkout); package and ISO builders use it for release tagging. |
| `install.sh` | Main source installer and uninstaller. Detects or accepts a distribution, installs packages, applies user and system files, substitutes settings placeholders, backs up changes, offers optional boot integration, and supports preview/partial-install modes. |
| `EXTENDING.md` | Developer guide for distribution ports, installer settings, Quickshell features, palette changes, generated files, and pre-commit workflow. |

## User and developer guides

| File | What it explains |
|---|---|
| `docs/archiso.md` | The Arch ISO installer and its interface, disk layouts, boot loaders, snapshots, ISO build steps, resulting services, and scope limits. |
| `docs/appearance.md` | Curated and custom palettes, wallpapers, app colours, cursor themes, and appearance commands. |
| `docs/boot-themes.md` | Optional GRUB, Limine, rEFInd, Catnip, Plymouth, and Mlem integration, supported system layouts, and backup recovery. |
| `docs/desktop.md` | Desktop shortcuts and how to use shell panels, displays, workspaces, capture, casting, and system controls. |
| `docs/installation.md` | Installer options and settings, personal override files, backup contents, rollback, and uninstall. |
| `docs/maintenance.md` | Routine maintenance commands, generated-file rebuilds, tests, logs, IPC, and preview tools. |
| `docs/neovim.md` | Neovim installation, plugins, workflow, shortcuts, and language-server setup. |
| `docs/releases.md` | Arch package contents, checksums, install/upgrade steps, and package ownership. |
| `docs/project-files.md` | This repository-wide file and asset guide. |

## Installer and command-line programs

### Installer and build tools

| File | What it does |
|---|---|
| `tools/build-arch-packages.sh` | Builds the four Arch packages from the current source checkout, including local changes. |
| `tools/build-boot-assets.py` | Renders the source boot artwork into GRUB, Limine, rEFInd, Catnip, and Plymouth assets. |
| `tools/build-cursors.py` | Turns the authored cursor SVGs into the installed Xcursor theme and its standard cursor names. |
| `tools/build-mlem-theme.py` | Draws the planet that Catnip leaves on the screen (`boot/catnip/handoff.png`, `handoff@2x.png`) and Mlem's matching pictures in `boot/mlem/`: the planet, the wordmark and the lock. They line up, so rebuild them together. |
| `tools/build-mrrp-theme.py` | Draws the three aligned pictures of the Mrrp login screen: the lake and sky, the corona, and the bright edge of the moon. |
| `tools/build-palette.py` | Renders `palette/palette.toml` into the checked-in colour files and app themes. |
| `tools/build-shaders.py` | Compiles the GLSL fragment shader sources into Qt `.qsb` shader binaries used by Quickshell. |
| `tools/build-wallpapers.py` | Converts wallpaper SVGs to PNGs and generates the transparent scene layers and placement data used for animated wallpapers; name wallpapers to rebuild only those. |
| `tools/draw-umbra.py` | Generates `assets/wallpaper-umbra.svg` (ridges, trees and ripples from seeded noise); edit it rather than the SVG. |
| `tools/install-boot.py` | Applies and restores optional boot themes through guarded, backed-up transactions; it does not install bootloaders or write boot sectors. |
| `tools/install-neovim.sh` | Installs only the Neovim configuration and backs up any configuration it replaces. |
| `tools/landscape.py` | Seeded noise, ridges, trees and stars shared by `draw-umbra.py` and `build-mrrp-theme.py`. |
| `tools/penumbra-install.sh` | Fresh-install script for a UEFI-booted Arch ISO. It validates the settings chosen in `penumbra-install-tui.py`, partitions and formats the selected disk after a typed confirmation, installs Arch, the chosen boot loader and Penumbra, and is tested separately from the normal desktop installer. |
| `tools/penumbra-install-tui.py` | Full-screen curses interface for `penumbra-install.sh`: disk, filesystem, boot loader, drivers, account, login screen, file manager, additional packages and source revisions. It only writes a settings file; `--demo` previews it with invented disks. |
| `tools/preview-polish.py` | Captures selected Quickshell components with deterministic sample data for visual review. |
| `tools/preview-widgets.py` | Runs the QML preview harness for shell widgets using offline sample services/data. |
| `tools/render-install.py` | Renders the stock files with the selected palette before the installer compares them with destination files. |

### `bin/penumbra-*` helpers

These executable scripts are installed into `~/.local/bin`. Quickshell calls them for tasks that should work independently of the shell process, and some provide fallback menus when the shell is unavailable.

| File | What it does |
|---|---|
| `bin/penumbra-automount` | Mounts USB drives, memory cards, phones and cameras when plugged in and offers to open them. |
| `bin/penumbra-calendar` | Reads local iCalendar (`.ics`) files and returns events for the shell calendar. |
| `bin/penumbra-cast` | Discovers and casts to Chromecast, Google TV, and DLNA devices; stores cast state outside the shell process. |
| `bin/penumbra-clipboard` | Shows cliphist clipboard history in a Rofi fallback menu. |
| `bin/penumbra-corners` | Switches rounded/sharp corner styling across the shell, MangoWM, Rofi, and Satty. |
| `bin/penumbra-displays` | Lists MangoWM outputs and applies a display layout only after its trial is accepted. |
| `bin/penumbra-download` | Downloads video or audio with yt-dlp; jobs continue after the panel or shell closes. |
| `bin/penumbra-exit` | Requests windows to close cleanly, then logs out, restarts, or shuts down. |
| `bin/penumbra-files` | Opens a folder with the selected file manager and can check that selection before login. |
| `bin/penumbra-gpus` | Collects GPU readings for the shell's system monitor. |
| `bin/penumbra-idle` | Handles swayidle actions such as dimming, locking, screen-off, restoring brightness, and suspend. |
| `bin/penumbra-ipc` | Calls a Quickshell IPC target/function and prints its result. |
| `bin/penumbra-launcher` | Rofi-based launcher fallback when the Quickshell launcher is not running. |
| `bin/penumbra-online` | Makes bounded, cached JSON requests for weather/news/other shell features without third-party Python packages. |
| `bin/penumbra-osd` | Adjusts desktop controls and replaces the current Penumbra on-screen display. |
| `bin/penumbra-packages` | Lists installed software and routes interactive package-management actions safely. |
| `bin/penumbra-picker` | Runs the screen colour picker and copies the chosen hexadecimal colour. |
| `bin/penumbra-power` | Rofi fallback for the session menu when the shell is unavailable. |
| `bin/penumbra-record` | Starts, pauses, and stops wf-recorder captures and keeps recording state outside Quickshell. |
| `bin/penumbra-session` | Starts the desktop components from MangoWM and can restart the shell. |
| `bin/penumbra-settings` | Validates, saves, and applies installer-owned settings in `~/.config/penumbra/settings.conf`. |
| `bin/penumbra-shot` | Captures screenshots, copies them, and optionally opens them in Satty for annotation. |
| `bin/penumbra-showcase` | Creates an isolated four-terminal showcase, captures it, and restores focus afterward. |
| `bin/penumbra-terminal` | Launches a command in the terminal selected in Penumbra settings. |
| `bin/penumbra-theme` | Selects light/dark mode, accent, or palette and renders/reloads colours across installed apps. |
| `bin/penumbra-updates` | Checks update sources for the bar and opens an interactive update session. |
| `bin/penumbra-wallpaper` | Switches to built-in or user wallpapers with transitions; supports still images, GIFs, and videos. |
| `bin/penumbra-workspaces` | Saves and reopens named workspace sets, including MangoWM tags/layouts and their applications. |

## Application theme bundle

`apps/` contains rendered, default-dark copies of optional themes. `install.sh` copies an app's files only when that application is installed, then enables the theme using app-specific settings. The matching source templates are in `palette/templates/apps/`.

| File or group | What it does |
|---|---|
| `apps/bat/config/bat/themes/Penumbra.tmTheme` | Syntax highlighting theme for bat (and the bat previews used by other tools). |
| `apps/btop/config/btop/themes/penumbra.theme` | btop terminal monitor colour theme. |
| `apps/cava/config/cava/themes/penumbra` | Cava audio visualizer gradient. |
| `apps/delta/config/git/penumbra-delta.gitconfig` | Git-delta colour definitions and dark/light mode value. |
| `apps/firefox/chrome/penumbra.css` | Firefox browser chrome and user-interface colour rules. |
| `apps/firefox/chrome/penumbra-content.css` | Firefox web-content colour adjustments used by the browser theme. |
| `apps/lazygit/config/lazygit/penumbra.yml` | lazygit interface colours. |
| `apps/pawth/config/pawth/penumbra.css` | Pawth file manager's Penumbra interface colours. |
| `apps/mpv/config/mpv/penumbra.conf` | mpv profile and interface colours. |
| `apps/spicetify/config/spicetify/Themes/Penumbra/color.ini` | Spotify/Spicetify theme palette values. |
| `apps/spicetify/config/spicetify/Themes/Penumbra/user.css` | Spotify/Spicetify theme layout and CSS. |
| `apps/vesktop/config/vesktop/themes/penumbra.theme.css` | Vesktop/Discord client theme CSS. |
| `apps/vscode/vsix/[Content_Types].xml` | Content-type declarations required by the VS Code extension archive format. |
| `apps/vscode/vsix/extension.vsixmanifest` | VSIX package manifest describing the Penumbra extension payload. |
| `apps/vscode/vsix/extension/package.json` | VS Code extension metadata and contribution declarations. |
| `apps/vscode/vsix/extension/themes/penumbra-color-theme.json` | Dark VS Code, Code OSS, and VSCodium editor theme. |
| `apps/vscode/vsix/extension/themes/penumbra-light-color-theme.json` | Light editor theme variant. |
| `apps/yazi/config/yazi/flavors/penumbra.yazi/flavor.toml` | Yazi file manager flavour, including file-type and preview colours. |
| `apps/zathura/config/zathura/penumbra-colors` | Zathura document viewer colour settings. |

## Palette source and generated templates

`palette/palette.toml` is the canonical dark and light palette, with corresponding semantic colour keys. `share/penumbra/palette.py` implements colour conversion, palette generation, contrast safeguards, accent harmonization, and wallpaper accent extraction. `tools/build-palette.py` fills `{{...}}` tokens in the templates below. Edit the palette and template, then rebuild; generated destinations are copies and are also recoloured at runtime by `penumbra-theme`.

### App colour templates

Each file under `palette/templates/apps/` generates the same relative app file described in the [application theme table](#application-theme-bundle):

| Template paths | Generated purpose |
|---|---|
| `palette/templates/apps/bat/config/bat/themes/Penumbra.tmTheme` | bat syntax colours. |
| `palette/templates/apps/btop/config/btop/themes/penumbra.theme` | btop palette. |
| `palette/templates/apps/cava/config/cava/themes/penumbra` | Cava gradient. |
| `palette/templates/apps/delta/config/git/penumbra-delta.gitconfig` | delta palette and mode. |
| `palette/templates/apps/firefox/chrome/penumbra.css` and `penumbra-content.css` | Firefox chrome and content CSS. |
| `palette/templates/apps/lazygit/config/lazygit/penumbra.yml` | lazygit colours. |
| `palette/templates/apps/pawth/config/pawth/penumbra.css` | Pawth colours. |
| `palette/templates/apps/mpv/config/mpv/penumbra.conf` | mpv theme profile. |
| `palette/templates/apps/spicetify/config/spicetify/Themes/Penumbra/color.ini` and `user.css` | Spicetify values and CSS. |
| `palette/templates/apps/vesktop/config/vesktop/themes/penumbra.theme.css` | Vesktop CSS. |
| `palette/templates/apps/vscode/vsix/extension/themes/penumbra-color-theme.json` and `penumbra-light-color-theme.json` | Dark and light VS Code themes. |
| `palette/templates/apps/yazi/config/yazi/flavors/penumbra.yazi/flavor.toml` | Yazi flavour. |
| `palette/templates/apps/zathura/config/zathura/penumbra-colors` | Zathura colours. |

### Desktop colour templates

These templates write into `config/`, `share/`, or the SDDM and Mrrp themes at the matching relative destination. Their rendered counterparts provide the role shown below.

| Template | Generated file's role |
|---|---|
| `palette/templates/config/fastfetch/config.jsonc` | Fastfetch display colours and logo/layout values. |
| `palette/templates/config/fish/conf.d/penumbra-colors.fish` | Fish prompt and terminal ANSI colours, while preserving user overrides. |
| `palette/templates/config/gtk-3.0/gtk.css` and `palette/templates/config/gtk-4.0/gtk.css` | GTK 3 and GTK 4 widget styling. |
| `palette/templates/config/kdeglobals` | KDE palette and widget appearance values. |
| `palette/templates/config/kitty/penumbra-colors.conf` | Kitty terminal colour declarations included by `kitty.conf`. |
| `palette/templates/config/mango/colors.conf` | MangoWM active/inactive border and highlight colours. |
| `palette/templates/config/nvim/lua/penumbra/palette.lua` | Palette table imported by the Neovim colour scheme. |
| `palette/templates/config/qt6ct/colors/Penumbra.conf` | Qt 6 colour scheme. |
| `palette/templates/config/quickshell/penumbra/palette.js` | Generated palette consumed by Quickshell `Theme.qml`. |
| `palette/templates/config/rofi/colors.rasi` | Rofi palette. |
| `palette/templates/config/satty/config.toml` | Satty annotation tool palette. |
| `palette/templates/config/starship.toml` | Starship prompt colours. |
| `palette/templates/config/swaylock/config` | Fallback swaylock screen colours. |
| `palette/templates/share/color-schemes/Penumbra.colors` | Desktop-wide KDE colour scheme file. |
| `palette/templates/share/gtksourceview-5/styles/penumbra.xml` and `penumbra-light.xml` | Dark and light syntax highlighting for GtkSourceView editors. |
| `palette/templates/system/etc/mrrp/themes/penumbra/palette.slint` | Palette read by the Mrrp login screen. |
| `palette/templates/system/usr/share/sddm/themes/penumbra/palette.js` | Palette read by the SDDM greeter QML. |

## Configuration files

The files in `config/` are copied into the user's XDG configuration tree. Files with colours generated from templates are identified in the [palette template section](#desktop-colour-templates).

| Path | What it configures |
|---|---|
| `config/environment.d/60-penumbra.conf` | Session-wide environment variables for the Wayland desktop and toolkit integration. |
| `config/fastfetch/config.jsonc` | Fastfetch layout; its colours are generated from the palette template. |
| `config/fish/config.fish` | Fish shell options, abbreviations, and user-facing shell setup. |
| `config/fish/conf.d/penumbra-colors.fish` | Loads the generated Fish palette and refreshes it when the selected theme changes. |
| `config/fish/functions/fish_greeting.fish` | Penumbra's Fish startup greeting. |
| `config/gtk-3.0/gtk.css`, `config/gtk-4.0/gtk.css` | GTK 3 and GTK 4 Penumbra widget styling generated from palette templates. |
| `config/gtk-3.0/settings.ini`, `config/gtk-4.0/settings.ini` | GTK theme, icon, cursor, font, and toolkit preferences for each GTK generation. |
| `config/kdeglobals` | KDE/Qt desktop palette and general appearance defaults. |
| `config/kitty/kitty.conf` | Kitty terminal behavior, font, transparency, and include of Penumbra colours. |
| `config/kitty/penumbra-colors.conf` | Generated Kitty colour definitions. |
| `config/mango/animations.conf` | Window and workspace animation timings. |
| `config/mango/appearance.conf` | MangoWM appearance, borders, gaps, and visual defaults. |
| `config/mango/autostart.conf` | Programs and services started with MangoWM. |
| `config/mango/colors.conf` | Generated active/inactive window border colours. |
| `config/mango/config.conf` | Main MangoWM configuration and included settings files. |
| `config/mango/env.conf` | MangoWM session environment and exported variables. |
| `config/mango/input.conf` | Keyboard, pointer, touchpad, and input behavior. |
| `config/mango/keybinds.conf` | Desktop keyboard and mouse bindings that invoke the helper scripts and shell IPC. |
| `config/mango/layouts.conf` | Default tiling layouts and their parameters. |
| `config/mango/rules.conf` | Per-application window placement, floating, and other compositor rules. |
| `config/nvim/init.lua` | Neovim entry point that loads the Penumbra editor setup. |
| `config/nvim/lazy-lock.json` | Pinned plugin revisions for reproducible Lazy.nvim installs. |
| `config/nvim/colors/penumbra.lua` | Penumbra Neovim colour scheme and highlight groups. |
| `config/nvim/lua/penumbra/dashboard.lua` | Empty-start dashboard and its file/recent/config actions. |
| `config/nvim/lua/penumbra/keys.lua` | Editor mappings and shortcut-hint setup. |
| `config/nvim/lua/penumbra/palette.lua` | Generated colour data used by the Neovim theme. |
| `config/nvim/lua/penumbra/plugins.lua` | Plugin declarations and editor feature configuration. |
| `config/qt5ct/qt5ct.conf` | Qt 5 theme, icon, font, and style settings. |
| `config/qt6ct/qt6ct.conf` | Qt 6 theme and style settings. |
| `config/qt6ct/colors/Penumbra.conf` | Generated Qt 6 Penumbra colour scheme. |
| `config/rofi/config.rasi` | Rofi defaults and layout. |
| `config/rofi/corners.rasi` | Shared Rofi geometry for rounded or sharp corners. |
| `config/rofi/colors.rasi` | Generated Rofi palette. |
| `config/rofi/penumbra.rasi` | Reusable Rofi Penumbra widgets and style rules. |
| `config/satty/config.toml` | Screenshot annotation UI configuration and generated palette. |
| `config/starship.toml` | Generated Starship prompt colours and formatting. |
| `config/swaylock/config` | Fallback lock-screen appearance if the Quickshell lock screen is unavailable. |
| `config/systemd/user/penumbra-automount.service` | User service that runs `penumbra-automount` for the session. |
| `config/systemd/user/penumbra-awww.service` | User service that starts the awww wallpaper daemon. |
| `config/systemd/user/penumbra-cliphist@.service` | On-demand user service template for clipboard history integration. |
| `config/systemd/user/penumbra-idle.service` | User service for the configured idle/lock/screen-off sequence. |
| `config/systemd/user/penumbra-lock-fallback.service` | Starts swaylock as a fallback lock screen if the shell's lock surface is unavailable. |
| `config/systemd/user/penumbra-shell.service` | User service that launches Quickshell with the Penumbra shell configuration. |
| `config/xdg-desktop-portal/portals.conf` | Chooses the desktop portal backend used for file chooser and other portal requests. |

### Quickshell application (`config/quickshell/penumbra/`)

`shell.qml` wires the application together. `Theme.qml` supplies shared palette and geometry; `Ui.qml` tracks the active surface; `Config.qml` and `Settings.qml` connect the two preference stores. QML files below are individual components or pages; generated palette and wallpaper assets are described afterward.

#### Shell structure and reusable controls

| File | Role |
|---|---|
| `shell.qml` | Quickshell entry point: instantiates the bar, panels, lock screen, notifications, wallpaper, OSD, and IPC handlers. |
| `Bar.qml` | Arranges the launcher, clock, workspaces, media, focused window, and system status capsules. |
| `Capsule.qml` | Animated glass pill used for bar controls; fades and contracts when hidden. |
| `Panel.qml` | Shared glass panel that grows from a capsule and closes on Escape or outside click. |
| `ControlCenter.qml` | Quick settings, device sliders, pages, and notification history. |
| `Dock.qml` | Creates a per-output edge-revealed dock, groups pinned apps and open windows, and launches/focuses them. |
| `DockSurface.qml` | Renders the dock shared by the live surface and the offscreen preview harness. |
| `Ui.qml` | Shared open/close state, target screen, navigation, and process spawning for shell surfaces. |
| `Theme.qml` | Shared palette, fonts, dimensions, corner rules, and animation timing. |
| `Config.qml` | Reads and applies installer-owned keyboard, display, terminal, and idle settings. |
| `Settings.qml` | Reads and saves shell-only preferences in `~/.config/penumbra/shell.json`. |
| `Look.qml` | Holds the selected theme/palette state, previews choices, and applies saved changes through `penumbra-theme`. |
| `ActionArea.qml` | Common accessible activation target for mouse, keyboard, and assistive technology. |
| `AppIcon.qml` | Resolves desktop-entry icons, image URLs, and fallback app marks. |
| `Avatar.qml` | Shows `~/.face` or a generated initial avatar in the shell and lock screen. |
| `Field.qml` | Styled single-line text field with invalid-state feedback. |
| `Glyph.qml` | Centers Nerd Font glyphs despite non-monospace icon advances. |
| `Label.qml` | Shared text label styling and sizing. |
| `Overline.qml` | Small uppercase section heading. |
| `PageHeader.qml` | Page title row with back action, optional status, and optional toggle. |
| `ListRow.qml` | Reusable device/network row with expandable details. |
| `PillButton.qml` | Compact text button used inside expanded rows and cards. |
| `Segmented.qml` | Select-one control for named options such as power mode or night-light schedule. |
| `Stepper.qml` | Repeating increment/decrement control for times and numeric settings. |
| `Switch.qml` | Animated pill toggle. |
| `SwitchRow.qml` | Labelled settings row whose full surface toggles a switch. |
| `SliderRow.qml` | Device/app slider with a mute button and optional custom range. |
| `Swatch.qml` | Selectable colour chip whose shape follows the corner setting. |
| `ColorSlider.qml` | Gradient slider for hue and colour vividness. |
| `Graph.qml` | Live history graph with a line, fading fill, and animated new samples. |
| `Shadow.qml` | Soft shadow behind floating shell surfaces. |
| `GlassEdge.qml` | Shader-rendered highlight and accent reflection along glass surfaces. |
| `FrameSurface.qml` | Bar-aligned bezel with clear capsule area and concave inner joins. |
| `IslandSurface.qml` | Top-docked island surface with concave shoulders. |
| `OnDemandPanel.qml` | Panel base that starts closed so its first-open logic and transition run normally. |
| `StaggerReveal.qml` | Reusable delayed reveal for rows or sections, with safe reset/reopen behavior. |
| `HotCorners.qml` | Dwell-activated top-right hot corner for opening the control center. |
| `ScreenFrame.qml` | Click-through frame around each output, hidden while a window is fullscreen. |

#### Bar, launcher, and window navigation

| File | Role |
|---|---|
| `Clock.qml` | Minute clock with robust ticks across daylight-saving changes, suspend, or time changes. |
| `WorkspaceStrip.qml` | Bar workspace/tag pills, including multi-tag interactions and active-window moves. |
| `Media.qml` | Current/last player state and audio spectrum activity. |
| `MediaCapsule.qml` | Animated media capsule that remains present during player exit transitions. |
| `MediaCover.qml` | Loads and crops the current media cover art. |
| `MediaPopover.qml` | Media details and lyrics popup with reserved layout space. |
| `LyricsView.qml` | Displays synced or plain lyrics, loading/offline state, and retry action. |
| `TrackLyrics.qml` | Uses embedded player lyrics or fetches matching lyrics through `penumbra-online`, then tracks the current line. |
| `Launcher.qml` | Search UI for apps, windows, clipboard, emoji, symbols, files, web, calculations, and downloads. |
| `LauncherPreview.qml` | Details and live capture for the selected launcher result. |
| `KeybindsPanel.qml` | Reads the compositor's active bindings whenever the shortcut list opens. |
| `Overview.qml` | Workspace overview with live window previews, search, focus, and drag-to-move. |
| `SavedWorkspaces.qml` | Shell view for named workspace sets saved by `penumbra-workspaces`. |
| `DownloadsPanel.qml` | Video/audio download form and job status; delegates work to `penumbra-download`. |

#### Pages and panels

| File | Role |
|---|---|
| `AppsPage.qml` | Chooses the default browser, file manager, and terminal. |
| `BluetoothPage.qml` | Scans, pairs, connects, disconnects, and forgets Bluetooth devices. |
| `CalendarPanel.qml` | Month view, week numbers, and local calendar events. |
| `CastPage.qml` | Finds nearby TVs and selects a screen/device to cast. |
| `DisplaysPage.qml` | Arranges displays and chooses resolution, refresh rate, scale, and rotation. |
| `IdlePage.qml` | Configures dimming, locking, screen-off, and suspend delays. |
| `KeyboardPage.qml` | Configures keyboard layouts, variants, XKB options, and Num Lock. |
| `LookPage.qml` | Controls theme, palettes, accents, corner shape, and desktop visual layout. |
| `MixerPage.qml` | Selects audio devices and per-application volume. |
| `MonitorPanel.qml` | Shows CPU, memory, GPU, disk, and network activity or busy processes. |
| `NightLightPage.qml` | Controls screen warmth and manual, fixed-time, or sunrise/sunset schedules. |
| `NotesPage.qml` | Notes editor shown in the control center. |
| `NotificationsPage.qml` | Configures notification sounds, do-not-disturb schedules, lock behavior, and app rules. |
| `PackagesPage.qml` | Displays installed packages and package-management actions. |
| `SettingsPage.qml` | Searchable settings interface grouped by user-facing feature. |
| `UpdatesPanel.qml` | Displays pending updates, restart needs, and distribution news, with terminal upgrade action. |
| `WeatherPage.qml` | Weather setup and forecast/detail page. |
| `WifiPage.qml` | Scans for Wi-Fi, connects with credentials, disconnects, and forgets networks. |
| `WmPage.qml` | MangoWM inspector for tags, layouts, and compositor-specific controls. |

#### System state, security, notifications, and capture

| File | Role |
|---|---|
| `Devices.qml` | Exposes current volume, microphone, brightness, and device state to the bar and control center. |
| `Displays.qml` | Discovers outputs and applies display rules with a timed rollback trial. |
| `Wm.qml` | Reads MangoWM monitors, tags, layouts, modes, and clients. |
| `Sys.qml` | Polls backlight, update, and battery charge-limit state. |
| `Usage.qml` | Collects CPU, memory, GPU, disk, network, and temperature samples for the monitor. |
| `Notifs.qml` | Notification daemon state, history, schedules, per-app rules, and do-not-disturb behavior. |
| `NotificationCard.qml` | Renders one notification, image/icon, text, and actions. |
| `NotificationPopups.qml` | Animates new notifications into the top-right popup stack. |
| `LockScreen.qml` | Lock surface on each monitor, using the shell lock flow with swaylock fallback. |
| `LockContent.qml` | Per-monitor wallpaper, time, avatar, and password/fingerprint entry content. |
| `PolkitDialog.qml` | Password/fingerprint dialog for applications requesting administrator authorization. |
| `Osd.qml` | Volume, microphone, brightness, Caps Lock, and keyboard-layout feedback. |
| `SessionMenu.qml` | Full-screen logout/restart/shutdown overlay with confirmation for destructive actions. |
| `Recorder.qml` | Recording status and countdown controls backed by `penumbra-record`. |
| `ScreenshotOverlay.qml` | Frozen-screen selection for region/window/full-screen capture and `penumbra-shot`. |
| `Cast.qml` | Shell-side casting state and status fed by `penumbra-cast`. |
| `Notes.qml` | Persistent notes draft and delayed save state shared while navigating pages. |
| `NightLight.qml` | Manages wlsunset activation and fades for scheduled or manual warmth changes. |
| `Weather.qml` | Retrieves/caches weather state for the bar and settings surfaces. |
| `WeatherCard.qml` | Combines the current moon phase with an optional cached weather summary. |

#### Wallpaper and animation components

| File | Role |
|---|---|
| `Wallpaper.qml` | Coordinates animated built-in scenes with still, GIF, and video wallpaper surfaces. |
| `WallpaperScene.qml` | Base scene renderer that loads a scene's generated layers and motion metadata. |
| `WallpaperPicker.qml` | Lists built-in scenes and user image/GIF/video files. |
| `WallpaperMusic.qml` | Positions title and audio visualization over wallpaper scenes. |
| `DesktopDepth.qml` | Places scene foreground layers in front of the desktop clock/aura. |
| `SceneLayer.qml` | Displays a cropped, pre-rendered scene layer with its pivot, angle, and zoom. |
| `DawnScene.qml` | Animates the Dawn scene's stars, planet glow/rim, moonlet, and meteor. |
| `EclipseScene.qml` | Animates the Eclipse scene's corona, aurora, moons, nebula, stars, and meteor. |
| `MoonwakeScene.qml` | Animates the Moonwake lake, mountain layers, reflections, audio spectrum, and fireflies. |
| `UmbraScene.qml` | Animates the Umbra eclipse, corona, lake, mist, reflections, corona spectrum, and motes. |
| `MoonwakeLyrics.qml` | Renders reflected lyric lettering as ripples over the Moonwake and Umbra lakes. |
| `Fireflies.qml` | Moonwake fireflies (and Umbra's motes) that move between authored perches. |
| `Spectrum.qml` | Moonwake audio spectrum bars positioned within the lake scene. |
| `Stars.qml` | Individual twinkling and glinting stars used by wallpaper scenes. |
| `Meteor.qml` | Occasional shooting star across a scene. |
| `MoonPhase.qml` | Palette-aware moon phase illustration without an emoji-font dependency. |
| `CardLight.qml` | Lit glass card surface rendered with the card-light fragment shader. |
| `Tile.qml` | Quick-settings tile with a toggle action and optional details action. |

#### Quickshell JavaScript, shaders, and per-scene artwork

| Path | Role |
|---|---|
| `config/quickshell/penumbra/downloads.js` | Pure parsing/formatting and state logic for launcher and download panel results. |
| `config/quickshell/penumbra/keybinds.js` | Parses and formats MangoWM shortcut configuration for the live keybind list. |
| `config/quickshell/penumbra/lyrics.js` | Parses timestamped LRC lyrics, offsets, and multiple lines per timestamp. |
| `config/quickshell/penumbra/oklch.js` | Shell-side OKLCH conversion kept consistent with `share/penumbra/palette.py`. |
| `config/quickshell/penumbra/palette.js` | Generated semantic palette values read by `Theme.qml`. |
| `config/quickshell/penumbra/processes.js` | Groups sampled processes by their systemd app unit for monitor display. |
| `config/quickshell/penumbra/search.js` | Search matching, ranking, and calculator logic for the launcher. |
| `config/quickshell/penumbra/settingsSearch.js` | Indexes setting names and matches search queries across settings pages. |
| `config/quickshell/penumbra/sun.js` | Computes sunrise/sunset times locally for night-light schedules. |
| `config/quickshell/penumbra/symbols.js` | Character/name data grouped for the launcher Symbols mode. |
| `config/quickshell/penumbra/wallpapers.js` | Generated inventory/metadata for the built-in wallpaper scenes. |
| `config/quickshell/penumbra/youtube.js` | Normalizes player metadata into YouTube video URLs. |
| `config/quickshell/penumbra/pam/fingerprint` | PAM stack used by the shell lock flow when fingerprint authentication is enabled. |
| `config/quickshell/penumbra/shaders/card-light.frag` | GLSL source for the lit surface shader; `card-light.frag.qsb` is the compiled Qt form. |
| `config/quickshell/penumbra/shaders/glass-edge.frag` | GLSL source for bar glass-edge highlights; `glass-edge.frag.qsb` is the compiled Qt form. |
| `config/quickshell/penumbra/eclipse/aurora.frag` | GLSL source for the animated Eclipse aurora; `aurora.frag.qsb` is its compiled Qt form. |
| `config/quickshell/penumbra/moonwake/reflection.frag` | GLSL source for Moonwake water reflections; `reflection.frag.qsb` is its compiled Qt form. |
| `config/quickshell/penumbra/umbra/reflection.frag` | GLSL source for the corona's lane of light on Umbra's lake, which swells with the bass; `reflection.frag.qsb` is its compiled Qt form. |
| `config/quickshell/penumbra/{aurora-borealis,dawn,eclipse,event-horizon,moonwake,solar-corona,starlight,umbra}/layers.js` | Generated scene geometry and layer placement derived from the matching `assets/wallpaper-<scene>.svg`. |
| `config/quickshell/penumbra/aurora-borealis/{air,bead,body,corona,halo,limb,near,nebula,orbits,sky-clean,sky,wisps,world}.png` | Transparent cropped layers of the Aurora Borealis artwork: atmosphere, bright bead, world/body, corona, halo, limb, near layer, nebula, orbital paths, clean/standard sky, wisps, and world. |
| `config/quickshell/penumbra/dawn/{back,front,glow,planet,rim,sky-clean,sky}.png` | Dawn scene's rear and foreground layers, glow, planet, rim light, and clean/standard sky. |
| `config/quickshell/penumbra/eclipse/{air,bead,body,corona,halo,limb,near,nebula,orbits,sky-clean,sky,wisps,world}.png` | Eclipse scene's atmosphere, bead, world/body, corona, halo, limb, near layer, nebula, orbits, clean/standard sky, wisps, and world layers. |
| `config/quickshell/penumbra/event-horizon/{air,bead,body,corona,halo,limb,near,nebula,orbits,sky-clean,sky,wisps,world}.png` | Event Horizon scene's atmosphere, bead, body, corona, halo, limb, near layer, nebula, orbits, clean/standard sky, wisps, and world layers. |
| `config/quickshell/penumbra/moonwake/{cirrus,foothills,haze,headland,lake,massif,shores,sky-clean,sky}.png` | Moonwake cloud, foothills, haze, headland, lake, massif, shore/reflection, and clean/standard sky layers. |
| `config/quickshell/penumbra/umbra/{bead,body,corona,foothills,halo,headland,lake,limb,mist,nebula,range,ridge,shores,sky-clean,sky,veil,wisps}.png` | Umbra's diamond ring, moon, corona, foothills, halo, near banks, lake, limb, mist, galaxy, far range, main ridge, shores, clean/standard sky, cloud, and rose streamers. |
| `config/quickshell/penumbra/umbra/{mote.svg,mote-rose.svg}` | Lavender and rose motes drawn by `Fireflies.qml` in Umbra. |
| `config/quickshell/penumbra/umbra/Pillars.qml` | Umbra's spectrum: pillars of light on the far bank, bass to treble from left to right, reflected on the lake. |
| `config/quickshell/penumbra/solar-corona/{back,front,glow,planet,rim,sky-clean,sky}.png` | Solar Corona rear and foreground layers, glow, planet, rim light, and clean/standard sky. |
| `config/quickshell/penumbra/starlight/{back,front,glow,planet,rim,sky-clean,sky}.png` | Starlight rear and foreground layers, glow, planet, rim light, and clean/standard sky. |
| `config/quickshell/penumbra/moonwake/firefly.svg` | Scalable individual firefly artwork used by `Fireflies.qml`. |
| `config/quickshell/penumbra/moonwake/{Fireflies.qml,Spectrum.qml}` | Moonwake-specific firefly and spectrum effects described above. |

## Distribution, packaging, and licence files

| File | What it does |
|---|---|
| `distro/arch/distro.sh` | Arch package list, glyph/update command, package install/query/remove functions, legacy packages, and service selection sourced by `install.sh`. |
| `distro/arch/share/penumbra/updates.py` | Arch-specific update sources, upgrade commands, news, and restart-needed reporting consumed by `penumbra-updates`. |
| `distro/arch/config/fastfetch/penumbra-logo.svg` | Scalable Arch-family Penumbra logo for Fastfetch. |
| `distro/arch/config/fastfetch/penumbra-logo.png` | Raster version of the Fastfetch logo. |
| `packaging/arch/PKGBUILD.in` | Template for the core desktop and three optional Arch packages (`apps`, `editor`, `boot`); build tooling substitutes version/checksum values. |
| `licenses/Papirus-GPL-3.0.txt` | GPL-3.0 licence text for the unmodified Papirus folder icons included in the icon overlay. |

## Artwork, icons, and previews

### Wallpaper source artwork (`assets/`)

For the base scene, `assets/wallpaper.svg` and `assets/wallpaper-clean.svg` are editable vector sources; `assets/wallpaper.png` and `assets/wallpaper-clean.png` are their rendered stills. The same four-file pattern applies to each named scene slug `aurora-borealis`, `dawn`, `eclipse`, `event-horizon`, `moonwake`, `nebula-rose`, `solar-corona`, `starlight`, and `umbra`, with names `wallpaper-<slug>.svg`, `wallpaper-<slug>-clean.svg`, and the matching `.png` files. The `-clean` artwork omits the overlaid wordmark and is used where text-free art is needed, including the lock/greeter view.

### Authored cursor vectors (`assets/cursors/`)

The cursor SVGs are the editable shapes that `tools/build-cursors.py` converts into the installed cursor theme. Static files are `alias-00.svg`, `cell-00.svg`, `closedhand-00.svg`, `context-menu-00.svg`, `copy-00.svg`, `crosshair-00.svg`, `ew-resize-00.svg`, `fleur-00.svg`, `forbidden-00.svg`, `hand2-00.svg`, `help-00.svg`, `left_ptr-00.svg`, `nesw-resize-00.svg`, `ns-resize-00.svg`, `nwse-resize-00.svg`, `openhand-00.svg`, `vertical-text-00.svg`, `xterm-00.svg`, `zoom-in-00.svg`, and `zoom-out-00.svg`. The 24 files `left_ptr_watch-00.svg` through `left_ptr_watch-23.svg` animate the pointer with a busy indicator; `watch-00.svg` through `watch-23.svg` are the standalone busy spinner frames.

### Boot theme (`boot/`)

These files are copied only by the opt-in boot-theme installer. They change appearance and splash assets, not the bootloader installation itself.

| Path/family | What each file does |
|---|---|
| `boot/grub/theme.txt` | GRUB theme layout, fonts, icons, menu, and selection styling. |
| `boot/grub/background.png` | GRUB menu background. |
| `boot/grub/select_{c,e,n,ne,nw,s,se,sw,w}.png` | Selection markers for the center, cardinal, and diagonal directions. |
| `boot/grub/icons/*.png` | OS and boot-action icons. The exact files are `arch.png`, `archlinux.png`, `cachyos.png`, `debian.png`, `endeavouros.png`, `fedora.png`, `fwsetup.png`, `gnu-linux.png`, `halt.png`, `linux.png`, `manjaro.png`, `memtest.png`, `nixos.png`, `os.png`, `poweroff.png`, `reboot.png`, `recovery.png`, `restart.png`, `shutdown.png`, `ubuntu.png`, `uefi.png`, `efi.png`, `windows.png`, `windows10.png`, and `windows11.png`. |
| `boot/limine/background.png` | Limine menu background; installer centres it while preserving its aspect ratio. |
| `boot/refind/theme.conf` | rEFInd theme layout and visual settings. |
| `boot/refind/background.png` | rEFInd menu background. |
| `boot/refind/selection_big.png`, `boot/refind/selection_small.png` | Large and small rEFInd selection marks. |
| `boot/refind/icons/*.png` | rEFInd operating-system and tool icons: `func_about`, `func_exit`, `func_firmware`, `func_hidden`, `func_reset`, `func_shell`, `func_shutdown`; `os_arch`, `os_cachyos`, `os_debian`, `os_endeavouros`, `os_fedora`, `os_linux`, `os_manjaro`, `os_nixos`, `os_ubuntu`, `os_unknown`, `os_win`, `os_win8`, `os_windows`; and `tool_fwupdate`, `tool_memtest`, `tool_shell` (each name has the `.png` extension). |
| `boot/catnip/handoff.png`, `handoff@2x.png` | The frame Catnip leaves for the boot splash with `display.handoff = "image"`, at scales 1 and 2. |
| `boot/mlem/theme.toml` | Registers the Mlem theme: its options, pictures and entrance. |
| `boot/mlem/theme.slint` | Mlem boot splash: the planet from Catnip's handoff, the orbiting moonlet, the progress ring, the passphrase card and the shutdown, reboot and update phases. |
| `boot/mlem/planet.png`, `wordmark.png`, `lock.png` | Pictures drawn by `tools/build-mlem-theme.py`. |
| `boot/plymouth/penumbra.plymouth` | Plymouth theme descriptor selecting its renderer and script/assets. |
| `boot/plymouth/background.png` | Full-screen splash background. |
| `boot/plymouth/{box,bullet,capslock,entry,keyboard,lock}.png` | Password-entry box, progress bullet, Caps Lock indicator, entry field, keyboard indicator, and lock indicator. |
| `boot/plymouth/throbber-0001.png` through `throbber-0120.png` | The 120 ordered animation frames for the Plymouth progress spinner. |
| `boot/plymouth/watermark.png` | Small Penumbra mark shown by the Plymouth theme. |

### Installed folder icon overlay (`share/icons/`)

`share/icons/Penumbra/index.theme` declares the icon theme and its supported directories. Each of the five directories `share/icons/Penumbra/{22x22,24x24,32x32,48x48,64x64}/places/` contains the same 80 Papirus-derived violet folder/place icons at that size: `folder-activities.svg`, `folder-android.svg`, `folder-apple.svg`, `folder-applications.svg`, `folder-arduino.svg`, `folder-backup.svg`, `folder-books.svg`, `folder-cd.svg`, `folder-code.svg`, `folder-desktop.svg`, `folder-development.svg`, `folder-docker.svg`, `folder-documents-open.svg`, `folder-documents.svg`, `folder-download-open.svg`, `folder-download.svg`, `folder-downloads.svg`, `folder-drag-accept.svg`, `folder-dropbox.svg`, `folder-favorites.svg`, `folder-games.svg`, `folder-git.svg`, `folder-github.svg`, `folder-gitlab.svg`, `folder-gnome.svg`, `folder-google-drive.svg`, `folder-image-people.svg`, `folder-important.svg`, `folder-java.svg`, `folder-kde.svg`, `folder-linux.svg`, `folder-locked.svg`, `folder-mail-cloud.svg`, `folder-mail.svg`, `folder-mega.svg`, `folder-meocloud.svg`, `folder-music-open.svg`, `folder-music.svg`, `folder-network.svg`, `folder-nextcloud.svg`, `folder-notes.svg`, `folder-obsidian.svg`, `folder-onedrive.svg`, `folder-open.svg`, `folder-owncloud.svg`, `folder-pcloud.svg`, `folder-photo.svg`, `folder-pictures-open.svg`, `folder-pictures.svg`, `folder-print.svg`, `folder-private.svg`, `folder-projects.svg`, `folder-public.svg`, `folder-publicshare-open.svg`, `folder-recent.svg`, `folder-remote-open.svg`, `folder-remote.svg`, `folder-script.svg`, `folder-snap.svg`, `folder-steam.svg`, `folder-sync.svg`, `folder-syncthing.svg`, `folder-systemd.svg`, `folder-tar.svg`, `folder-templates-open.svg`, `folder-templates.svg`, `folder-torrent.svg`, `folder-unlocked.svg`, `folder-vbox.svg`, `folder-video.svg`, `folder-videos-open.svg`, `folder-videos.svg`, `folder-visiting.svg`, `folder-vmware.svg`, `folder-wifi.svg`, `folder-wine.svg`, `folder-yandex-disk.svg`, `folder.svg`, `inode-directory.svg`, and `user-home.svg`. Each matching SVG is the drawing for its filename at its directory's pixel size.

`share/icons/Penumbra/16x16/places/` has `folder.svg`, `inode-directory.svg`, and `user-home.svg` in the same roles. `share/icons/default/index.theme` defines the fallback icon-theme metadata used by the desktop when no icon theme is set.

### Cursor theme payload (`system/usr/share/icons/Penumbra-Cursors/`)

`index.theme` declares the installed cursor theme. Files in `cursors/` are compiled Xcursor images for standard pointer roles: the common aliases `default`, `left_ptr`, `arrow`, `pointer`, `hand`, `text`, `wait`, `watch`, `progress`, `move`, `copy`, `help`, `crosshair`, resize directions, drag/drop states, and their X11 naming variants. The exact aliases are `X_cursor`, `alias`, `all-scroll`, `arrow`, `bd_double_arrow`, `bottom_left_corner`, `bottom_right_corner`, `bottom_side`, `c7088f0f3e6c8088236ef8e1e3e70000`, `cell`, `center_ptr`, `circle`, `closedhand`, `col-resize`, `color-picker`, `context-menu`, `copy`, `cross`, `crossed_circle`, `crosshair`, `d9ce0ab605698f320427677b458ad60b`, `default`, `diamond_cross`, `dnd-copy`, `dnd-link`, `dnd-move`, `dnd-no-drop`, `dnd-none`, `double_arrow`, `draft`, `e-resize`, `e29285e634086352946a0e7090d73106`, `ew-resize`, `fcf1c3c7cd4491d801f1e1c78f100000`, `fd_double_arrow`, `fleur`, `forbidden`, `grab`, `grabbing`, `h_double_arrow`, `half-busy`, `hand`, `hand1`, `hand2`, `help`, `ibeam`, `left_ptr`, `left_ptr_help`, `left_ptr_watch`, `left_side`, `link`, `move`, `n-resize`, `ne-resize`, `nesw-resize`, `no-drop`, `not-allowed`, `ns-resize`, `nw-resize`, `nwse-resize`, `openhand`, `plus`, `pointer`, `pointing_hand`, `progress`, `question_arrow`, `right_ptr`, `right_side`, `row-resize`, `s-resize`, `sb_h_double_arrow`, `sb_v_double_arrow`, `se-resize`, `size_all`, `size_bdiag`, `size_fdiag`, `size_hor`, `size_ver`, `split_h`, `split_v`, `sw-resize`, `tcross`, `text`, `top_left_arrow`, `top_left_corner`, `top_right_corner`, `top_side`, `v_double_arrow`, `vertical-text`, `w-resize`, `wait`, `watch`, `whats_this`, `xterm`, `zoom-in`, and `zoom-out`; plus the hashed cursor names `00008160000006810000408080010102`, `028006030e0e7ebffc7f7070c0600140`, `03b6e0fcb3499374a867c041f52298f0`, `08e8e1c95fe2fc01f976f1e063a24ccd`, `1081e37283d90000800003c07f3ef6bf`, `208530c400c041818281048008011002`, `3085a0e285430894940527032f8b26df`, `4498f0e0c1937ffe01fd06f973665830`, `5c6cd98b3f3ebcb1f9c7f1c204630408`, `6407b0e94181790501fd1e167b474872`, `640fb0e74195791501fd1ed57b41487f`, `9081237383d90e509aa00f00170e968f`, and `9d800788f1b08800ae810202380a0822`. Each file provides the themed cursor artwork for that cursor name; many names intentionally share a visual design for compatibility.

### Preview images (`previews/`)

These images and short animations are documentation/design captures rather than runtime inputs: `aesthetics.png` shows the overall visual language; `aurora-workspace.png` the Aurora workspace; `control-center.png` the control center; `cursors.png` and `cursors.svg` the cursor set; `desktop.png` and `workspace.png` desktop captures; `launcher.png` the launcher; `solar-corona.png` and `starlight.png` wallpaper scenes; `moonwake.webp`, `wallpaper-music.webp`, and `moonwake-music.webp` animated wallpaper/music examples; `motion.webp` a component motion demo; `widgets.png` and `widgets-light.png` dark/light widget previews; and `validation-small-control.png`, `validation-small-launcher.png`, and `validation-small-wallpapers.png` small-screen layout validation captures.

## Installed system files

| Path | What it does |
|---|---|
| `system/etc/mrrp/conf.d/90-penumbra.toml` | Gives Mrrp's login screen the Penumbra cursors. |
| `system/etc/mrrp/themes/penumbra/theme.toml` | Registers the theme with Mrrp, names its pictures and how they are cut to each monitor. |
| `system/etc/mrrp/themes/penumbra/theme.slint` | Mrrp login screen: the eclipse and its clock, password entry, people, sessions, keyboard layouts and power. |
| `system/etc/mrrp/themes/penumbra/palette.slint` | Generated palette of the Mrrp login screen. |
| `system/etc/mrrp/themes/penumbra/wallpaper.png`, `corona.png`, `limb.png` | Pictures drawn by `tools/build-mrrp-theme.py`; they line up, so rebuild them together. |
| `system/etc/mrrp/themes/penumbra/icons/*.svg` | Icons of the Mrrp login screen: arrow, caps lock, chevron, person, screen and the power actions. |
| `system/etc/sddm.conf.d/90-penumbra.conf` | Configures SDDM to use the Penumbra theme and desktop login behavior. |
| `system/etc/udev/rules.d/90-penumbra-battery.rules` | Grants the desktop's battery charge-limit integration access through the appropriate device rule. |
| `system/usr/share/sddm/themes/penumbra/metadata.desktop` | Registers the greeter theme with SDDM. |
| `system/usr/share/sddm/themes/penumbra/theme.conf` | SDDM theme options and layout defaults. |
| `system/usr/share/sddm/themes/penumbra/Main.qml` | Login screen UI, password entry, clock, and wallpaper. |
| `system/usr/share/sddm/themes/penumbra/palette.js` | Generated greeter palette shared with the selected Penumbra colour mode. |
| `system/usr/share/sddm/themes/penumbra/wallpaper.png` | Rendered wordmark-free background used by the login screen. |

`system/usr/share/icons/Penumbra-Cursors/` supplies the cursor theme described above.

`share/` also contains:

| Path | What it does |
|---|---|
| `share/color-schemes/Penumbra.colors` | KDE desktop colour scheme. |
| `share/gtksourceview-5/styles/penumbra.xml` and `penumbra-light.xml` | Dark and light GtkSourceView syntax styles. |
| `share/kio/servicemenus/penumbra-wallpaper.desktop` | KDE service-menu action to use an image as the Penumbra wallpaper. |
| `share/pawth/actions/penumbra-wallpaper.desktop` | Matching wallpaper action for Pawth. |
| `share/penumbra/artwork.py` | Creates deterministic palette/accent variants of Penumbra's original wallpaper SVGs. |
| `share/penumbra/palette.py` | Shared palette loading/rendering, OKLCH conversion, contrast, accent, and wallpaper colour logic. |
| `share/penumbra/wallpaper-colors.json` | Hand-picked accent colours associated with built-in Penumbra wallpapers. |

## Tests

The test suite uses Python's `unittest`; JavaScript shell logic is exercised with Node through `tests/shell/`. Fixtures and temporary homes isolate tests from the live desktop and installed packages.

| File | What it checks |
|---|---|
| `tests/__main__.py` | Runs unittest discovery when the `tests` directory is executed as a Python package/script. |
| `tests/test_arch_install.py` | Arch ISO installer guards, settings validation, generated boot/snapshot configuration and offline setup paths without mounting or modifying disks. |
| `tests/test_arch_tui.py` | Arch installer interface: validation kept in step with `penumbra-install.sh`, and demo runs driven through a pseudo-terminal. |
| `tests/test_artwork.py` | Wallpaper recolouring and coordinated still/animated/lock-screen artwork. |
| `tests/test_boot.py` | Boot-theme parsing, transaction, safety guards, and recovery without writing to the host boot files. |
| `tests/test_displays.py` | Display discovery and temporary mode trials with isolated compositor/config state. |
| `tests/test_downloads.py` | Download URL/form parsing and shell helper behavior. |
| `tests/test_generated.py` | Generated colour files and compiled shader binaries match their sources. |
| `tests/test_install.py` | Distro definitions, installer settings/placeholders, app-theme integration, and rendered templates. |
| `tests/test_install_plan.py` | Full installer flow in a disposable home with package/session operations isolated. |
| `tests/test_motion.py` | Offscreen QML lifecycle and animation behavior without desktop services. |
| `tests/test_online.py` | Cached online request logic against fixtures without contacting live services. |
| `tests/test_packages.py` | Package inventory parsing and safe action routing without changing installed packages. |
| `tests/test_qml_load.py` | Loads/compiles shell components offscreen without instantiating desktop services. |
| `tests/test_saved_workspaces.py` | Saved task identity across displays and reuse of distinct app windows. |
| `tests/test_settings_transfer.py` | Import/export, portable defaults, opt-ins, and preview/apply using alternate XDG roots. |
| `tests/test_shell.py` | Runs Node logic suites and compares shell OKLCH behaviour with Python palette calculations. |
| `tests/test_showcase.py` | Showcase window ownership and cleanup on successful or failed capture. |
| `tests/test_theme.py` | Palette engine, theme commands, wallpaper accent extraction, and rendered installed files. |
| `tests/test_theme_render.py` | Live QML colour bindings and interrupted theme transitions. |
| `tests/test_update_status.py` | Update-source status, parsing, and command result handling. |
| `tests/test_widgets.py` | Quickshell runtime behavior with fake services and temporary home state. |
| `tests/arch-release-smoke.sh` | Release-package install smoke scenario intended for a disposable provisioned Arch VM. |
| `tests/qml/tst_motion.qml` | Qt Quick Test cases for component motion and transitions. |
| `tests/shell/load.mjs` | Loads a `.pragma library` shell JavaScript file under Node for unit tests. |
| `tests/shell/downloads.test.mjs` | Download result/format handling. |
| `tests/shell/keybinds.test.mjs` | MangoWM shortcut parsing and formatting. |
| `tests/shell/lyrics.test.mjs` | LRC timestamp and lyric-line parsing. |
| `tests/shell/oklch.test.mjs` | Shell OKLCH conversion maths. |
| `tests/shell/processes.test.mjs` | Process grouping for the system monitor. |
| `tests/shell/search.test.mjs` | Launcher matching and calculator behavior. |
| `tests/shell/sun.test.mjs` | Sunrise/sunset calculations and schedule arithmetic. |
| `tests/shell/youtube.test.mjs` | YouTube player metadata to URL normalization. |