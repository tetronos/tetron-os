#!/bin/sh
# Runs inside a fresh debian:trixie container. Mounts: /debs (built debs and tests.list).
export DEBIAN_FRONTEND=noninteractive
fail=0
ok()   { echo "  ok   $*"; }
bad()  { echo "  FAIL $*"; fail=1; }
check() { desc="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$desc"; else bad "$desc"; fi; }

# kmscon (tetronos-core) is only in trixie-backports: same source and pin as the ISO.
echo "deb http://deb.debian.org/debian trixie-backports main" > /etc/apt/sources.list.d/backports.list
cp /kmscon-backports.pref /etc/apt/preferences.d/kmscon-backports.pref
# Our kmscon (the local repository) wins over the backports one, as in the image (kmscon-tetronos.pref.binary).
printf 'Package: kmscon\nPin: origin ""\nPin-Priority: 700\n' > /etc/apt/preferences.d/kmscon-tetronos.pref
# CPU microcode and firmware (tetronos-desktop, tetronos-firmware) are in non-free-firmware and contrib, like on the ISO.
sed -i 's/^Components: main$/Components: main contrib non-free-firmware/' /etc/apt/sources.list.d/debian.sources
# Two firmware packages of tetronos-firmware ask to accept a licence; the ISO build answers them (config/common/preseed).
printf '%s\n' 'firmware-ivtv firmware-ivtv/license/accepted boolean true' 'firmware-ipw2x00 firmware-ipw2x00/license/accepted boolean true' | debconf-set-selections
apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends systemd >/dev/null 2>&1

