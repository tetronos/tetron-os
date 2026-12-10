#!/bin/sh
# Runs inside the build environment (VM or container). Assembles config/common + config/$EDITION
# into /build/$EDITION and runs live-build there.
set -e
EDITION="${EDITION:-server}"
# Firmware is its own axis; each edition has a default.
case "$EDITION" in
	server)  FIRMWARE="${FIRMWARE:-none}" ;;
	desktop) FIRMWARE="${FIRMWARE:-all}" ;;
	*) echo "unknown EDITION: $EDITION" >&2; exit 1 ;;
esac
# The desktop always has firmware, so only the server edition names it.
SUFFIX=""; [ "$FIRMWARE" = all ] && [ "$EDITION" != desktop ] && SUFFIX="-fw"
# TAG=name (make): a test build, named tetronos-<edition>[-fw]-<name>-<date>-amd64.iso
SUFFIX="$SUFFIX${ISO_TAG:+-$ISO_TAG}"
SRC="${SRC:-/src}"
WORK="${WORKROOT:-/build}/$EDITION"
OUTDIR="${OUTDIR:-/out}"
mkdir -p "$WORK"
cd "$WORK"
rm -rf auto config/package-lists config/preseed config/includes.chroot config/hooks config/archives config/packages.chroot config/bootloaders
mkdir -p config
cp -a "$SRC/auto" .
for d in "$SRC/config/common" "$SRC/config/$EDITION"; do
	[ -d "$d" ] && cp -a "$d/." config/
done
# The boot splash names the edition (live-build fills the other @...@ fields).
[ -f config/bootloaders/splash.svg ] && sed -i "s/@TETRONOS_EDITION@/$EDITION/" config/bootloaders/splash.svg
# Local apt repository of the TetronOS debs, served on 127.0.0.1 only while
# live-build runs (config/common/archives/tetronos-local.list.chroot).
REPO="$WORK/repo"
rm -rf "$REPO"; mkdir -p "$REPO"
# Only the debs the manifest makes: packaging/out keeps older builds.
for f in $(python3 "$SRC/packaging/build.py" --list-debs); do
	[ -f "$SRC/packaging/out/$f" ] || { echo "missing packaging/out/$f; run: make debs" >&2; exit 1; }
	cp "$SRC/packaging/out/$f" "$REPO/"
done
# Test builds only: extra debs (for example a kmscon built by packaging/kmscon/build.sh)
# from packaging/extra/ join the local repository. They are not in the manifest, so a
# release never has them; name the ISO with TAG=... (make) so it is not mistaken for one.
for f in "$SRC"/packaging/extra/*.deb; do
	[ -f "$f" ] || continue
	# Only a tagged test build (make iso TAG=name) takes them; a release build never does.
	[ -n "${ISO_TAG:-}" ] || { echo "skipping extra deb (no TAG, not a test build): $(basename "$f")"; continue; }
	cp "$f" "$REPO/"; echo "extra deb: $(basename "$f")"
done
# Test builds only (TestIsoCarriesExtraDebs): the extra debs also go into the image as an
# apt repository, so an upgrade on the test system (apt install tetronos-desktop) takes them.
if [ -n "${ISO_TAG:-}" ] && ls "$SRC"/packaging/extra/*.deb >/dev/null 2>&1; then
	T=config/includes.chroot/opt/tetronos-test-debs
	mkdir -p "$T" config/includes.chroot/etc/apt/sources.list.d
	cp "$SRC"/packaging/extra/*.deb "$T/"
	(cd "$T" && apt-ftparchive packages . > Packages)
	echo "deb [trusted=yes] file:/opt/tetronos-test-debs ./" > config/includes.chroot/etc/apt/sources.list.d/tetronos-test-debs.list
	echo "test debs in the image: /opt/tetronos-test-debs"
fi
(cd "$REPO" && apt-ftparchive packages . > Packages && apt-ftparchive release . > Release)
python3 -m http.server 8099 --bind 127.0.0.1 --directory "$REPO" >"$WORK/repo-http.log" 2>&1 &
HTTP_PID=$!
trap 'kill $HTTP_PID 2>/dev/null || true' EXIT
sleep 1
# The image installs no Recommends: the desktop gets the tools tetron-wm
# features use and the Essentials and Recommended apps from the Recommends
# of the tetron-wm-desktop, -essentials and -recommended debs.
if [ "$EDITION" = desktop ]; then
	for set in desktop essentials recommended; do
		deb=$(ls "$REPO"/tetron-wm-${set}_*_all.deb 2>/dev/null | head -1)
		[ -f "$deb" ] || { echo "missing tetron-wm-$set deb in the local repository" >&2; exit 1; }
		dpkg-deb -f "$deb" Recommends | tr ',' '\n' | sed 's/|.*//; s/(.*)//; s/ //g' | grep . \
			> config/package-lists/tetron-wm-$set-apps.list.chroot
	done
