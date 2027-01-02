from libspec import Requirement


class TetronDeb(Requirement):
    """The tetron core daemon and CLI come from the .deb that the tetron
    repository publishes with each release (tetron_<version>-<rev>_amd64.deb),
    pinned in the manifest and checksum verified. TetronOS does not rebuild
    it. Installs /usr/bin/tetron. The package version is the upstream
    version with a Debian revision (for example 0.15.0-1)."""


class TetronDebUnit(Requirement):
    """The tetron deb ships its own /usr/lib/systemd/system/tetron.service
    with ExecStart=/usr/bin/tetron daemon and no install-time placeholders.
    The package does not enable or start the service. The ISO build hook
    enables it."""


class TetronDebNoIdentity(Requirement):
    """No maintainer script and no build step starts the tetron daemon or
    creates /etc/tetron/secret_key. The tetron identity is created on first
    daemon start on the target machine. Purge keeps /etc/tetron so an
    identity is never deleted by a package operation."""


class TetronDebGroup(Requirement):
    """The tetron deb postinst creates the tetron system group idempotently
    (groupadd --system tetron, from the essential passwd package; addgroup is not guaranteed on minimal images), so /etc/tetron is created root:tetron by the
    daemon. The package depends on iproute2, which the daemon calls (ip) to
    configure the TUN link."""


class TetronDebSmokeTest(Requirement):
    """packaging/tests installs the tetron deb in a clean debian:trixie
    container, checks the file list, and verifies that tetron --version
    reports the package version. The unit passes systemd-analyze verify."""


class TetronFirstBootOperator(Requirement):
    """tetronos-firstboot ships tetronos-firstboot.service (Type=oneshot) and
    /usr/libexec/tetronos/firstboot. The unit runs after tetron.service and
    live-config.service, once per system: it creates the stamp
    /var/lib/tetronos/firstboot.done at its end and does not run while the stamp
    exists (on the live ISO the stamp lives in RAM, so it runs every live
    boot). The script waits up to 60 s for the tetron daemon to answer,
    then makes the primary user (the first /etc/passwd entry with a uid
    from 1000 to 59999: tetronos on the live ISO, the installed user on an
    installed system) the tetron operator with `tetron set-operator`, so
    that user can join, invite and leave without sudo. The daemon can answer
    `status` before it accepts `set-operator` (VM test 2026-11-05: it failed
    0.2 s after start), so set-operator is retried every 2 s for up to 60 s
    and its error text is logged when it still fails. If
    /etc/tetron/pending-invite exists (written 0600 by the installer, or
    dropped in by hand), it waits up to 60 s for a default route
    (read from /proc/net/route, so it needs neither NetworkManager nor any
    other network manager: cloud images use systemd-networkd), runs `tetron join --invite-file /etc/tetron/pending-invite`
    again and again for up to 240 s (pauses of 5 s, doubled up to 60 s) until it
    works, and then deletes the file whatever the result. The stamp is written
    last, so a first boot that was cut off runs again at the next start. The invite never appears in
    argv, the journal or a log; only the step names and outcomes are logged.
    Packages never enable units: the image enables it (live hook), the
    installer enables it on the target. Since 0.15.0-6 the package does not
    Depend on network-manager (a cloud image has none; tetronos-core still
    does) and the unit also orders After=network-online.target and
    cloud-config.service, so on a cloud image the invite that cloud-init
    wrote from user-data (write_files) exists before the join runs. Not
    cloud-final.service: it is After=multi-user.target, this unit is wanted by
    multi-user.target, and that cycle made systemd skip the unit (0.15.0-6). tetronos-core Depends on it
    (USER 2026-11-04, join plan decisions 13 and 14). Since 0.15.0-5 it
    no longer enables tetron-wm's full screen video helper
    (tetron-wm-fullscreen@USER on tty9), and the Desktop image no longer
    enables it for the live user: vtium shows video at full resolution (USER
    2026-12-05). An instance enabled on an existing system is left as it is."""


class TetronosBaseConfig(Requirement):
    """tetronos-base-config (kind local) is the config every edition shares.
    Its postinst creates /etc/skel/Desktop, Documents, Downloads,
    Pictures and code (mode 0755), so every new user, the live user
    tetronos included, has the folders the tetron-wm Files app expects
    (USER 2026-11-03) and ~/code, the code and AI folder (USER 2026-11-15:
    it was not created on the server ISO). Its postrm on remove or purge deletes those folders only
    when they are empty. It ships
    /usr/lib/systemd/zram-generator.conf.d/50-tetronos-zram.conf: zram0 of
    half the RAM, at most 8 GB, zstd. It also ships
    /usr/lib/sysctl.d/50-tetronos-ping.conf with
    `net.ipv4.ping_group_range = 0 2147483647`, so every user can ping
    through ICMP datagram sockets: the image loses ping's cap_net_raw file
    capability, and the kernel default range "1 0" allows nobody (VM test
    2026-11-05). This is the systemd upstream default. Its postinst makes
    graphical.target the default boot target (symlink
    /etc/systemd/system/default.target), and on an upgrade replaces the
    multi-user.target symlink that earlier revisions made (USER 2026-11-21
    chose multi-user.target while TetronOS had no display manager); a target the
    admin chose stays. Without a
    display manager graphical.target boots the same as multi-user.target; when
    the user installs a desktop (lightdm, gdm3, sddm) its display manager starts
    at boot with no further step, and tetron-console-switch-to-tty3.service
    then leaves the screen to it (TetronosConsoleLayout, USER 2026-12-05). Its
    postrm removes the symlink again when it still points to graphical.target
    or multi-user.target.
    tetronos-ssh-temp cleanup (run at boot by
    tetronos-ssh-temp-cleanup.service, Before=ssh.service) makes no systemctl
    or loginctl call: stopping or reloading ssh.service there waits for
    ssh.service's own start job, which waits for the cleanup, and the boot
    never finished (deadlock found 2026-11-21). The unit also has
    TimeoutStartSec=30.
    It ships /etc/apt/apt.conf.d/90tetronos-lean: Dir::Cache::pkgcache and
    srcpkgcache empty (no 49 MB cache file rewritten after every apt update)
    and Acquire::Languages none (no 35 MB translation index), because a
    USB stick writes 0.4 MB/s and apt install sat minutes in the cache
    rebuild (P1, 2026-11-21).
    tetronos-core Depends on it."""