while IFS='|' read -r name version smoke; do
	deb=$(ls /debs/${name}_${version}_*.deb 2>/dev/null | head -1)
	echo "== $name $version"
	[ -n "$deb" ] || { bad "deb not found"; continue; }
	if apt-get install -y -qq --no-install-recommends "$deb" >/tmp/apt.log 2>&1; then ok "apt install resolves Depends"; installed="$installed $name"
	else bad "apt install"; tail -5 /tmp/apt.log; continue; fi
	check "dpkg status ii" sh -c "dpkg -s $name | grep -q 'Status: install ok installed'"
	dpkg -L "$name" | while read -r f; do [ -d "$f" ] || [ -e "$f" ] || echo "missing $f"; done | grep -q . && bad "listed files exist" || ok "listed files exist"
	check "md5sums verify" dpkg --verify "$name"
	if [ -n "$smoke" ]; then
		out=$(sh -c "$smoke" 2>&1)
		# upstream prints a Debian "~" pre-release as "-" (vtium 0.1.0~alpha.12 says 0.1.0-alpha.12)
		v=${version%-*}
		echo "$out" | grep -qF -e "$v" -e "$(echo "$v" | tr '~' '-')" && ok "smoke: $smoke -> $out" || bad "smoke: $smoke -> $out"
	fi
	for u in $(dpkg -L "$name" | grep '^/usr/lib/systemd/system/.*\.service$'); do
		check "systemd-analyze verify $u" systemd-analyze verify --man=no "$u"
		# The cleanup of a leftover temporary ssh login must run at every boot: it is enabled on purpose
		# (and does nothing unless a state file is there).
		[ "$(basename "$u")" = tetronos-ssh-temp-cleanup.service ] ||
			check "unit not enabled by package" sh -c "! [ -e /etc/systemd/system/multi-user.target.wants/$(basename "$u") ]"
	done
	[ "$name" = tetron ] && {
		check "group tetron created" getent group tetron
		check "no /etc/tetron created at install" sh -c '! [ -e /etc/tetron ]'
		check "no identity created" sh -c '! [ -e /etc/tetron/secret_key ]'
	}
	[ "$name" = tetron-browser ] && {
		check "tetron-browser libraries all resolve" sh -c '! ldd /usr/lib/tetron-browser/tetron-browser /usr/lib/tetron-browser/*.so | grep -q "not found"'
		check "tetron-browser draws about:blank in a pty" sh -c 'cd /tmp && TERM=xterm-256color timeout 15 script -qfc "tetron-browser --no-sandbox about:blank" /dev/null </dev/null >cb.out 2>&1; grep -q "about:blank" cb.out'
		check "no carbonyl command" sh -c '! command -v carbonyl'
		check "twww runs tetron-browser" sh -c 'twww --version | grep -q "^tetron-browser "'
		check "tetron-browser profile in ~/.config/tetron-browser" sh -c 'test -d "$HOME/.config/tetron-browser/Default"'
	}
	[ "$name" = tetronos-branding ] && {
		for f in issue issue.net motd; do
			check "/etc/$f is TetronOS" grep -q TetronOS /etc/$f
			check "/etc/$f.debian kept" test -e /etc/$f.debian
		done
	}
	[ "$name" = tetronos-install ] && {
		check "installer grub menu is white on black, not blue" sh -c 'grep -q "menu_color_normal=white/black" /usr/sbin/tetronos-install && grep -q "menu_color_highlight=black/white" /usr/sbin/tetronos-install && ! grep -qi "blue" /usr/sbin/tetronos-install'
		check "installer logo theme has a black desktop colour" grep -q 'desktop-color: "#000000"' /usr/sbin/tetronos-install
	}
	[ "$name" = tetronos-base-config ] && {
		for d in Desktop Documents Downloads Pictures code; do check "/etc/skel/$d created" test -d /etc/skel/$d; done
		check "ping sysctl drop-in installed" grep -q '^net.ipv4.ping_group_range = 0 2147483647$' /usr/lib/sysctl.d/50-tetronos-ping.conf
		check "tetronos-ssh-temp installed and says off" sh -c 'tetronos-ssh-temp status | grep -qx off && tetronos-ssh-temp status --json | grep -q "\"on\":false"'
		check "ssh-temp cleanup unit enabled" test -e /etc/systemd/system/multi-user.target.wants/tetronos-ssh-temp-cleanup.service
		check "default target is multi-user" sh -c '[ "$(readlink /etc/systemd/system/default.target)" = /usr/lib/systemd/system/multi-user.target ]'
		check "ssh-temp cleanup at boot calls no systemctl and clears the state" sh -c 'd=$(mktemp -d); printf "#!/bin/sh\necho \"\$@\" >> $d/calls\n" > $d/systemctl; cp $d/systemctl $d/loginctl; chmod +x $d/systemctl $d/loginctl; mkdir -p /var/lib/tetronos/ssh-temp; printf "user=nosuchtest\ncreated=0\noldhash=\nwas_active=1\nwas_enabled=1\n" > /var/lib/tetronos/ssh-temp/state; PATH=$d:$PATH tetronos-ssh-temp cleanup; [ ! -e $d/calls ] && [ ! -e /var/lib/tetronos/ssh-temp/state ]'
		check "ssh-temp cleanup unit has a start timeout" grep -q '^TimeoutStartSec=30' /usr/lib/systemd/system/tetronos-ssh-temp-cleanup.service
		check "apt lean config installed" sh -c 'grep -q "^Dir::Cache::pkgcache \"\";" /etc/apt/apt.conf.d/90tetronos-lean && grep -q "^Acquire::Languages \"none\";" /etc/apt/apt.conf.d/90tetronos-lean'
		check "ssh-temp usage on a bad command" sh -c 'tetronos-ssh-temp bogus 2>&1 | grep -q usage'
	}
	[ "$name" = tetronos-live-config ] && {
		check "live-ssh-password writes no while an account has the live password" sh -c 'useradd -p "$(perl -e "print crypt(q(live), q(8A))")" livetest && /usr/libexec/tetronos/live-ssh-password >/dev/null && grep -q "^PasswordAuthentication no" /etc/ssh/sshd_config.d/40-tetronos-live-password.conf'
		check "live-ssh-password writes yes once no account has it" sh -c 'userdel livetest && /usr/libexec/tetronos/live-ssh-password >/dev/null && grep -q "^PasswordAuthentication yes" /etc/ssh/sshd_config.d/40-tetronos-live-password.conf'
		rm -f /etc/ssh/sshd_config.d/40-tetronos-live-password.conf
	}
	[ "$name" = tetronos-desktop-config ] && {
		check "polkit rules installed" test -f /usr/share/polkit-1/rules.d/50-tetronos-desktop.rules
	}
	[ "$name" = tetronos-apt-source ] && {
		check "keyring installed" test -s /usr/share/keyrings/tetronos-archive-keyring.gpg
		check "sources file is a conffile" sh -c "dpkg-query -W -f '\${Conffiles}' tetronos-apt-source | grep -q /etc/apt/sources.list.d/tetronos.sources"
		check "sources file trusts only its own keyring" grep -q '^Signed-By: /usr/share/keyrings/tetronos-archive-keyring.gpg$' /etc/apt/sources.list.d/tetronos.sources
		check "sources file names only the repo's architectures" grep -q '^Architectures: amd64 arm64$' /etc/apt/sources.list.d/tetronos.sources
		check "apt update verifies the tetronos repo" sh -c 'apt-get update 2>&1 | tee /tmp/aptu | grep -q "tetronos.github.io/apt stable InRelease" && ! grep -E "^(W|E):.*tetronos" /tmp/aptu'
		check "tetron available from the tetronos repo" sh -c 'apt-cache policy tetron | grep -q "tetronos.github.io/apt stable/main"'
	}
	[ "$name" = tetronos-console ] && {
		check "vtium@tty1 enabled" systemctl is-enabled vtium@tty1.service
		check "kmsconvt@tty1 not enabled (fallback only)" sh -c '! systemctl is-enabled kmsconvt@tty1.service'
		check "getty@tty1 disabled" sh -c '! systemctl is-enabled getty@tty1.service'
		check "vtium drop-in parses" systemd-analyze verify --man=no vtium@tty1.service
		# no systemd as pid 1 in the container: read the unit files, systemctl show can not load them
		check "vtium fails over to vtium-getty@" grep -qx "OnFailure=vtium-getty@%i.service" /usr/lib/systemd/system/vtium@.service
		# Before=display-manager.service with After=plymouth-quit-wait.service hangs a splash boot next to a display manager (patch 0002)
		check "vtium@ does not wait on the display manager" sh -c '! grep -q "^Before=.*display-manager\.service" /usr/lib/systemd/system/vtium@.service'
		check "vtium-getty@ runs the TetronOS fallback" grep -qx "ExecStart=/usr/libexec/tetronos/console-fallback %i" /usr/lib/systemd/system/vtium-getty@.service.d/10-tetronos-console.conf
		check "console-fallback parses" sh -n /usr/libexec/tetronos/console-fallback
		check "vtium-getty@ drop-in parses" systemd-analyze verify --man=no vtium-getty@tty1.service
		check "kmscon drop-in parses" systemd-analyze verify --man=no kmsconvt@tty1.service
		check "vtium.conf is valid" vtium check-config /etc/vtium/vtium.conf
		check "vtium.conf is a conffile" sh -c "dpkg-query -W -f '\${Conffiles}' tetronos-console | grep -q /etc/vtium/vtium.conf"
		check "profile.d hook parses" sh -n /etc/profile.d/tetronos-session.sh
		check "tetron-session falls back to a shell when tetron-wm ends" sh -c 'd=$(mktemp -d); printf "#!/bin/sh\nexit 0\n" > $d/tetron-wm; printf "#!/bin/sh\necho SHELLRAN\n" > $d/fakesh; chmod +x $d/tetron-wm $d/fakesh; PATH=$d:$PATH SHELL=$d/fakesh /usr/bin/tetron-session | grep -q SHELLRAN'
		check "profile.d hook is a conffile" sh -c "dpkg-query -W -f '\${Conffiles}' tetronos-console | grep -q tetronos-session.sh"
		check "batch.conf activates DejaVu Sans Mono" grep -qx /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf /etc/vtium/batch.conf
		check "batch.conf keeps vtium's own fonts" grep -q '^/usr/share/vtium/fonts/' /etc/vtium/batch.conf
		check "postinst again adds no duplicate" sh -c '/var/lib/dpkg/info/tetronos-console.postinst configure && [ $(grep -cx /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf /etc/vtium/batch.conf) = 1 ]'
	}