fi
# Server with firmware: the tetronos-firmware package (the wifi part is in tetronos-server
# already). The desktop gets it from tetronos-desktop.
if [ "$FIRMWARE" = all ]; then
	echo tetronos-firmware > config/package-lists/firmware.list.chroot
fi
export EDITION FIRMWARE
# A cached bootstrap with files of the host user (a chown before 2026-11-20 did that) would
# give / /etc /usr and thousands of files of the image to uid 1000, the live user: drop it,
# live-build bootstraps again. The Desktop work folder still had one from 2026-11-15.
OWNER=${HOST_UID:-1000}
if [ -d cache/bootstrap ] && [ -n "$(find cache/bootstrap -xdev -uid "$OWNER" -print -quit)" ]; then
	echo "cache/bootstrap has files of uid $OWNER: removing it, live-build bootstraps again" >&2
	rm -rf cache/bootstrap
fi
# Drop stage stamps, chroot and binary of an earlier build (the download cache stays).
lb clean
lb config
lb build
# Nothing in the image may belong to the host user (uid 1000 is the live user at boot).
BAD=$(find chroot -xdev -uid "$OWNER" -not -path 'chroot/home/*' | head -5)
[ -z "$BAD" ] || { echo "files of uid $OWNER in the image (bootstrap cache?):" >&2; echo "$BAD" >&2; exit 1; }
# No deb-src lines in the image (live-build adds them by default): apt update would fetch 100 MB of Sources indexes and
# build a 49 MB source cache on every machine, and a slow stick makes that minutes (found on the P1, 2026-11-21).
! grep -q '^deb-src' chroot/etc/apt/sources.list || { echo "deb-src lines in the image sources.list" >&2; exit 1; }
kill $HTTP_PID 2>/dev/null || true
python3 "$SRC/scripts/no_gui_check.py" binary/live/filesystem.packages "$SRC/config/gui-allowlist.txt"
mkdir -p "$OUTDIR"
ISO=$(ls -1 live-image-*.iso | head -1)
OUT="$OUTDIR/tetronos-$EDITION$SUFFIX-$(date +%Y%m%d)-amd64.iso"
# Never overwrite an earlier ISO: move a same-name one and its package list
# to out/archive with its old timestamp first.
if [ -e "$OUT" ]; then
	mkdir -p "$OUTDIR/archive"
	OLD="$OUTDIR/archive/$(basename "${OUT%.iso}")-$(date -r "$OUT" +%Y%m%d-%H%M%S)"
	mv "$OUT" "$OLD.iso"
	[ -e "${OUT%.iso}.packages" ] && mv "${OUT%.iso}.packages" "$OLD.packages"
	echo "archived earlier ISO to $OLD.iso"
fi
cp "$ISO" "$OUT"
cp binary/live/filesystem.packages "${OUT%.iso}.packages"
ls -l "$OUT"
sh "$SRC/scripts/out-report.sh" "$OUTDIR"
chown -R "${HOST_UID:-0}:${HOST_GID:-0}" "$OUTDIR"
# Not the live-build cache: its bootstrap tree seeds the next chroot, so a chown there put uid 1000 on
# / /etc /var /home and 4600 more files of every later ISO (found on the P1, 2026-11-20).
find "$WORK" -path "$WORK/cache" -prune -o -exec chown -h "${HOST_UID:-0}:${HOST_GID:-0}" {} +
# Last, after the ISO is in out/ and owned by the host user: fail when it is over its edition's size
# budget (Desktop 1.9 GiB, spec DesktopSizeBudget). The ISO stays for inspection.
python3 "$SRC/scripts/iso_size_check.py" "$OUT"