class TetronosLiveSshPassword(Requirement):
    """On the live ISO, SSH password login is allowed only once no account
    has a public default password. live-config sets the live user's
    password to "live" (a DES crypt hash), tetronos-live-config's
    0031-tetronos-password then sets it to "tetronos" (TetronosLiveConfig),
    and live-config switches PasswordAuthentication off in
    /etc/ssh/sshd_config. tetronos-live-config ships
    /usr/libexec/tetronos/live-ssh-password, which checks every
    /etc/shadow hash against crypt("tetronos") and crypt("live") and writes
    /etc/ssh/sshd_config.d/40-tetronos-live-password.conf with
    PasswordAuthentication and KbdInteractiveAuthentication both "no"
    while any account still matches, and both "yes" once none does (the
    drop-in is read first, so it wins over the main file). It runs
    before sshd starts (ssh.service drop-in ExecStartPre) and whenever
    /etc/shadow changes (tetronos-live-ssh-password.path), then reloads ssh
    if it is running, so `passwd` alone enables password login. sshd stays
    off by default on the Desktop live ISO and on on the Server live ISO;
    this only decides how it accepts logins (USER 2026-11-05: if a user
    enables ssh it should accept a password)."""


class TetronosLiveLeave(Requirement):
    """tetronos-live-config ships tetronos-live-leave.service and
    /usr/libexec/tetronos/live-leave so a live session that joined a mesh
    leaves it on shutdown or reboot and no stale member is left. The unit
    is RemainAfterExit oneshot ordered after tetron.service and
    NetworkManager.service, so at shutdown its stop step runs while the
    daemon and the network are still up; TimeoutStopSec bounds it. The
    stop step does nothing when /run/tetronos/tetron-handed-over exists
    (the installer carried this membership to the target). Otherwise, for
    each network in `tetron status --json` (retried up to 5 times, 1 s
    apart, when the daemon does not answer): role Member runs
    `tetron leave <network_key>`; role Coordinator prints a warning that
    names the network and does nothing (USER 2026-11-04, join plan
    decision 18). The live hook enables the unit; the package does not."""


class PackagingManifest(Requirement):
    """packaging/manifest.toml is the single source of truth for every
    package: name, version, Debian revision, architecture, description,
    license, homepage, depends, source (release asset URL plus sha256 or a
    sha256 URL), installed files with modes, and maintainer scripts. A
    package whose upstream publishes a .deb uses kind = "deb" instead: name,
    version, revision, architecture, smoke command and the release .deb URL
    with its sha256 URL; files, scripts and control fields then come from
    that deb. Nothing is built from an unpinned or unverified input."""


class PackagingArchiveTrees(Requirement):
    """A release package whose asset is a zip or tar archive lists [[package.trees]]
    entries: src is a directory inside the archive, dst a directory in the
    package. packaging/build.py copies every regular file under src to dst,
    mode 0755 when the archive marks it executable, else 0644. It aborts
    when the archive has an absolute path or a '..' component anywhere, a
    symlink or other non-regular file under src, or no file under src.
    src = "" is the archive root. An optional include list of globs
    (matched against the path below src) limits the copy to matching
    files. When a tree puts the upstream LICENSE into
    usr/share/doc/<name>/, the generated copyright file points to it
    instead of /usr/share/common-licenses/."""


class NerdFontSymbolsPackage(Requirement):
    """tetronos-nerd-font-symbols (kind = "release", Architecture all) is the
    symbols-only Nerd Font, the glyphs tetron-wm draws for icon_style =
    "nerd". No distribution packages it. It is built from the pinned
    NerdFontsSymbolsOnly.zip of github.com/ryanoasis/nerd-fonts, verified
    against a sha256 in the manifest (upstream publishes one SHA-256.txt
    for every asset), and installs SymbolsNerdFont-Regular.ttf and
    SymbolsNerdFontMono-Regular.ttf into
    /usr/share/fonts/truetype/nerd-font-symbols/ and the upstream MIT
    LICENSE into its doc directory. The archive's fontconfig file is left
    out: it makes Symbols Nerd Font the preferred monospace family, which
    would replace the console font; fontconfig uses the font as a fallback
    without it. Its version follows tetron core minor (0.15.0); the
    upstream version is in the source URL. kind = "release" packages are
    tetronos-built, so the release workflow attaches them with kind local
    and meta, and the tetronos apt repo serves them."""


