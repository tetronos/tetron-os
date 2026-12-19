#!/usr/bin/env python3
"""Boot the TetronOS cloud image in QEMU with a NoCloud seed and assert what the plan (phase 3) says.

Usage: tests/cloud-image.py IMAGE.qcow2 [--arch arm64] [--mem 896] [--smp 1] [--disk 6G] [--invite FILE] [--keep] [--stay]
  IMAGE   the qcow2 from `make cloud` (never changed: a throwaway overlay is booted)
  --invite FILE  a real mesh invite for the join check (a mesh action: the caller decides);
                 without it a fake invite checks that the file is consumed and the shell stays reachable
Boots UEFI (OVMF, or AAVMF for arm64) like the clouds. Needs kvm, qemu, xorriso, ssh.
--arch arm64 on an x86 host runs under emulation: slow, with every wait six times longer. Work dir: DO-NOT-COMMIT/work/cloud-image/<stamp>.
Exit 0 when every check passes. Output is the log: PASS/FAIL lines and the memory numbers."""
import argparse, fcntl, os, pty, struct, termios, re, select, shutil, signal, socket, subprocess, sys, tempfile, time

ap = argparse.ArgumentParser()
ap.add_argument("image", nargs="?"); ap.add_argument("--mem", default="896"); ap.add_argument("--smp", default="1")
ap.add_argument("--disk", default="6G"); ap.add_argument("--invite"); ap.add_argument("--keep", action="store_true")
ap.add_argument("--host", help="test an existing VM at this address (no QEMU): needs --key and --hostname")
ap.add_argument("--key"); ap.add_argument("--hostname")
ap.add_argument("--arch", default="amd64", choices=("amd64", "arm64"))
ap.add_argument("--stay", action="store_true", help="leave the VM running at the end and print how to log in")
a = ap.parse_args()
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
stamp = time.strftime("%Y%m%d-%H%M%S")
w = f"{root}/DO-NOT-COMMIT/work/cloud-image/{stamp}"; os.makedirs(w)
HOST = a.hostname or "cloudtest"; USER = "tester"; ADDR = a.host or "127.0.0.1"; ISO_ID = f"i-test-{stamp}"
fails = []
EMU = a.arch != {"x86_64": "amd64", "aarch64": "arm64"}.get(os.uname().machine) and not a.host
SLOW = 6 if EMU else 1
CODE, VARS = (("/usr/share/AAVMF/AAVMF_CODE.fd", "/usr/share/AAVMF/AAVMF_VARS.fd") if a.arch == "arm64" else
              ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"))

def check(name, ok, out=""):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        fails.append(name)
        if out: print("     " + out.strip()[-700:].replace("\n", "\n     "), flush=True)

# --- seed
if a.host:
    KEY, port = a.key, 22
else:
    KEY = f"{w}/key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", f"{w}/key"], check=True)
    pub = open(f"{w}/key.pub").read().strip()
    invite = open(a.invite).read().strip() if a.invite else "FAKE-INVITE-NOT-A-REAL-KEY"
    open(f"{w}/user-data", "w").write(f"""#cloud-config
    users:
      - name: {USER}
        sudo: ALL=(ALL) NOPASSWD:ALL
        shell: /bin/bash
        ssh_authorized_keys:
          - {pub}
    write_files:
      - path: /etc/tetron/pending-invite
        permissions: '0600'
        content: |
          {invite}
    """)
    open(f"{w}/meta-data", "w").write(f"instance-id: {ISO_ID}\nlocal-hostname: {HOST}\n")
    subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-o", f"{w}/seed.iso", "-V", "cidata", "-J", "-r",
                    f"{w}/user-data", f"{w}/meta-data"], check=True)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", os.path.abspath(a.image),
                    f"{w}/disk.qcow2", a.disk], check=True)
    shutil.copy(VARS, f"{w}/vars.fd")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()

def boot():
    cpu = ["-accel", "tcg", "-cpu", "max,pauth-impdef=on"] if EMU else ["-enable-kvm", "-cpu", "host"]
    if a.arch == "arm64": cpu = ["qemu-system-aarch64", "-machine", "virt", *cpu]
    else: cpu = ["qemu-system-x86_64", *cpu]
    return subprocess.Popen([*cpu, "-m", a.mem, "-smp", a.smp,
        "-drive", f"if=pflash,format=raw,readonly=on,file={CODE}",
        "-drive", f"if=pflash,format=raw,file={w}/vars.fd",
        "-drive", f"file={w}/disk.qcow2,if=virtio,format=qcow2",
        "-drive", f"file={w}/seed.iso,if=virtio,format=raw,readonly=on",
        "-nic", f"user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:{port}-:22",
        "-display", "none", "-serial", f"file:{w}/console.log"])

