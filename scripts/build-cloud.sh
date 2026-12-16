#!/bin/sh
# Build the TetronOS cloud image from a pinned Debian 13 genericcloud image:
# grow it, install tetronos-cloud from locally built debs in a chroot, seal it,
# write disk.raw in a .raw.tar.gz (Google Cloud, AWS), a .qcow2, the package list and SHA256SUMS.
# Usage: make cloud [ARCH=amd64] [VERSION=...]     (needs sudo, qemu-img, sgdisk, apt-ftparchive)
# The build runs on a host of the same architecture. EMULATE=1 builds another one
# through qemu-user (binfmt_misc, qemu-user-static): much slower.
# Outputs go to OUTDIR (default DO-NOT-COMMIT/cloud-images). A file that exists is moved to
# OUTDIR/archive with a time stamp, never overwritten. Work files live under build/cloud.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCH="${ARCH:-amd64}"
BASE_DATE="${BASE_DATE:-20261209-2687}"
BASE_URL="https://cloud.debian.org/images/cloud/trixie/$BASE_DATE"
BASE_QCOW="debian-13-genericcloud-$ARCH-$BASE_DATE.qcow2"
case "$ARCH" in
	amd64) BASE_SHA512=5edd7292735159fc16780bd3a4316e35a3efd1cfd0bf4f8696ebb59142c764d793a4b274bbae704c7cf63b8de8dc8bff03ac8ec2c4f6e1d5e7bd0d13607afb9b ;;
	arm64) BASE_SHA512=ecb250c842fa90a6053f0c7c6967e114337b49cd293d5cca2bf2ae2944de706b18d7f2f32f7b8ed54fb73357c14609c8dea4314f5a0c79b5cf6835bcf72a4911 ;;
	*) echo "unknown ARCH: $ARCH" >&2; exit 1 ;;
esac
[ "$ARCH" = "$(dpkg --print-architecture)" ] || [ -n "${EMULATE:-}" ] || { echo "ARCH=$ARCH needs a $ARCH host (or EMULATE=1); this host is $(dpkg --print-architecture)" >&2; exit 1; }
DISK_GB="${DISK_GB:-4}"
WORK="${WORKROOT:-$ROOT/build/cloud}/$ARCH"
OUTDIR="${OUTDIR:-$ROOT/DO-NOT-COMMIT/cloud-images}"
VERSION="${VERSION:-$(python3 -c "
import tomllib
p = next(p for p in tomllib.load(open('$ROOT/packaging/manifest.toml', 'rb'))['package'] if p['name'] == 'tetronos-cloud')
print(p['version'] + '-' + p['revision'])")}"
NAME="tetronos-cloud-$VERSION-$ARCH${TAG:+-$TAG}"
PKGS="tetron tetron-tui tetron-wm tetronos-branding tetronos-base-config tetronos-apt-source tetronos-firstboot tetronos-cloud"
M="$WORK/mnt"
LOOP=""

mkdir -p "$WORK" "$OUTDIR"
# Nothing is built if an output name is taken and archiving it fails; archive first.
archive() {
	[ -e "$1" ] || return 0
	mkdir -p "$OUTDIR/archive"
	mv "$1" "$OUTDIR/archive/$(basename "$1").$(date +%Y%m%d-%H%M%S)"
}

cleanup() {
	set +e
	sudo umount -R "$M" 2>/dev/null
	[ -n "$LOOP" ] && sudo losetup -d "$LOOP" 2>/dev/null
}
trap cleanup EXIT INT TERM

echo "== debs ($ARCH)"
rm -rf "$WORK/debs" && mkdir -p "$WORK/debs"
for p in $PKGS; do python3 "$ROOT/packaging/build.py" --arch "$ARCH" --only "$p" --out "$WORK/debs" >/dev/null; done
(cd "$WORK/debs" && apt-ftparchive packages . > Packages && apt-ftparchive release . > Release)