class UpstreamAppPackages(Requirement):
    """caligula (GPL-3) and dfdu (MIT), kind = "release", amd64, are upstream
    binaries that no distribution packages and whose releases have no .deb of
    the terminal program. Each is the unchanged release file, pinned with a
    sha256 in the manifest, under its upstream name and version. caligula's
    description names the source of exactly that version, as its license asks;
    dfdu brings its man pages and its LICENSE. An update is a new pin."""


class TetronBrowserDeb(Requirement):
    """tetron-browser is the web browser package: USER's maintained
    continuation of Carbonyl (the terminal Chromium browser, abandoned
    upstream after v0.0.3 in 2023-02), renamed as forks are. Like the other
    suite add-ons it is the release .deb of
    github.com/tetronos/tetron-browser (kind = "deb", amd64),
    verified against its published sha256 and used unchanged. Its minor
    version follows tetron core (0.15.1). The package installs
    /usr/bin/tetron-browser and the short command /usr/bin/twww (USER
    2026-11-06), wrappers that run the Chromium program
    /usr/lib/tetron-browser/tetron-browser with the profile in
    ${XDG_CONFIG_HOME:-$HOME/.config}/tetron-browser; there is no carbonyl
    command. It Conflicts with carbonyl (the earlier TetronOS package of
    upstream Carbonyl). Smoke: tetron-browser --version prints 0.15.1. It
    fixes the SIGTRAP crashes on resize found on the live Desktop ISO
    2026-11-06 (a resize run on the wrong thread from the SIGWINCH handler,
    and windows of one or two columns). The npm carbonyl (latest tag
    0.0.2-next.bacf3db, spins one core while idle) is never used."""


class PackagingRelationFields(Requirement):
    """A manifest entry may list provides, replaces and conflicts; build.py
    writes them as the Provides, Replaces and Conflicts control fields, and
    leaves a field out when its list is empty."""


class PackagingVerifiesChecksum(Requirement):
    """The build downloads each release asset into packaging/cache/, verifies
    its sha256 against the published checksum, and aborts with a clear error
    on mismatch. A cached file is re-verified before use."""


class PackagingUsesDpkgDeb(Requirement):
    """Packages are assembled with dpkg-deb --build --root-owner-group (no
    extra tooling such as fpm), so the build needs only python3 (stdlib) and
    dpkg. Files are owned by root, mtimes are clamped to SOURCE_DATE_EPOCH,
    and the same inputs produce the same package."""


class PackagingRunsAnywhere(Requirement):
    """packaging/build.py runs on any host with python3 and dpkg-deb (the
    Ubuntu dev host, the Debian 13 build VM, or CI) and writes debs to
    packaging/out/. It is not tied to the live-build environment."""


class PackagingTestsInCleanTrixie(Requirement):
    """packaging/tests/test-debs.sh installs each built deb in a fresh
    debian:trixie container using apt (so Depends resolve), checks the file
    list and modes, runs the smoke command, verifies unit files with
    systemd-analyze, then removes and purges the package cleanly."""


class PackagingConsumesReleaseDebs(Requirement):
    """For a kind = "deb" package, packaging/build.py downloads the release
    .deb into packaging/cache/, verifies its sha256, checks that its Package,
    Version and Architecture fields equal the manifest's name,
    version-revision and arch, aborts on any mismatch, and copies the deb
    unchanged to packaging/out/ as <name>_<version>-<revision>_<arch>.deb.
    The upstream deb is never unpacked or rebuilt."""


class SuiteDebsFromReleases(Requirement):
    """The manifest takes tetron, tetron-tui, tetron-wm, tetron-wm-desktop,
    tetron-wm-essentials, tetron-wm-recommended, tetron-wm-extras,
    tetron-browser, tetron-ladybird, tetron-appstore, tetron-stt, tetron-aimode,
    casttui, tetron-bmctui, tetron-amttui and tetron-netboot from their
    published release debs, all at the same tetron minor except
    tetron-netboot, which has its own version. The four tetron-wm set packages are
    Architecture: all metapackages; packaging/tests installs them without
    Recommends. For test builds only, build.py --local-debs DIR (make
    LOCAL_DEBS=DIR) takes a deb of the same file name from DIR instead of
    the download, still checking its Package, Version and Architecture;
    a release never uses it."""


class MetapackagesBuiltHere(Requirement):
    """A kind = "meta" manifest entry is a metapackage built by
    packaging/build.py from the manifest alone: Architecture all, no
    download, Depends and Recommends taken from the entry, and no payload
    except /usr/share/doc/<name>/copyright, which states that the package
    has no content of its own. Its version is the tetron minor release the
    image tracks, with a Debian revision (for example 0.15.0-1). It is
    reproducible like every other package built here."""


class TetronosCoreMeta(Requirement):
    """tetronos-core is the base package set of every edition: it Depends on
    tetron, tetron-tui, tetron-wm, tetronos-branding, tetronos-firstboot,
    tetronos-base-config, tetronos-apt-source, tetronos-nerd-font-symbols
    (the icon glyphs of tetron-wm and croft), network-manager, curl,
    iputils-ping, kmscon (>= 10) (the console's fallback, through
    tetronos-console), which brings libtsm4 (>= 4.8)
    with it, and libpam-systemd and dbus-user-session: the console login
    (agetty autologin under vtium or kmscon) gets a logind session, a systemd user
    manager and a session bus from the first boot. Without them a later
    apt install of PipeWire (tetronos-sound) starts nothing until the
    user logs in again. curl is the invite URL fetcher of every edition (join plan
    decision 19). openssh-server is not in core:
    it comes with tetronos-server. Both come from
    trixie-backports (see KmsconFromBackports). It does not pull
    tetron-wm-desktop, so Recommends of the desktop app list never reach
    the Server image. tetron-install is added when it has a package (M5)."""


