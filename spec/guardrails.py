from libspec import Requirement


class OneTree(Requirement):
    """One source tree, one installer, one test harness for all editions.
    Editions differ only in package lists, firmware lists, boot entries, size
    budget and metapackage choice (EDITION). No edition-specific code paths in
    tetron-install."""


class NoGui(Requirement):
    """No graphical session, in any edition, on the live medium or the
    installed system: no X server, no Wayland compositor, no display
    manager, no desktop environment, no GUI installer. The user works in
    the terminal (vtium, or kmscon as its fallback, plus tetron-wm). An app that also has a GUI is
    allowed when it is useful from the terminal, through a TUI, a CLI or a
    headless mode (for example keepassxc-cli, mpv on the framebuffer), and
    its packages do not pull in a graphical session. Library-level
    dependencies such as X11 or Wayland client libraries are tracked in
    config/gui-allowlist.txt. The build and the VM tests enforce this.
    This is about what TetronOS ships. A desktop the user installs later with
    apt (lightdm, gdm3, sddm) is the user's choice: TetronOS keeps working next
    to it, with the tetron console on F3 and the rescue login on F1
    (TetronosConsoleLayout)."""


class RegularNotBlocked(Requirement):
    """Server work must never block the desktop and full editions (the plan's
    Regular edition, split into desktop and full).
    Package lists are split by edition, tetronos-suite is a real metapackage
    from the start, kernel and firmware pruning is Server-only, both console
    paths (VGA vtium or kmscon, and serial) work in both editions, the installer
    supports offline and network package sources, size budget and firmware
    set are configuration, not code."""


class NoSecretsInImage(Requirement):
    """No secrets, invite keys, ssh keys or tetron identity are baked into the
    ISO, a package, or the repo. Invites are delivered at runtime."""


class UniqueIdentityPerInstall(Requirement):
    """Every installed system has its own tetron node identity, ssh host keys
    and machine-id, generated at first boot. Two installs from the same ISO
    never share them."""


class SoftwareViaDebs(Requirement):
    """All non-Debian software (tetron suite, tetron-wm, fonts, later
    carbonyl and fresh) enters the image as .deb packages built by
    packaging/ from pinned, checksum-verified inputs. No curl-from-GitHub in
    hooks."""


class ReproducibleBuild(Requirement):
    """A fresh clone builds the ISO with make iso. Inputs are pinned (package
    versions, release tags and checksums). The build runs in a Debian 13
    environment (VM by default, container optional) and is runner-agnostic."""


class VmFirstHardwareAfter(Requirement):
    """Everything is validated in QEMU/KVM VMs before any real hardware. Real
    hardware validation (a real server via BMC virtual media) starts only after
    the VM acceptance suite passes."""


class BmcFriendlyServer(Requirement):
    """The Server ISO is as small as practical, boots as a CD-ROM (not only
    USB hybrid), has serial and VGA console entries, installs unattended, and
    the installer TUI works keyboard-only at 16 colors on a serial console."""


class ServerSizeBudget(Requirement):
    """The Server ISO targets 300 MB. The target is fungible, not a gate:
    no function is dropped to meet it without USER approval. Every built
    size is recorded in SIZES.md; when over the target, with the top
    packages and next steps."""


class DesktopSizeBudget(Requirement):
    """The Desktop ISO (Server default, essentials and recommended, with all
    firmware) is at most 1.9 GiB (2,040,109,465 bytes), so it stays under the
    2 GiB limit of a GitHub release asset with room to spare, and is kept as
    small as possible below that. Unlike the Server target this is a gate:
    scripts/iso_size_check.py fails the build after the ISO is copied to
    out/ (the ISO is kept for inspection), and reconcile.py fails while the
    newest Desktop ISO in out/ is over it (CON-T11). USER 2026-12-09."""


class InstallerSafety(Requirement):
    """tetron-install never touches a disk before an explicit confirm screen
    showing disk, size, model and the planned layout, refuses the live
    medium as a target, logs every step, and unwinds mounts and mappings on
    abort."""


class InstallModes(Requirement):
    """Install mode asks only disk, confirm, username, password and hostname,
    everything else fixed. Expert mode exposes partitioning, LUKS, LVM,
    filesystem, locale, keyboard, timezone, mirrors and extra packages."""


