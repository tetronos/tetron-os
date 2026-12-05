#!/bin/sh
# Runs inside a fresh debian:trixie container (packaging/build.py kind = "source"): builds the
# VTium console (https://github.com/vtium/vtium, MIT) from its release source tarball and vendor
# archive (both pinned by SHA-256 below, the crates build --frozen), applies our patches
# (packaging/vtium/patches/, in order: touchpad tap-to-click), and packs a deb with every file
# owned by root. Root ownership matters: vtium refuses to start /usr/bin/vtium-image when it is
# owned by another user, and PNG Kitty images then fail silently. Features: images (Kitty and
# sixel pictures, the vtium-image helper), logind (key-suspend through sd-bus), split (most of
# vtium runs without root), gpu (GLES through libEGL and libgbm, loaded at run time with dlopen:
# no package dependency, off unless hwaccel is set). Mounts: /src (this directory, read-only),
# /out, and optionally /faces (CulletMono-Regular.ttf and -Bold.ttf, used instead of building
# Cullet Mono; they must match vtium's pins). Env: VERSION (the full deb version, for example 0.1.0~alpha.12-1tetronos1).
set -e
export DEBIAN_FRONTEND=noninteractive
# The container's architecture: amd64 here, arm64 for the Raspberry Pi image (docker --platform linux/arm64).
ARCH=$(dpkg --print-architecture)
: "${VERSION:?VERSION is required}"
UPSTREAM=0.1.0-alpha.12
SRC_SHA256=b0b0c3ae43fa001a1285e7aa898fe02a0ef3c2b1b7416bb4863c8dfd45fbd2c1
VENDOR_SHA256=17d9d668c00da6b233181696989808363daedd0e8036d19b6444ab55fd116cf9
FEATURES="images logind split gpu"
# The GPU is used only when the user sets hwaccel = on (USER 2026-11-29): the build default
# stays off, and with it off vtium never loads libEGL or libgbm.
URL=https://github.com/vtium/vtium/releases/download/v$UPSTREAM

apt-get -qq update
apt-get -qq install -y --no-install-recommends ca-certificates curl build-essential clang lld \
	pkg-config libsystemd-dev libudev-dev libxkbcommon-dev fontforge python3-fontforge python3 ncurses-bin zstd xz-utils \
	dpkg-dev git >/dev/null
# The tarball's rust-toolchain.toml pins the Rust version; rustup installs it on first use.
curl -sSf https://sh.rustup.rs | sh -s -- -y -q --profile minimal --default-toolchain none
. "$HOME/.cargo/env"

mkdir /w && cd /w
curl -sSfLO "$URL/vtium-$UPSTREAM.tar.gz"
curl -sSfLO "$URL/vtium-$UPSTREAM-vendor.tar.zst"
printf '%s  %s\n%s  %s\n' "$SRC_SHA256" "vtium-$UPSTREAM.tar.gz" \
	"$VENDOR_SHA256" "vtium-$UPSTREAM-vendor.tar.zst" | sha256sum -c -