echo "== base image $BASE_QCOW"
if [ ! -f "$WORK/$BASE_QCOW" ]; then
	curl -fsSL -o "$WORK/$BASE_QCOW.part" "$BASE_URL/$BASE_QCOW"
	mv "$WORK/$BASE_QCOW.part" "$WORK/$BASE_QCOW"
fi
echo "$BASE_SHA512  $WORK/$BASE_QCOW" | sha512sum -c --quiet - || { echo "base image checksum mismatch: $WORK/$BASE_QCOW" >&2; exit 1; }

echo "== grow to ${DISK_GB} GB"
rm -f "$WORK/disk.raw"
qemu-img convert -f qcow2 -O raw "$WORK/$BASE_QCOW" "$WORK/disk.raw"
qemu-img resize -q -f raw "$WORK/disk.raw" "${DISK_GB}G"
sgdisk -e "$WORK/disk.raw" >/dev/null
# The root partition is partition 1 and the last one on disk: recreate it to the end of the disk.
info=$(sgdisk -i 1 "$WORK/disk.raw")
start=$(echo "$info" | awk '/^First sector:/ {print $3}')
code=$(echo "$info" | awk '/^Partition GUID code:/ {print $4}')
guid=$(echo "$info" | awk '/^Partition unique GUID:/ {print $4}')
pname=$(echo "$info" | sed -n "s/^Partition name: '\(.*\)'/\1/p")
later=$(sgdisk -p "$WORK/disk.raw" | awk -v s="$start" '$1 ~ /^[0-9]+$/ && $2 + 0 > s + 0 {print $1}')
[ -z "$later" ] || { echo "partition 1 is not the last partition (later: $later)" >&2; exit 1; }
sgdisk -d 1 -n "1:$start:0" -t "1:$code" -u "1:$guid" ${pname:+-c "1:$pname"} "$WORK/disk.raw" >/dev/null
LOOP=$(sudo losetup -fP --show "$WORK/disk.raw")
sudo e2fsck -fp "${LOOP}p1" >/dev/null
sudo resize2fs "${LOOP}p1" >/dev/null 2>&1