done < /debs/tests.list

# Remove and purge in reverse dependency order (tui depends on tetron).
for name in $(for n in $installed; do echo $n; done | tac); do
	echo "== remove/purge $name"
	check "dpkg -r" dpkg -r "$name"
	check "dpkg -P" dpkg -P "$name"
	check "files gone" sh -c "! dpkg -L $name"
	[ "$name" = tetronos-branding ] && {
		check "/etc/issue is Debian again" grep -q Debian /etc/issue
		check "/etc/motd is Debian again" grep -q Debian /etc/motd
		check "no diversions left" sh -c "! dpkg-divert --list tetronos-branding | grep -q ."
	}
	[ "$name" = tetronos-base-config ] && {
		check "empty /etc/skel folders removed" sh -c '! test -e /etc/skel/Desktop'
		check "default target link removed" sh -c '! test -e /etc/systemd/system/default.target'
	}
	[ "$name" = tetronos-apt-source ] && {
		check "sources file gone after purge" sh -c '! test -e /etc/apt/sources.list.d/tetronos.sources'
		check "keyring gone after purge" sh -c '! test -e /usr/share/keyrings/tetronos-archive-keyring.gpg'
	}
	[ "$name" = tetronos-console ] && {
		check "getty@tty1 enabled again" systemctl is-enabled getty@tty1.service
		check "vtium@tty1 not enabled" sh -c '! systemctl is-enabled vtium@tty1.service'
		check "autovt@tty1 alias to vtium removed" sh -c '! test -L /etc/systemd/system/autovt@tty1.service'
		check "kmsconvt@tty1 not enabled" sh -c '! systemctl is-enabled kmsconvt@tty1.service'
		check "batch.conf written by the package gone after purge" sh -c '! test -e /etc/vtium/batch.conf'
	}
done
[ $fail = 0 ] && echo "ALL PASS" || echo "FAILURES"
exit $fail
