# Start tetron-wm in a login shell on the tetron console. vtium and kmscon
# run the login on a pts, so the console is found by walking up to a vtium
# or kmscon process: every vtium VT (F3, and F4 and F5 for more users). A raw
# tty3 (vtium's own getty fallback) also counts; tty1, the rescue login, never.
# Never over ssh, never inside tetron-wm.
if [ -z "$TETRON_WM_ACTIVE" ] && [ -z "$SSH_CONNECTION" ] && [ -x /usr/bin/tetron-session ]; then
	_tw=0
	[ "$(tty)" = /dev/tty3 ] && _tw=1
	_p=$PPID
	while [ "$_tw" = 0 ] && [ "${_p:-0}" -gt 1 ]; do
		case "$(cat /proc/$_p/comm 2>/dev/null)" in vtium*|kmscon) _tw=1 ;; esac
		_p=$(awk '/^PPid:/{print $2}' /proc/$_p/status 2>/dev/null)
	done
	[ "$_tw" = 1 ] && { unset _tw _p; exec /usr/bin/tetron-session; }
	unset _tw _p
fi