class TetronosSuiteMeta(Requirement):
    """tetronos-suite is the full suite: it Depends on tetronos-core,
    tetron-wm-recommended (which pulls tetron-wm-essentials and
    tetron-wm-desktop, each with its app list as Recommends). The GUI
    components tetron-webui and tetron-messageboard are not part of it, and
    not in the manifest. tetron-sync-receiver
    and tetron-scripts are added when they publish release debs.
    tetron-hosts and tetron-systray are not part of it."""


class MetapackagesInstallFromRepo(Requirement):
    """packaging/tests builds a local apt repository from packaging/out/ in
    a fresh debian:trixie container, installs tetronos-suite from it without
    Recommends, and checks that every package named in the Depends of
    tetronos-core and tetronos-suite is installed. Removing tetronos-suite
    and tetronos-core then removes no other package."""


class KmsconFromBackports(Requirement):
    """kmscon 10 and libtsm4 4.8 exist only in trixie-backports. TetronOS
    enables trixie-backports with an apt pin that raises only kmscon and
    libtsm4 (priority 600) and leaves every other backports package at 100,
    so nothing else is taken from backports. The ISO build uses the pin in
    the chroot and ships it in the image (binary). packaging/tests enables
    the same source and pin in the container before installing the
    metapackages."""


class LocalPackagesBuiltHere(Requirement):
    """A kind = "local" manifest entry is a package built by
    packaging/build.py from files tracked in this repository
    (packaging/files/<name>/), with modes and maintainer scripts taken from
    the entry. Nothing is downloaded; the inputs are pinned by the
    repository commit. It is reproducible like every other package built
    here. Its copyright file states that it is TetronOS configuration."""


class TetronosConsole(Requirement):
    """tetronos-console puts the vtium console on tty3 and starts tetron-wm
    at login (tty3 since 0.15.0-6, TetronosConsoleLayout; tty1 from 0.15.0-3; kmscon before, plan
    DO-NOT-COMMIT/PLAN_TetronOS_VTium_default_console_and_kitty_images.md M7).
    It Depends on vtium (>= 0.1.0~alpha.12-1tetronos2) since 0.15.0-5, the unit
    without the display manager ordering (VtiumUnitNoDisplayManagerOrdering).
    It is part of every edition, live medium and installed system
    alike: tetronos-core Depends on it (with fonts-dejavu-core), and it
    Depends on vtium, kmscon (>= 10) (the fallback; a Depends, not a
    Recommends, because images and tests install no Recommends),
    fonts-dejavu-core and tetron-wm. It ships /etc/vtium/vtium.conf (a
    conffile: text the size of kmscon's, DejaVu Sans Mono 14 at display-dpi 72,
    cell 7x14 as on kmscon, USER 2026-11-29, since 0.15.0-4, with
    allow-window-ops for tetron-wm's per-user console text size; the
    postinst writes /etc/vtium/batch.conf, vtium's active fonts, as vtium's
    fresh-install list plus DejaVu Sans Mono when it does not exist, marked
    as its own so purge removes it, and otherwise adds DejaVu Sans Mono to
    it; login through agetty with TERM xterm-vtium, so /etc/issue
    shows and autologin works as on kmscon; touchpad-tap on; us keyboard;
    vtium's default font set; hwaccel stays off, GPU only by the user's
    choice); a vtium-getty@.service drop-in (10-tetronos-console.conf): vtium@
    starts vtium-getty@ by OnFailure= when it fails for good, and the drop-in
    replaces its ExecStart= with /usr/libexec/tetronos/console-fallback,
    which starts kmscon on the VT when kmscon is installed and vtium's own
    getty fallback otherwise (a plain getty gives tetron-wm no mouse and 16
    colours; a drop-in can not reset OnFailure=, systemd only adds
    dependencies, so vtium's own failure path carries the choice); and the
    kmsconvt@.service drop-in (10-tetronos-console.conf) that runs kmscon,
    when it takes over, with DejaVu Sans Mono 14, us keyboard, mouse on (the mouse
    tetron-wm uses comes from the console; a plain tty has none) and agetty with
    TERM xterm-256color; /usr/bin/tetron-session, which attaches to a running
    tetron-wm session (tetron-wm attach -d) or starts one, and falls back to a
    login shell when tetron-wm is missing or when tetron-wm ends (Quit or a
    crash: a shell on the console to edit ~/.bashrc, no login loop; exiting
    it logs out, USER 2026-11-21); /etc/profile.d/tetronos-session.sh,
    which runs tetron-session only in a login shell under vtium or kmscon
    (an ancestor process, so every vtium VT: F3, F4 and F5) or on a raw tty3
    (vtium's own getty fallback), never on tty1 (the rescue console), never over
    ssh, never inside tetron-wm. The postinst and postrm follow
    TetronosConsoleLayout.
    The installer keeps this package, so the first login of an installed
    system lands in the desktop (found on the P1 2026-11-20: the console and
    session script were in tetronos-live-config, which the installer purges,
    so the installed system had a plain getty and no desktop or mouse)."""