SSH = ["ssh", "-i", KEY, "-p", str(port), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
       "-o", "LogLevel=ERROR", "-o", f"ConnectTimeout={5 * SLOW}", "-o", "IdentitiesOnly=yes"]

def ssh(cmd, timeout=60, user=USER):
    r = subprocess.run(SSH + ["-o", "BatchMode=yes", f"{user}@{ADDR}", cmd], capture_output=True, text=True, timeout=timeout * SLOW)
    return r.returncode, r.stdout + r.stderr

def wait_ssh(timeout=240):
    end = time.time() + timeout * SLOW
    while time.time() < end:
        try:
            rc, out = ssh("true", 15)
            if rc == 0: return True
        except subprocess.TimeoutExpired: pass
        time.sleep(3)
    return False

class Tty:
    """ssh -tt on a pty, like a person at a terminal."""
    def __init__(self, extra=()):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))  # a real terminal has a size
            os.execvp("ssh", SSH + ["-tt", *extra, f"{USER}@{ADDR}"])
        self.buf = ""
    def read(self, secs):
        end = time.time() + secs * SLOW
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.3)
            if r:
                try: d = os.read(self.fd, 65536)
                except OSError: return
                if not d: return
                self.buf += d.decode(errors="replace")
    def send(self, t): os.write(self.fd, t.encode())
    def drop(self):  # a dropped link: the client dies, the server side may linger
        os.kill(self.pid, signal.SIGKILL); os.waitpid(self.pid, 0)