class BrandedBoot(Requirement):
    """A shipped ISO shows TetronOS branding, not Debian's. Logo art and
    wording are USER decisions; decided: the green circle T icon
    (docs/images/icon.svg) and the tagline "The desktop for your
    terminal.". The boot menu splash (syslinux on BIOS, grub on UEFI, one
    SVG in config/common/bootloaders) shows the icon, the TetronOS name,
    the tagline and a small line with the edition, the Debian base release,
    the build date and the kernel. Menu entries read "TetronOS live"
    instead of "Live system"; the syslinux menu title is TetronOS and the
    grub theme has no title text (the splash carries the name). The boot menu
    starts its default entry (the live system) after 20 seconds; a key press
    stops the countdown (grub: config/common/bootloaders/grub-pc/config.cfg set
    timeout=20; syslinux: config/common/bootloaders/isolinux/isolinux.cfg
    timeout 200). The second entry, "Install TetronOS" (grub hotkey i,
    syslinux), is the live kernel line plus tetronos.install, which starts
    tetronos-install-tui.service on tty1 (config/common/hooks/live/
    0030-tetronos-boot-menu.hook.binary adds it). The entry "TetronOS live
    (persistence)" (grub hotkey p, syslinux) is the live kernel line plus
    persistence: live-boot keeps changes on a partition labelled persistence
    that holds a persistence.conf with "/ union" (USER 2026-11-21, a live USB
    stick that remembers; the same hook adds it). It is the first entry and
    the default, above plain TetronOS live, so a user who lets the menu time
    out gets persistence (USER 2026-11-24). Greeting
    text in /etc/issue (also the kmscon login banner, agetty prints it),
    /etc/issue.net and /etc/motd comes from tetronos-branding.
    Required before the release candidate (M8)."""


class EditionsAndFirmwareAxis(Requirement):
    """Editions are levels of one tree: server and desktop now, minimal and
    full later (core < server < desktop < full). EDITION selects the level.
    Firmware is a second, independent axis: FIRMWARE=none|all, default
    none for server and all for desktop. FIRMWARE=all adds the
    tetronos-firmware package to a server (live-build --firmware-chroot is
    always off; the desktop gets the package from tetronos-desktop). The ISO
    is named tetronos-<edition>[-fw]-<date>-amd64.iso, with -fw whenever
    FIRMWARE=all on the server edition; the desktop has firmware always and
    no suffix (tetronos-desktop-<date>-amd64.iso)."""


class BuildOutputsNeverOverwritten(Requirement):
    """A build never overwrites an earlier ISO (USER is data-loss averse).
    When the target name tetronos-<edition>[-fw]-<date>-amd64.iso already
    exists, the old ISO and its .packages list move to out/archive/ with
    the old file's modification time added to the name
    (<name>-<YYYYmmdd-HHMMSS>.iso) before the new one is written. Pulling
    from the build VM does the same on the host: files it would replace go
    to out/archive/replaced-<pull time>/. Nothing in out/ is deleted by
    the build; cleaning up is USER's call. So that the archive can not
    grow unnoticed, every build and every pull prints the size of out/
    and out/archive (count and GB) and the free space on that disk, and
    warns when the archive passes ARCHIVE_WARN_GB (default 20) or the free
    space drops under FREE_WARN_GB (default 15, sized for the 40 GB build
    VM). The warning names the folder; it never deletes. One exception,
    decided by USER on 2026-11-04: after a pull, the build VM deletes its
    own copy of a file in out/ (archive included) once a file with the
    same SHA-256 exists on the host under out/. Files without a confirmed
    host copy stay in the VM. The host side never deletes."""


class BuildLogsInOut(Requirement):
    """`make iso` writes its whole output (debs, VM build, pull, report) to
    the terminal and to out/logs/make-iso-<edition>[-fw]-<YYYYmmdd-HHMMSS>.log,
    never to the repo root (USER 2026-11-05). The make exit status is the
    build's, not tee's. Logs are never overwritten or deleted, as with
    BuildOutputsNeverOverwritten."""