class TetronosConsoleLayout(Requirement):
    """The virtual console layout of TetronOS (USER 2026-12-05, tetron-wm plan
    DO-NOT-COMMIT/planning/plans/2026-12-05-PLAN_tetron_console_tty3_layout_desktop_coexistence_multiuser_login.md).
    F1 is getty@tty1, the rescue console, on every system and always enabled: a broken
    console or tetron-wm still leaves a way in, and tty1 keeps the kernel console, boot
    messages, emergency shells and the gdm and sddm greeters. F3 is vtium@tty3, the
    tetron console: a login prompt, then that user's tetron-wm. tty3 is used by no
    display manager (lightdm F7, gdm and sddm greeters F1, gdm's first session F2) and
    not by logind's reserve (F6). F4 and F5 are vtium login prompts for more users at
    the same time, started by logind when someone switches there: per-instance links
    /etc/systemd/system/autovt@tty4.service and autovt@tty5.service to
    /usr/lib/systemd/system/vtium@.service. The template autovt@.service is never
    linked: logind would then put vtium on tty1 and the reserve tty6 as well, replacing
    the rescue console. vtium runs with --no-switchvt everywhere. What the screen shows
    at boot is decided by tetron-console-switch-to-tty3.service (in
    /usr/lib/systemd/system, enabled by the postinst, WantedBy=multi-user.target): a
    oneshot, After=vtium@tty3.service, that switches to tty3 through logind (busctl
    Seat.SwitchTo; chvt comes with kbd, which TetronOS does not install) when no display manager is
    enabled (ConditionPathExists=!/etc/systemd/system/display-manager.service) and the
    installer is not running (ConditionKernelCommandLine=!tetronos.install). systemd
    checks the condition at every boot, so installing or removing a desktop needs no
    reconfiguration; vtium's own switchvt is not used for this, because next to a display
    manager both would switch and the last one would win. /etc/issue.d/tetronos-console.issue
    adds a line to every login prompt: Ctrl+Alt+F3 is the tetron console, Ctrl+Alt+F1 the
    rescue login. The postinst enables vtium@tty3, the switch unit and getty@tty1 and makes
    the F4 and F5 links. On an upgrade from tty1 (0.15.0-5 or older) it also disables
    vtium@tty1 and kmsconvt@tty1, removes autovt@tty1 when it points to vtium@.service
    or kmsconvt@.service, moves an admin's autologin drop-ins
    (/etc/systemd/system/vtium@tty1.service.d/ and kmsconvt@tty1.service.d/) to the tty3
    units, and prints that the console is now on Ctrl+Alt+F3 and F1 is a plain login. It
    never stops a unit: a running session is untouched and the move takes effect at the
    next boot. Removing the package disables vtium@tty3 and the switch unit, removes the
    autovt links for tty3, tty4 and tty5 that point to vtium@.service (logind then
    starts its plain getty there again, as on Debian), and enables getty@tty1.
    The layout also holds on a first boot, when systemd applies the presets because
    /etc/machine-id is empty (an installed system, a Raspberry Pi card): Debian's
    90-systemd.preset enables every unit it does not name, which would enable kmscon's
    kmsconvt@.service on tty1 (its DefaultInstance) and link it as autovt@.service, so
    /usr/lib/systemd/system-preset/20-tetronos-console.preset disables kmsconvt@.service
    and enables vtium@.service for tty3, getty@.service for tty1 and the switch unit."""


class TetronosLiveConfig(Requirement):
    """tetronos-live-config turns the live medium into a console that boots
    to tetron-wm. It is installed only in the ISO, never by tetronos-core
    or tetronos-suite. It Depends on tetronos-core, tetronos-console,
    live-boot, live-config, live-config-systemd, user-setup (live-config
    creates the live user only with it, and the image installs no
    Recommends) and sudo, and ships the vtium@tty3 and kmsconvt@tty3
    drop-ins in /usr/lib/systemd/system that add agetty autologin of the live
    user tetronos on top of the console of tetronos-console (vtium through
    its --login option, which overrides vtium.conf's login key for tty3
    alone; kmscon for the fallback; tty3 since 0.15.0-9, TetronosConsoleLayout), a live-config component that
    makes /etc/tetron-wm/config.toml with the installer as a desktop icon and
    launcher entry when the live system starts (since 0.15.0-12; the path belongs
    to tetronos-cloud, and the installed system never gets the file), tetronos-live-leave and
    the live ssh password units. The live user tetronos and its passwordless
    sudo come from live-config (username=tetronos on the kernel command
    line). Its password is tetronos, the default login every TetronOS flavor
    starts with (user tetronos, password tetronos on the live ISOs and the
    Raspberry Pi image): live-config gives it the built-in "live", and the
    package's live-config component /usr/lib/live/config/0031-tetronos-password
    (after 0030-user-setup) sets it with chpasswd once per boot. The user is not named tetron: that name is the tetron daemon's
    system group, and adduser can not create a user whose own group already
    exists. The live hostname is tetronos too (hostname=tetronos on the
    kernel command line), so the prompt reads tetronos@tetronos: the system
    is named for itself, as live media usually are, and not tetron, which is
    the mesh program's name and would name a peer after it in the tetron peer
    list. The serial console shows a login prompt (no autologin)."""