q = None if a.host else boot()
try:
    up = wait_ssh()
    check("boots and SSH key login works as the cloud-init user", up, "" if a.host else open(f"{w}/console.log", errors="replace").read()[-600:])
    if not up: raise SystemExit(1)
    rc, out = subprocess.run(SSH + ["-o", "PreferredAuthentications=password", "-o", "PubkeyAuthentication=no",
        "-o", "BatchMode=yes", f"{USER}@{ADDR}", "true"], capture_output=True, text=True).returncode, ""
    check("SSH password login is refused", rc != 0)
    rc, out = ssh("df -B1 --output=size / | tail -1"); size = int(out.split()[0]) if rc == 0 else 0
    check("root disk grew to the seed disk size (> 5 GB)", size > 5 * 10**9, out)
    rc, out = ssh("hostname"); check("hostname equals the metadata hostname", out.strip() == HOST, out)
    rc, out = ssh("systemctl is-active tetron.service; systemctl show -p Result,ExecMainStatus tetronos-firstboot.service; ls /var/lib/tetronos/")
    check("tetron daemon is active", out.startswith("active"), out)
    for _ in range(120 * SLOW):  # a fake invite is tried for 240 s
        rc, out = ssh("systemctl is-active tetronos-firstboot.service; systemctl show -p Result tetronos-firstboot.service")
        if "activating" not in out: break
        time.sleep(3)
    check("firstboot ran and succeeded", "Result=success" in out, out)
    rc, out = ssh("sudo test ! -e /etc/tetron/pending-invite && echo gone")
    check("the invite file was consumed (deleted)", "gone" in out, out)
    rc, out = ssh("tetron status 2>&1")
    check("the user is the tetron operator (tetron status without sudo)", rc == 0 and "tetron" in out, out)
    if a.invite or a.host:
        check("real invite: joined a mesh", re.search(r"^\s*network \S+", out, re.M) is not None, out)
    else:
        rc, out2 = ssh("sudo journalctl -u tetronos-firstboot -b --no-pager | tail -5")
        print("     (fake invite) firstboot journal: " + out2.strip().replace("\n", "\n     "), flush=True)
    rc, out = ssh("sudo journalctl -k --no-pager | grep -ci 'out of memory\\|oom'"); check("no OOM in the kernel log", out.strip() == "0", out)

    # interactive login lands in tetron-wm; a dropped link reattaches
    t = Tty(); t.read(15)
    rc, out = ssh("pgrep -u tester -c -x tetron-wm; tetron-wm ls 2>&1 | head -5")
    check("interactive ssh -tt starts tetron-wm", rc == 0 and int(out.split()[0]) >= 2, out + "\n" + t.buf[-300:])
    check("the mesh banner and first-run hint are shown", "tetron" in t.buf and "Ctrl+Space" in t.buf, t.buf[-500:])
    t.drop(); time.sleep(3)
    t2 = Tty(); t2.read(8)
    rc, out = ssh("tetron-wm ls 2>&1 | head -5; pgrep -u tester -c -x tetron-wm")
    check("a second login reattaches to the same session (one daemon)", rc == 0, out)
    rc, out = ssh("pgrep -u tester -f 'tetron-wm.*--daemon' -c"); check("exactly one tetron-wm daemon", out.strip() == "1", out)
    t2.drop()
    # no tty: untouched
    t0 = time.time(); rc, out = ssh("echo plain"); check("ssh host cmd is untouched (no tty)", out == "plain\n" and time.time() - t0 < 5 * SLOW, out)
    open(f"{w}/payload", "w").write("scp-ok\n")
    r = subprocess.run(["scp", "-i", KEY, "-P", str(port), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR", f"{w}/payload", f"{USER}@{ADDR}:/tmp/payload"], capture_output=True, text=True)
    rc, out = ssh("cat /tmp/payload"); check("scp is untouched", r.returncode == 0 and out == "scp-ok\n", r.stderr + out)
    # off switch
    ssh("tetron-wm kill >/dev/null 2>&1; sleep 2; mkdir -p ~/.config/tetron-wm && touch ~/.config/tetron-wm/no-ssh-autostart")
    t3 = Tty(); t3.read(8); t3.send("echo SHELL_$((20+22))\n"); t3.read(3)
    rc, out = ssh("pgrep -u tester -c -x tetron-wm")
    check("off switch: plain shell, no tetron-wm", "SHELL_42" in t3.buf and out.strip() == "0", t3.buf[-300:] + out)
    t3.send("exit\n"); t3.read(2); t3.drop() if False else None
    ssh("rm -f ~/.config/tetron-wm/no-ssh-autostart")
    # memory with the session up
    t4 = Tty(); t4.read(10)
    rc, out = ssh("awk '/MemTotal|MemAvailable/ {printf \"%s %d MB  \", $1, $2/1024}' /proc/meminfo; free -m | awk '/Swap/ {print \"swap used\", $3, \"MB\"}'")
    print("     memory with tetron-wm attached: " + out.strip(), flush=True)
    avail = int(re.search(r"MemAvailable: (\d+)", out).group(1)) if "MemAvailable" in out else 0
    check("at least 300 MB available with the session attached", avail >= 300, out)
    t4.drop()

    # second boot
    ssh("sudo systemctl reboot >/dev/null 2>&1 || true")
    time.sleep(15 * SLOW)
    check("reboots and SSH works again", wait_ssh(), "" if a.host else open(f"{w}/console.log", errors="replace").read()[-400:])
    rc, out = ssh("hostname; sudo journalctl -u tetronos-firstboot -b --no-pager | grep -c 'Starting'; cloud-init status 2>&1 | head -2; sudo test -e /var/lib/tetronos/firstboot.done && echo stamp")
    check("second boot: same hostname, firstboot does not run again, stamp present",
          out.startswith(HOST) and "\n0\n" in out and "stamp" in out, out)
    rc, out = ssh("sudo journalctl -k --no-pager | grep -ci 'out of memory\\|oom'"); check("no OOM after the second boot", out.strip() == "0", out)
finally:
    if a.stay and q is not None:
        print(f"VM left running (pid {q.pid}). Login: ssh -i {w}/key -p {port} -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null {USER}@127.0.0.1", flush=True)
        print(f"Stop it: kill {q.pid}", flush=True)
        a.keep = True
    elif q is not None and q.poll() is None:
        try: ssh("sudo systemctl poweroff >/dev/null 2>&1 || true", 10)
        except Exception: pass
        try: q.wait(timeout=30 * SLOW)
        except subprocess.TimeoutExpired: q.kill(); q.wait()
    if not a.keep:
        for f in ("disk.qcow2", "vars.fd"): os.path.exists(f"{w}/{f}") and os.remove(f"{w}/{f}")
print(f"{'FAIL' if fails else 'PASS'}: {len(fails)} failed: {fails}  (work dir {w})", flush=True)
sys.exit(1 if fails else 0)
