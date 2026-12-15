#!/bin/sh
# Runs inside a fresh debian:trixie container. Mounts: /debs (built debs for this arch).
# Installs tetronos-cloud from a local apt repository, with and without Recommends, and checks
# that nothing of the cloud image drop list is pulled in (simulated and real install).
export DEBIAN_FRONTEND=noninteractive
fail=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FAIL $*"; fail=1; }

apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends apt-utils >/dev/null 2>&1 || { echo "FAIL apt-utils"; exit 1; }
mkdir -p /repo && cp /debs/*.deb /repo/
(cd /repo && apt-ftparchive packages . > Packages && apt-ftparchive release . > Release)
echo "deb [trusted=yes] file:/repo ./" > /etc/apt/sources.list.d/tetronos-local.list
apt-get update -qq >/dev/null

# The drop list (PLAN section 13.3): sound, network manager and radios, bluetooth, power and display,
# storage UI, console and installer, firmware, voice, browsers, media, calendar, auto update, other editions.
DROP='^(pipewire.*|wireplumber|alsa-utils|rtkit|network-manager|wpasupplicant|iw|wireless-regdb|firmware-.*|bluez|upower|brightnessctl|udisks2|polkitd|ntfs-3g|exfatprogs|dosfstools|kmscon|vtium|tetronos-(core|server|desktop|suite|console|install|sound|storage|firmware|firmware-wifi)|fonts-dejavu-core|tetronos-nerd-font-symbols|console-setup|gpm|intel-microcode|amd64-microcode|tetron-(stt|ladybird|browser|appstore)|casttui|carbonyl|mpv|w3m|fbi|poppler-utils|mupdf-tools|khal|xclip|wl-clipboard|unattended-upgrades|chafa|veilid.*|tetron-veilid.*)$'

for rec in "--no-install-recommends" ""; do
	echo "== simulated install tetronos-cloud ${rec:-with Recommends}"
	if ! apt-get -s install $rec tetronos-cloud > /tmp/sim.log 2>&1; then bad "simulated install"; tail -5 /tmp/sim.log; continue; fi
	pulled=$(awk '$1 == "Inst" {print $2}' /tmp/sim.log)
	hit=$(echo "$pulled" | grep -E "$DROP")
	# The image build installs with --no-install-recommends (gate). With Recommends only noted:
	# tetron-tui Recommends xclip | wl-clipboard.
	if [ -z "$hit" ]; then ok "no drop list package"
	elif [ -n "$rec" ]; then bad "drop list packages pulled: $(echo $hit)"
	else echo "  note drop list packages pulled by Recommends (not a failure): $(echo $hit)"; fi
done

echo "== real install (no Recommends)"
if apt-get install -y -qq --no-install-recommends tetronos-cloud >/tmp/apt.log 2>&1; then ok "installed"; else bad "install"; tail -8 /tmp/apt.log; exit 1; fi
for f in /etc/profile.d/tetronos-ssh-wm.sh /usr/libexec/tetronos/cloud-banner /etc/tetron-wm/config.toml /etc/cloud/cloud.cfg.d/90-tetronos.cfg /usr/bin/tetron-wm; do
	[ -e "$f" ] && ok "$f" || bad "missing $f"
done
for dep in tetron tetron-tui tetron-wm tetronos-firstboot openssh-server cloud-init earlyoom systemd-zram-generator; do
	dpkg -s "$dep" 2>/dev/null | grep -q 'Status: install ok installed' && ok "$dep installed" || bad "$dep not installed"
done
left=$(dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 == "ii" {print $2}' | grep -E "$DROP")
[ -z "$left" ] && ok "no drop list package installed" || bad "installed: $(echo $left)"
echo "== profile block syntax in bash and dash"
bash -n /etc/profile.d/tetronos-ssh-wm.sh && dash -n /etc/profile.d/tetronos-ssh-wm.sh && ok "syntax" || bad "syntax"
echo "== purge"
apt-get purge -y -qq tetronos-cloud >/dev/null 2>&1 && ok "apt purge" || bad "apt purge"
[ ! -e /etc/profile.d/tetronos-ssh-wm.sh ] && ok "profile block removed" || bad "profile block left after purge"
[ $fail = 0 ] && echo "ALL PASS" || echo "FAILURES"
exit $fail