class TetronosServerMeta(Requirement):
    """tetronos-server is the Server edition package set: it Depends on
    tetronos-core (same version), openssh-server, python3, python3-apt, sudo,
    less, nano and mc. sudo is here because tetronos-install purges
    tetronos-live-config, which also asks for it: without a Depends from an
    installed package apt lists sudo for autoremove, and root is locked. less, nano and mc are
    there because people expect them on a server (USER 2026-12-08).
    systemd-timesyncd keeps the clock set: no other time sync client is
    in the image. cron is there because admins expect crontab.
    It Depends systemd-zram-generator (swap in compressed RAM: the installer
    makes no swap) and earlyoom (ends the largest process before the machine
    freezes), and tetronos-base-config >= 0.15.0-9, which has the zram
    settings (USER 2026-12-08). It Depends nftables (Debian has it by default)
    and ufw, both left off as Debian ships them: nftables.service stays
    disabled, as its stock config would flush the rules of ufw. tetron has no firewall of its own, and an enabled one would silently
    block services people start (USER 2026-12-08). apt keeps its normal behaviour: the ISO build has Recommends
    off, an apt install on a running system installs them as Debian does.
    The Server ISO keeps sshd enabled. python3 is there because users
    expect Ansible to manage a server, and Ansible needs python3 on the
    managed node; python3-apt is what Ansible's apt module uses. It also
    Depends tetronos-storage, so every edition mounts drives without sudo
    (USER 2026-11-24: the server is the main edition, mounting belongs there)."""


class TetronosStorage(Requirement):
    """tetronos-storage (kind local) Depends udisks2, polkitd, exfatprogs,
    dosfstools, ntfs-3g and e2fsprogs, and ships a polkit rule in
    /usr/share/polkit-1/rules.d/ that lets members of users mount (also
    system drives), unlock LUKS, eject and power off drives through udisks2,
    on the console (vtium or kmscon: a pts, not an active seat session) and over ssh:
    udisksctl mount -b /dev/sdb1 works without sudo and mounts under
    /media/<user>. Not granted: formatting and partitioning (modify-device),
    unmounting other users or system mounts, crypttab unlock. Nothing is
    mounted automatically (USER 2026-11-24: drive discovery with mount and
    unmount inside the Files app, no automount)."""


class TetronosDesktopMeta(Requirement):
    """tetronos-desktop is the Desktop edition package set, the level above
    server (core < server < desktop < full): it Depends on tetronos-server
    (same version), tetronos-desktop-config, tetron-wm-essentials and
    tetron-wm-recommended (>= 0.15.6; they pull tetron-wm-desktop), polkitd,
    libpam-systemd and dbus-user-session (a logind session and a user bus
    for the console login), tetronos-firmware (hardware firmware, wifi
    through tetronos-server), pipewire, pipewire-alsa, pipewire-pulse, wireplumber, alsa-utils, bluez,
    brightnessctl, upower, rtkit (realtime scheduling for PipeWire),
    intel-microcode, amd64-microcode, tetron-ladybird (the web browser, the
    Ladybird based terminal browser, >= 0.15.3; USER 2026-11-30: it replaces
    tetron-browser, which is no longer part of the Desktop edition and stays
    in the Store),
    tetron-appstore and tetron-stt (>= 0.15.1), and the rest of the tetron
    app suite, so the image shows what the suite offers: casttui (casting),
    tetron-bmctui (server management controllers) and tetron-amttui (Intel
    AMT), each >= 0.16.0, and tetron-netboot (>= 0.1.0), which makes the
    small boot ISOs the last two start machines from. Two upstream apps are
    part of it too: dfdu (what fills the disk) and caligula (writes an ISO to
    a USB stick), see UpstreamAppPackages.
    Installing
    it on a server with apt (Recommends on) also brings the tools and apps
    of the three tetron-wm sets."""


class TetronosDesktopConfig(Requirement):
    """tetronos-desktop-config (kind local) ships polkit rules in
    /usr/share/polkit-1/rules.d/ that let members of netdev manage
    NetworkManager and members of users power off, reboot, suspend and
    hibernate. The console (vtium or kmscon) runs the login on a pts, so the session is not an
    active seat session and polkit's allow_active defaults do not apply.
    Bluetooth access comes from bluez's own D-Bus policy for the bluetooth
    group. On the first install its postinst also makes the machine behave
    as the Desktop ISO does (see DesktopSshOff and DesktopOpencodeInSkel):
    ssh is disabled unless running, tetron-wm-apphost.service is enabled
    for every user (systemctl --global), and opencode is installed. It
    Depends polkitd, openssh-server, tetron-wm-desktop, curl and python3."""


class DebianArchiveAreas(Requirement):
    """Every image enables the Debian archive areas main, contrib, non-free
    and non-free-firmware (live-build --archive-areas in auto/config): the
    image's /etc/apt/sources.list lists all four. non-free
    only makes packages installable (nvidia-driver and CUDA for local
    inference, unrar, intel-media-va-driver-non-free); no non-free package
    is in an image unless a manifest package Depends on it. This departs
    from Debian's default, which enables non-free-firmware but not non-free.
    A system installed before this keeps its own apt sources; nothing
    rewrites them. The image has no deb-src lines (live-build
    --apt-source-archives false in auto/config; scripts/build.sh fails the
    build if one is there): apt update fetched 100 MB of Sources indexes and
    built a 49 MB source cache, minutes on a slow USB stick (P1, 2026-11-21)."""