echo "== install tetronos-cloud"
mkdir -p "$M"
sudo mount "${LOOP}p1" "$M"
sudo mount "${LOOP}p15" "$M/boot/efi"
sudo mount --bind /dev "$M/dev"
sudo mount -t devpts devpts "$M/dev/pts"
sudo mount -t proc proc "$M/proc"
sudo mount -t sysfs sysfs "$M/sys"
sudo mkdir -p "$M/var/tmp/tetronos-repo"
sudo cp "$WORK"/debs/* "$M/var/tmp/tetronos-repo/"
# Services must not start in the chroot; the resolver is the host one, put back at the seal.
printf '#!/bin/sh\nexit 101\n' | sudo tee "$M/usr/sbin/policy-rc.d" >/dev/null
sudo chmod 0755 "$M/usr/sbin/policy-rc.d"
sudo mv "$M/etc/resolv.conf" "$M/etc/resolv.conf.image"
[ -s /run/systemd/resolve/resolv.conf ] && res=/run/systemd/resolve/resolv.conf || res=/etc/resolv.conf
sudo cp "$res" "$M/etc/resolv.conf"
sudo chroot "$M" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive IMG_VERSION="$VERSION" IMG_BASE="$BASE_DATE" sh -eu <<'CHROOT'
echo 'deb [trusted=yes] file:/var/tmp/tetronos-repo ./' > /etc/apt/sources.list.d/tetronos-local.list
apt-get update -q
apt-get install -y -q --no-install-recommends tetronos-cloud
# Decided 2026-12-11: no resident unattended-upgrades (saves 17 MB); the docs offer other update routes.
apt-get purge -y -q unattended-upgrades 2>/dev/null || true
apt-get autoremove --purge -y -q
# The tetron deb never enables its service (PACKAGING-006); the image does, as the ISO hook does.
systemctl enable tetron.service tetronos-firstboot.service
printf 'version=%s\nbase=%s\n' "$IMG_VERSION" "$IMG_BASE" > /etc/tetronos-cloud-image
dpkg-query -W -f '${Package}\t${Version}\t${Installed-Size}\n' | sort > /var/tmp/packages.tsv
for u in tetron tetronos-firstboot ssh cloud-init-main earlyoom; do echo "$u: $(systemctl is-enabled $u 2>&1)" >> /var/tmp/enabled.txt; done
CHROOT
cp "$M/var/tmp/packages.tsv" "$WORK/packages.tsv"
cp "$M/var/tmp/enabled.txt" "$WORK/enabled.txt"
cat "$WORK/enabled.txt"
grep -v ': enabled$' "$WORK/enabled.txt" && { echo "a required unit is not enabled" >&2; exit 1; }

echo "== seal"
sudo chroot "$M" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -eu <<'CHROOT'
rm -f /etc/apt/sources.list.d/tetronos-local.list /usr/sbin/policy-rc.d
rm -rf /var/tmp/tetronos-repo /var/tmp/packages.tsv /var/tmp/enabled.txt
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin
rm -f /etc/ssh/ssh_host_*
: > /etc/machine-id
rm -rf /var/lib/cloud/* /var/log/cloud-init* /var/lib/tetronos/firstboot.done /root/.bash_history /tmp/* /var/tmp/*
find /var/log -type f -exec truncate -s 0 {} +
rm -rf /var/log/journal/*
CHROOT
sudo rm -f "$M/etc/resolv.conf"
sudo mv "$M/etc/resolv.conf.image" "$M/etc/resolv.conf"
# The image must carry no identity of the build host or a running tetron daemon.
left=$(sudo find "$M/etc/ssh" "$M/var/lib/tetron" "$M/var/lib/cloud" -name 'ssh_host_*' -o -name 'identity*' -o -name 'instance' 2>/dev/null | head -3)
[ -z "$left" ] || { echo "image keeps an identity: $left" >&2; exit 1; }
[ ! -s "$M/etc/machine-id" ] || { echo "machine-id not empty" >&2; exit 1; }
sudo fstrim "$M/boot/efi" >/dev/null 2>&1 || true
sudo fstrim "$M" >/dev/null 2>&1 || true
sync
sudo umount -R "$M"
sudo e2fsck -fn "${LOOP}p1" >/dev/null
sudo losetup -d "$LOOP"; LOOP=""

echo "== outputs $OUTDIR/$NAME.*"
for e in raw.tar.gz qcow2 packages.tsv info.txt; do archive "$OUTDIR/$NAME.$e"; done
archive "$OUTDIR/$NAME.SHA256SUMS"
# Google Cloud wants disk.raw in an old GNU format tar.gz.
mv "$WORK/disk.raw" "$WORK/disk.raw.keep"; cp --sparse=always "$WORK/disk.raw.keep" "$WORK/disk.raw"
tar --format=oldgnu -Sczf "$OUTDIR/$NAME.raw.tar.gz" -C "$WORK" disk.raw
qemu-img convert -f raw -O qcow2 -c "$WORK/disk.raw" "$OUTDIR/$NAME.qcow2"
rm -f "$WORK/disk.raw" "$WORK/disk.raw.keep"
cp "$WORK/packages.tsv" "$OUTDIR/$NAME.packages.tsv"
{
	echo "version $VERSION"
	echo "arch $ARCH"
	echo "base $BASE_QCOW sha512 $BASE_SHA512"
	echo "disk ${DISK_GB} GB"
	echo "built $(date -u +%Y-%m-%dT%H:%MZ) from $(git -C "$ROOT" rev-parse --short HEAD)"
	cat "$WORK/enabled.txt"
grep -v ': enabled$' "$WORK/enabled.txt" && { echo "a required unit is not enabled" >&2; exit 1; }
} > "$OUTDIR/$NAME.info.txt"
(cd "$OUTDIR" && sha256sum "$NAME.raw.tar.gz" "$NAME.qcow2" "$NAME.packages.tsv" "$NAME.info.txt" > "$NAME.SHA256SUMS")
python3 "$ROOT/scripts/cloud_size_check.py" "$OUTDIR/$NAME"
echo "done: $OUTDIR/$NAME.*"