tar xzf "vtium-$UPSTREAM.tar.gz"
cd "vtium-$UPSTREAM"
tar --zstd -xf "../vtium-$UPSTREAM-vendor.tar.zst"
for p in /src/patches/*.patch; do patch -p1 < "$p"; done

log=/tmp/vtium-build.log
# Chained with &&: set -e does not apply inside a list that is followed by ||.
{
	make font-files &&
	if [ -f /faces/CulletMono-Regular.ttf ] && [ -f /faces/CulletMono-Bold.ttf ]; then
		# Faces built elsewhere (the arm64 build: FontForge there writes different bytes, a font
		# file is the same on every architecture). The check holds them to vtium's pins.
		mkdir -p target/cullet-mono && cp /faces/CulletMono-*.ttf target/cullet-mono/ && make cullet-mono-check
	else
		make cullet-mono
	fi &&
	make install DESTDIR=/pkg PREFIX=/usr PKGNAME=vtium FEATURES="$FEATURES" HWACCEL=off CARGO_BUILD_FLAGS=--frozen &&
	make install-terminfo DESTDIR=/pkg PREFIX=/usr PKGNAME=vtium
} >"$log" 2>&1 || { tail -60 "$log"; exit 1; }
# Patch 0002 (VtiumUnitNoDisplayManagerOrdering): a unit that still orders Before=display-manager.service
# hangs a splash boot next to a display manager. Fail here if the patch stopped applying to a new upstream.
if grep -q '^Before=.*display-manager\.service' /pkg/usr/lib/systemd/system/vtium@.service; then
	echo "vtium@.service still orders Before=display-manager.service: patch 0002 did not take" >&2; exit 1
fi

# Control files. Depends from the binaries' shared libraries (dpkg-shlibdeps needs a debian/control).
mkdir -p debian /pkg/DEBIAN
printf 'Source: vtium\n\nPackage: vtium\nArchitecture: %s\n' "$ARCH" > debian/control
ls -l /pkg/usr/bin
deps=$(dpkg-shlibdeps -O -e/pkg/usr/bin/vtium -e/pkg/usr/bin/vtium-config -e/pkg/usr/bin/vtium-clipboard \
	-e/pkg/usr/bin/vtium-image 2>/tmp/shlibdeps.err | sed -n 's/^shlibs:Depends=//p')
[ -n "$deps" ] || { cat /tmp/shlibdeps.err; for b in /pkg/usr/bin/vtium*; do echo "== $b"; ldd "$b"; done; exit 1; }
size=$(du -sk --exclude=DEBIAN /pkg | cut -f1)
cat > /pkg/DEBIAN/control <<CTL
Package: vtium
Version: $VERSION
Architecture: $ARCH
Maintainer: TetronOS <noreply@tetron.invalid>
Installed-Size: $size
Depends: $deps, systemd
Suggests: libegl1, libgbm1
Section: admin
Priority: optional
Homepage: https://github.com/vtium/vtium
Description: Linux console that draws on DRM, with Kitty and sixel pictures
 VTium replaces the kernel's text console with a terminal drawn on the
 display through DRM: TrueType fonts, 24-bit colour, the mouse, Kitty and
 sixel graphics, and an optional GPU path. Built for TetronOS from upstream
 v$UPSTREAM with touchpad tap-to-click (touchpad-tap).
CTL
find /pkg/etc -type f 2>/dev/null | sed 's|^/pkg||' > /pkg/DEBIAN/conffiles
[ -s /pkg/DEBIAN/conffiles ] || rm /pkg/DEBIAN/conffiles
cat > /pkg/DEBIAN/postinst <<'PI'
#!/bin/sh
set -e
# The image helper's account and the split's accounts.
if [ "$1" = configure ] && command -v systemd-sysusers >/dev/null; then
	systemd-sysusers vtium-image.conf vtium-split.conf || true
fi
if [ -d /run/systemd/system ]; then systemctl daemon-reload || true; fi
PI
chmod 755 /pkg/DEBIAN/postinst

deb="vtium_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group -Zxz --build /pkg "/w/$deb" >/dev/null
# Every file root-owned, the helper present, no file another package owns. The listing goes
# to a file first: grep -q on a pipe makes dpkg-deb's tar report a broken pipe.
dpkg-deb -c "/w/$deb" > /tmp/list
awk '$2 != "root/root" {print "not root-owned: " $0; bad=1} END {exit bad}' /tmp/list
for f in ./usr/bin/vtium ./usr/bin/vtium-image ./usr/lib/systemd/system/vtium@.service \
	./usr/share/terminfo/x/xterm-vtium ./usr/lib/sysusers.d/vtium-image.conf; do
	grep -q " $f\$" /tmp/list || { echo "missing $f" >&2; exit 1; }
done
grep -E "terminfo/k/kmscon|kmsconvt@" /tmp/list && { echo "ships a kmscon file" >&2; exit 1; }
cp "/w/$deb" /out/
ls -l /out