class TetronosFirmwareMetas(Requirement):
    """Firmware comes from two metapackages (kind meta, needs the Debian
    contrib and non-free-firmware components, which every image has in its apt sources; see DebianArchiveAreas).
    tetronos-firmware-wifi: the wifi firmware (Intel, Realtek, MediaTek,
    Atheros, Broadcom, firmware-misc-nonfree) with wpasupplicant, iw and
    wireless-regdb; tetronos-server Depends it, so every tier gets wifi and
    a laptop with only wifi can get online. tetronos-firmware: Depends
    tetronos-firmware-wifi, tetronos-sound (since 0.15.0-3; see TetronosSound)
    and the rest of the hardware firmware (graphics, network cards, USB
    adapters, CPU microcode), so the sound card plays on a Server with
    firmware; tetronos-desktop Depends it, and a Server upgrades to Server
    with firmware with apt install tetronos-firmware."""


class TetronosSound(Requirement):
    """tetronos-sound (kind meta, USER 2026-11-29) is sound on its own, so a
    Server gets sound without all firmware. It Depends pipewire,
    pipewire-alsa, pipewire-pulse, wireplumber (wpctl, the volume control of
    tetron-wm), alsa-utils, rtkit and the sound chip firmware
    (firmware-intel-sound, firmware-sof-signed, firmware-cirrus); the ISO
    installs no Recommends, so each part is a Depends. Its postinst starts
    PipeWire (pipewire.socket, pipewire-pulse.socket, wireplumber.service)
    in every running user manager: apt enables those user units but does
    not start them, so a user logged in during the install would have no
    sound until the next boot (the postinst of tetronos-firmware 0.15.0-2,
    moved here). tetronos-firmware Depends it. tetron-wm's volume popover
    offers "Install sound support" (the Store entry tetronos-sound) when
    wpctl is missing."""


class TetronosBranding(Requirement):
    """tetronos-branding (kind local) gives every TetronOS system, live or
    installed, TetronOS greeting text. It ships issue, issue.net and motd in
    /usr/share/tetronos-branding/. Its postinst diverts /etc/issue,
    /etc/issue.net and /etc/motd from base-files to <file>.debian with
    dpkg-divert --rename and points each at its TetronOS copy with a
    symlink, so base-files upgrades never overwrite them. /etc/issue names
    the base with agetty's \\S{PRETTY_NAME}, so it stays right across
    Debian releases. A file the admin put in place of a symlink is kept.
    Removing the package removes its symlinks and restores the Debian
    files."""


class KmsconWithoutOpenGL(Requirement):
    """kmscon is built by TetronOS (manifest kind = "source", packaging/build.py in a
    debian:trixie container with packaging/kmscon/build-in-container.sh) from the
    trixie-backports source with video_drm3d and renderer_gltex disabled, as
    10.0.4-1~bpo13+1tetronos2 (tetronos1 was the OpenGL change alone), which sorts above
    the backports 10.0.4-1~bpo13+1. It
    needs no libgbm, libegl, libgles, mesa or LLVM (about 195 MB installed, 56 MB of
    the compressed server ISO). tetron-wm never uses OpenGL (kmscon only renders its
    terminal; images and video go to mpv --vo=drm), and kmscon uses its software
    renderer unless started with --hwaccel, which is off by default and which TetronOS
    never sets, so the stock kmscon was already rendering in software. The package is
    attached to the tetron-os release and so reaches the tetronos apt repository; an
    apt pin of the tetronos origin at 700 (config/common/archives/kmscon-tetronos.pref.binary)
    keeps it above the backports kmscon at 600. All tiers use it, the desktop included
    (mpv still pulls libgbm and mesa there, so only the server tiers get smaller). A
    kmscon started with --hwaccel does not use 3D acceleration; it falls back to the
    software backend. Tested: a server ISO built with it showed no slowdown (USER
    2026-11-15)."""


class KmsconTouchpadTap(Requirement):
    """The kmscon of TetronOS taps: a touchpad tap is a click (one finger left, two fingers
    right, three fingers middle), so a laptop works without pressing the pad. It is a patch
    to the kmscon source (packaging/kmscon/patches/0001-input-touchpad-tap-to-click.patch,
    branch tetron-touchpad-tap of the kmscon clone), applied by build-in-container.sh,
    with the option --touchpad-tap (off by default in the source, as libinput's default).
    The kmscon package installs scripts/etc/kmscon.conf.example as /etc/kmscon/kmscon.conf,
    and the build turns touchpad-tap on in it, so every tier taps (one kmscon, no server or
    desktop split; a user's edited kmscon.conf is kept by dpkg). A touch counts as a tap when
    it lasts less than 200 ms, moves less than 1/40 of the pad and no physical button was
    pressed. With the option on, BTN_TOOL_DOUBLETAP and BTN_TOOL_TRIPLETAP no longer send a
    middle button press. tests/test_touchpad_tap.c of the patch feeds synthetic touchpad events
    through the pointer code and checks the clicks; a hardware check on the ThinkPad P1 and
    xps-17 comes after the VM. Not sent upstream (USER 2026-11-15: PRs there are usually
    ignored, maybe later)."""


