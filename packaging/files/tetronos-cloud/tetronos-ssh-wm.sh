# TetronOS cloud image: an interactive SSH login with a terminal lands in tetron-wm.
# Sourced by login shells (bash, sh) from /etc/profile.d. Rules:
# - only an interactive ssh login with a terminal on stdin and stdout (ssh host cmd, scp,
#   sftp, rsync and Ansible never see it);
# - not nested (TETRON_WM_ACTIVE);
# - an existing session is reattached, one held by a dead connection is taken over (attach -d);
#   with no session, tetron-wm starts the daemon and a session;
# - no exec: detach or quit returns to a plain shell, so a broken desktop never locks you out.
# Off: touch ~/.config/tetron-wm/no-ssh-autostart (one user), touch /etc/tetron-wm/no-ssh-autostart
# (all users), or ssh -t host bash for one plain shell.
tetronos_ssh_wm() {
	[ -n "${SSH_CONNECTION:-}" ] && [ -t 0 ] && [ -t 1 ] || return 0
	case "$-" in *i*) ;; *) return 0 ;; esac
	case "${TERM:-dumb}" in dumb | "") return 0 ;; esac
	[ -z "${TETRON_WM_ACTIVE:-}" ] || return 0
	command -v tetron-wm >/dev/null 2>&1 || return 0
	cfg="${XDG_CONFIG_HOME:-$HOME/.config}/tetron-wm"
	[ -e "$cfg/no-ssh-autostart" ] || [ -e /etc/tetron-wm/no-ssh-autostart ] && return 0
	[ -x /usr/libexec/tetronos/cloud-banner ] && /usr/libexec/tetronos/cloud-banner
	if [ ! -e "$cfg/ssh-hint-shown" ]; then
		echo "tetron-wm: Ctrl+Space q detaches. touch ~/.config/tetron-wm/no-ssh-autostart turns this off."
		mkdir -p "$cfg" 2>/dev/null && : > "$cfg/ssh-hint-shown"
	fi
	# attach -d with no daemon prints an error and exits 0, so ask for the session first.
	if tetron-wm ls 2>/dev/null | grep -q '^default[[:space:]]'; then tetron-wm attach -d; else tetron-wm; fi
}
tetronos_ssh_wm
unset -f tetronos_ssh_wm 2>/dev/null || true
unset cfg