class VtiumPackage(Requirement):
    """TetronOS builds the VTium console (https://github.com/vtium/vtium, MIT, Rust, DRM
    console with Kitty and sixel pictures) as the deb vtium (manifest kind = "source",
    packaging/vtium/build-in-container.sh in a debian:trixie container). The build takes the
    upstream release source tarball and vendor archive, both pinned by SHA-256 in the script,
    builds the crates --frozen with the Rust version the tarball pins (rustup), and stages
    with upstream's packaging target (make install DESTDIR PREFIX=/usr), which ships no file
    a kmscon package owns, plus make install-terminfo (xterm-vtium, vtium). Features: images,
    logind, split, gpu. gpu loads libEGL and libgbm at run time (dlopen) and adds no Depends
    (they are Suggests). The GPU is used only by explicit choice, never because one was
    detected (USER 2026-11-29: the GPU may be kept for local models): the build passes
    HWACCEL=off, nothing turns hwaccel on automatically, and with it off vtium never loads
    libEGL or libgbm nor opens a render node (drawing.rs gpu_source, ADR-1303 D9). Only the
    user turns it on (hwaccel = on in /etc/vtium/vtium.conf, from Settings or the installer,
    both default off). The deb is packed with
    dpkg-deb --root-owner-group and the build fails if any file is not root/root: vtium
    refuses a /usr/bin/vtium-image owned by another user, and PNG Kitty images then fail
    silently (the 2026-11-29 VM spike). postinst runs systemd-sysusers for vtium-image.conf
    and vtium-split.conf. Version 0.1.0~alpha.12-1tetronos2 (the tilde sorts the alpha
    below a later 0.1.0; revision 2 is VtiumUnitNoDisplayManagerOrdering). Installing the package changes no console: tetronos-console
    chooses which console runs on tty3. Plan: DO-NOT-COMMIT/PLAN_TetronOS_VTium_default_console_and_kitty_images.md."""


class VtiumTouchpadTap(Requirement):
    """The vtium of TetronOS taps, as its kmscon does (KmsconTouchpadTap): the patch
    packaging/vtium/patches/0001-touchpad-tap-to-click.patch (branch tetronos-tap of the
    vtium clone in build/vtium-spike/vtium) adds the key touchpad-tap (off by default in the
    source). A touch of less than 200 ms that moves less than 1/40 of the pad and presses no
    physical button clicks: one finger left, two right, three middle; a second touch within
    300 ms of a one finger tap holds the left button (drag, or a double click). With the key
    on, BTN_TOOL_DOUBLETAP and TRIPLETAP are no middle button press on a touchpad (upstream
    maps them to middle). The patch regenerates upstream's generated files (docs/config.md,
    vtium.conf.example, vtium.conf.5) and its example size budget. pointer::tap_tests checks
    the clicks with synthetic events. tetronos-console turns the key on in
    /etc/vtium/vtium.conf. Not sent upstream unless USER asks (as with kmscon)."""


class VtiumUnitNoDisplayManagerOrdering(Requirement):
    """The vtium@.service of TetronOS's vtium has no Before=display-manager.service:
    packaging/vtium/patches/0002-unit-no-before-display-manager.patch. With
    After=plymouth-quit-wait.service that line hangs a boot with a splash screen when vtium
    is enabled at boot and a display manager is enabled: the display manager waits for vtium,
    vtium for plymouth, and plymouth quits only when the display manager starts (lightdm and
    gdm quit it and conflict with plymouth-quit.service). systemd-analyze verify finds no
    cycle, because one wait is a running process. This hung the boot of desktops on which
    tetron-wm's suite installer had enabled vtium@tty1 next to lightdm. kmsconvt@ and getty@
    lack the line and are not affected. Given up: upstream's ADR-1500 D7 ordering, which kept
    a display manager from taking a VT vtium claims at boot; vtium is on tty3 to tty5, which
    no display manager uses (TetronosConsoleLayout). tetronos-console Depends on this revision, so a TetronOS
    console never pairs with the old unit. Proposed upstream; dropped once upstream ships it.
    Plan: tetron-wm DO-NOT-COMMIT/PLAN_tetron-wm_vtium_display_manager_boot_deadlock.md."""

class TetronosInstallPackage(Requirement):
    """The installer ships as the deb tetronos-install, a release asset of
    tetronos/tetronos-install pinned in the manifest (kind deb, arch amd64):
    /usr/sbin/tetronos-install and the static musl full screen front end
    /usr/sbin/tetronos-install-tui. Since v0.15.7 tetron-os builds nothing of it
    (the release CI has no sibling checkout; an edit made only in a synced copy
    here was lost, 2026-11-24). It Depends on the tools it runs
    (grub2-common, grub-pc-bin, grub-efi-amd64-bin, e2fsprogs, dosfstools,
    rsync, zstd, util-linux, fdisk (sfdisk), openssl, initramfs-tools), and tetronos-core
    Depends on it, so every edition image has the installer and an
    installed system keeps grub and fsck for kernel updates.
    The deb also ships tetronos-install-tui.service (enabled by the
    image live hook, not by the package), which runs the TUI on tty1 only when the kernel line has
    tetronos.install, so it is inert on an installed system. It has no
    Conflicts= (systemd applies that before the condition is checked and
    removed the tty1 login of every normal boot, seen on the P1 2026-11-20):
    it creates /run/tetronos-install-active while it runs, and drop-ins for
    vtium@.service, kmsconvt@.service and getty@.service skip on that file;
    when it ends it starts vtium@tty3 where that is enabled, else kmsconvt@tty3,
    and switches to tty3 (the installer stays on tty1; TetronosConsoleLayout).
    The installed grub menu is white on black (USER 2026-11-22: the blue is
    terrible): the installer writes /etc/grub.d/06_tetronos_colors (color_normal,
    color_highlight, menu_color_normal and menu_color_highlight, white/black and
    black/white), so the plain menu never shows grub's or Debian's blue when the
    logo theme is absent or does not draw; the installed theme.txt also sets
    desktop-color #000000. The static grub.cfg fallback sets the same colors."""
