#!/usr/bin/env python3
"""The vtium console in a VM, live medium, install, installed system, fallback and upgrade
(spec TetronosConsoleLayout: F1 rescue getty, F3 vtium, F4 and F5 vtium on demand).
Usage: packaging/tests/vm-console.py ISO OLD_CONSOLE_DEB NEW_CONSOLE_DEB
  ISO      a live ISO with tetronos-console 0.15.0-6 or later (vtium on tty3)
  OLD/NEW  tetronos-console .debs for the upgrade step (0.15.0-5 vtium on tty1, 0.15.0-6 tty3)
Steps: 1. live boot (BIOS): vtium@tty3 with the live autologin and shown at boot, tetron-wm
running, kmscon idle, getty on tty1; tetronos-install --autologin to a virtio disk. 2. installed
boot (UEFI): the same with the installed autologin, no live drop-ins; F1 stays getty after a
switch there, F4 starts vtium. 3. fallback: vtium fails to start, kmscon takes tty3. 4. upgrade:
the system put back on 0.15.0-5 (vtium on tty1 with the autologin, rebooted), then 0.15.0-6
installed and rebooted: vtium on tty3 with the autologin carried over, getty on tty1.
Screenshots of each boot: WORK/*.png. Work dir: DO-NOT-COMMIT/work/vm-console. Needs kvm, qemu,
OVMF, mke2fs."""
import json, os, re, shutil, socket, subprocess, sys, time

iso, old, new = (os.path.abspath(a) for a in sys.argv[1:4])
here = os.path.dirname(os.path.abspath(__file__))
w = os.path.abspath(os.path.join(here, "..", "..", "DO-NOT-COMMIT", "work", "vm-console"))
os.makedirs(w, exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M%S")
disk, carry, vars_ = (f"{w}/{n}-{stamp}" for n in ("disk.qcow2", "carry.raw", "vars.fd"))
subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "16G"], check=True)
d = f"{w}/carry-{stamp}"; os.makedirs(d)
shutil.copy(old, f"{d}/old.deb"); shutil.copy(new, f"{d}/new.deb")
open(f"{d}/pw", "w").write("m7pass\n")
subprocess.run(["mke2fs", "-q", "-t", "ext4", "-L", "carry", "-d", d, carry, "32M"], check=True); shutil.rmtree(d)
shutil.copy("/usr/share/OVMF/OVMF_VARS_4M.fd", vars_)

fails = []
def check(name, ok, out=""):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        fails.append(name)
        if out: print("     " + out[-500:].replace("\n", "\n     "), flush=True)

class VM:
    def __init__(self, tag, live, uefi):
        self.tag, self.sock, self.qmps = tag, f"{w}/ser-{tag}-{stamp}.sock", f"{w}/qmp-{tag}-{stamp}.sock"
        self.log = open(f"{w}/serial-{tag}-{stamp}.log", "w")
        fw = ["-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
              "-drive", f"if=pflash,format=raw,file={vars_}"] if uefi else []
        boot = ["-drive", f"file={iso},media=cdrom,readonly=on", "-boot", "d"] if live else []
        self.q = subprocess.Popen(["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", "2048", "-smp", "2", *fw, *boot,
            "-drive", f"file={disk},format=qcow2,if=virtio", "-drive", f"file={carry},format=raw,if=virtio",
            "-device", "virtio-vga", "-display", "none", "-nic", "user,model=virtio-net-pci",
            "-serial", f"unix:{self.sock},server=on,wait=off", "-qmp", f"unix:{self.qmps},server=on,wait=off"])
        for _ in range(100):
            if os.path.exists(self.sock) and os.path.exists(self.qmps): break
            time.sleep(0.2)
        self.s = socket.socket(socket.AF_UNIX); self.s.connect(self.sock); self.s.settimeout(1)
        self.buf, self.n = "", 0
    def expect(self, rx, timeout):
        end = time.time() + timeout
        while time.time() < end:
            m = re.search(rx, self.buf)
            if m:
                out, self.buf = self.buf[:m.end()], self.buf[m.end():]; return out
            try:
                b = self.s.recv(65536).decode(errors="replace"); self.buf += b; self.log.write(b); self.log.flush()
            except socket.timeout: pass
        raise SystemExit(f"{self.tag}: timeout waiting for {rx!r}; tail: {self.buf[-400:]!r}")
    def send(self, t): self.s.sendall(t.encode())
    def login(self, user, pw):
        self.expect(r"login: ", 300); self.send(user + "\n"); self.expect(r"Password:", 20); self.send(pw + "\n")
        self.expect(r"\$ ", 60); self.run("export TERM=dumb SYSTEMD_PAGER= SYSTEMD_COLORS=0")
        # the installed user's sudo asks the password (the live user's does not): cache it for this tty
        if user != "tetronos": self.run(f"echo {pw} | sudo -S -v 2>/dev/null")
    def run(self, cmd, timeout=60):
        self.n += 1; tag = f"M{self.n}X"
        self.send(f"{cmd}; echo {tag}$?\n")
        out = self.expect(tag + r"\d+\r", timeout)
        rc = int(re.search(tag + r"(\d+)\r", out).group(1)); self.expect(r"\$ ", 10)
        if os.environ.get("V"): print("---", cmd[:70], "\n", out[-600:], flush=True)
        return rc, out
    def qmp(self, cmd):
        s = socket.socket(socket.AF_UNIX); s.connect(self.qmps); f = s.makefile("rw")
        f.readline(); f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n"); f.flush(); f.readline()
        f.write(json.dumps(cmd) + "\n"); f.flush()
        while True:
            r = json.loads(f.readline())
            if "return" in r or "error" in r: s.close(); return r
    def shot(self, name):
        p = f"{w}/{name}-{stamp}.png"
        self.qmp({"execute": "screendump", "arguments": {"filename": p, "format": "png"}}); print("screenshot", p, flush=True)
    def poweroff(self):
        self.send("sudo systemctl poweroff\n")
        try: self.q.wait(timeout=120)
        except subprocess.TimeoutExpired: self.q.kill(); self.q.wait()
    def kill(self):
        if self.q.poll() is None: self.q.kill(); self.q.wait()

def state(vm, unit):
    _, out = vm.run(f"echo S=$(systemctl is-active {unit})/$(systemctl is-enabled {unit} 2>/dev/null)")
    return re.search(r"S=(\S+)\r", out).group(1)

def wm_running(vm, timeout=60):
    """tetron-wm on tty3 under the console, started by the autologin."""
    for _ in range(timeout // 5):
        rc, _ = vm.run("pgrep -x tetron-wm >/dev/null")
        if rc == 0: return True
        time.sleep(5)
    return False

def active_vt(vm):
    _, out = vm.run("echo A=$(cat /sys/class/tty/tty0/active)")
    return re.search(r"A=(\S+)\r", out).group(1)

def console_checks(vm, where, autologin_dropin):
    check(f"{where}: vtium@tty3 active and enabled", state(vm, "vtium@tty3") == "active/enabled")
    check(f"{where}: vtium@tty1 not active", state(vm, "vtium@tty1").startswith("inactive"))
    check(f"{where}: kmsconvt@tty3 not active, not enabled", state(vm, "kmsconvt@tty3").startswith("inactive/disabled"))
    check(f"{where}: getty@tty1 active (rescue login)", state(vm, "getty@tty1") == "active/enabled")
    check(f"{where}: tty3 shown at boot", active_vt(vm) == "tty3")
    rc, out = vm.run(f"systemctl cat vtium@tty3 | grep -c '{autologin_dropin}'")
    check(f"{where}: vtium@tty3 has the autologin drop-in {autologin_dropin}", rc == 0, out)
    check(f"{where}: tetron-wm runs on tty3 after the autologin", wm_running(vm))
    # The client on the console, not the apphost user service (no TERM), which can have the lowest PID.
    rc, out = vm.run("for p in $(pgrep -x tetron-wm); do echo \"$p $(tr '\\0' ' ' < /proc/$p/cmdline) $(tr '\\0' '\\n' < /proc/$p/environ | grep ^TERM=)\"; done")
    check(f"{where}: tetron-wm TERM=xterm-vtium", "TERM=xterm-vtium" in out, out)
    rc, out = vm.run("pgrep -x kmscon >/dev/null"); check(f"{where}: no kmscon process", rc != 0)

try:
    # 1. live, BIOS
    vm = VM("live", live=True, uefi=False)
    time.sleep(8)
    vm.qmp({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": "ret"}]}})
    vm.login("tetronos", "tetronos")
    time.sleep(15); vm.shot("1-live")
    console_checks(vm, "live", "tetronos-autologin.conf")
    vm.run("sudo mkdir -p /carry && sudo mount /dev/vdb /carry")
    rc, out = vm.run("sudo tetronos-install --user m7 --password-file /carry/pw --autologin --yes /dev/vda 2>&1 | tail -5", 1800)
    check("live: tetronos-install --autologin to /dev/vda", rc == 0 and "rror" not in out, out)
    vm.run("sudo umount /carry")
    vm.poweroff(); vm.kill()

    # 2. installed, UEFI
    vm = VM("installed", live=False, uefi=True)
    vm.login("m7", "m7pass")
    time.sleep(15); vm.shot("2-installed")
    console_checks(vm, "installed", "autologin.conf")
    rc, out = vm.run("ls /usr/lib/systemd/system/vtium@tty3.service.d/tetronos-autologin.conf /usr/lib/systemd/system/kmsconvt@tty3.service.d/tetronos-autologin.conf 2>&1")
    check("installed: no live autologin drop-ins", rc != 0, out)
    rc, out = vm.run("test -f /etc/systemd/system/kmsconvt@tty3.service.d/autologin.conf")
    check("installed: kmscon fallback autologin drop-in present", rc == 0)
    rc, out = vm.run("readlink /etc/systemd/system/autovt@tty3.service")
    check("installed: autovt@tty3 alias points to vtium@.service", "vtium@.service" in out, out)
    rc, out = vm.run("readlink /etc/systemd/system/autovt@tty1.service")
    check("installed: no autovt@tty1 link", rc != 0, out)
    # F1 is the rescue getty even after a switch there (logind must not hand tty1 to vtium). VT
    # switches go through logind: chvt comes with kbd, which the Server ISO does not install.
    vm.run("sudo busctl call org.freedesktop.login1 /org/freedesktop/login1/seat/seat0 org.freedesktop.login1.Seat SwitchTo u 1"); time.sleep(5); vm.shot("2-installed-f1")
    check("installed: F1 shows getty@tty1", state(vm, "getty@tty1") == "active/enabled" and active_vt(vm) == "tty1")
    rc, out = vm.run("pgrep -af vtium | grep -c -- '--vt=tty1'")
    check("installed: no vtium on tty1 after the switch", rc != 0, out)
    # F4: logind starts vtium there when someone switches to it (a second user).
    vm.run("sudo busctl call org.freedesktop.login1 /org/freedesktop/login1/seat/seat0 org.freedesktop.login1.Seat SwitchTo u 4")
    ok = False
    for _ in range(12):
        if state(vm, "vtium@tty4").startswith("active"): ok = True; break
        time.sleep(5)
    check("installed: F4 starts vtium@tty4 on demand", ok)
    if ok: time.sleep(5); vm.shot("2-installed-f4")
    vm.run("sudo busctl call org.freedesktop.login1 /org/freedesktop/login1/seat/seat0 org.freedesktop.login1.Seat SwitchTo u 3")
    rc, out = vm.run("grep -E '^[[:space:]]*hwaccel[[:space:]]*=[[:space:]]*(on|true|yes)' /etc/vtium/vtium.conf")
    check("installed: vtium hwaccel not on (GPU opt-in only)", rc != 0, out)

    # 3. fallback: vtium can not start, kmscon takes tty3; tty1 stays getty
    vm.run("sudo mount --bind /bin/false /usr/bin/vtium && sudo systemctl restart vtium@tty3.service; true", 60)
    ok = False
    for _ in range(18):
        if state(vm, "kmsconvt@tty3").startswith("active"): ok = True; break
        time.sleep(5)
    check("fallback: kmsconvt@tty3 starts when vtium fails", ok)
    if ok: time.sleep(10); vm.shot("3-fallback")
    check("fallback: tetron-wm runs again under kmscon", wm_running(vm, 90))
    check("fallback: getty@tty1 still active", state(vm, "getty@tty1").startswith("active"))
    vm.run("sudo umount /usr/bin/vtium")

    # 4. upgrade: back to 0.15.0-5 (vtium on tty1, as an installed v0.15.14 system has it, with the
    # installer's autologin in vtium@tty1.service.d), reboot, then 0.15.0-6.
    vm.run("sudo mkdir -p /carry && sudo mount /dev/vdb /carry")
    # 0.15.0-5 alone would leave the tty3 layout enabled (a downgrade runs no postrm remove): undo it
    # first, so the state is what a 0.15.0-5 install has.
    W = "/etc/systemd/system"
    vm.run(f"sudo systemctl disable vtium@tty3.service tetron-console-switch-to-tty3.service; sudo rm -f {W}/autovt@tty3.service {W}/autovt@tty4.service {W}/autovt@tty5.service; "
           f"for u in vtium kmsconvt; do sudo mkdir -p {W}/$u@tty1.service.d && sudo mv {W}/$u@tty3.service.d/autologin.conf {W}/$u@tty1.service.d/ && sudo rmdir {W}/$u@tty3.service.d; done; "
           "sudo dpkg -i /carry/old.deb 2>&1 | tail -2", 300)
    check("upgrade: 0.15.0-5 enables vtium@tty1", state(vm, "vtium@tty1").endswith("enabled"))
    vm.run("sudo umount /carry"); vm.send("sudo systemctl reboot\n")
    vm.login("m7", "m7pass")
    check("upgrade: on 0.15.0-5 vtium runs tty1", state(vm, "vtium@tty1") == "active/enabled")
    check("upgrade: on 0.15.0-5 vtium@tty3 not active", state(vm, "vtium@tty3").startswith("inactive"))
    vm.run("sudo mount /dev/vdb /carry")
    rc, out = vm.run("sudo dpkg -i /carry/new.deb 2>&1 | tail -3", 300)
    check("upgrade: 0.15.0-6 installs over 0.15.0-5", rc == 0, out)
    check("upgrade: the notice names Ctrl+Alt+F3", "Ctrl+Alt+F3" in out, out)
    check("upgrade: running vtium@tty1 session untouched until reboot", state(vm, "vtium@tty1").startswith("active/"))
    check("upgrade: vtium@tty3 enabled for the next boot", state(vm, "vtium@tty3").endswith("/enabled"))
    vm.run("sudo umount /carry"); vm.send("sudo systemctl reboot\n")
    vm.login("m7", "m7pass")
    time.sleep(15); vm.shot("4-upgraded")
    console_checks(vm, "upgraded", "autologin.conf")
    rc, out = vm.run("dpkg --compare-versions $(dpkg-query -W -f '${Version}' tetronos-console) ge 0.15.0-4")
    if rc == 0:
        rc, out = vm.run("sudo journalctl -b -u vtium@tty3 --no-pager | grep 'cell size' | tail -1")
        check("upgraded: vtium text the size of kmscon's (cell 7x14, DejaVu Sans Mono 14)", "cell size 7x14" in out, out)
        time.sleep(5); vm.shot("5-kmscon-size")
    vm.poweroff()
finally:
    try: vm.kill()
    except NameError: pass
print(f"{'FAIL' if fails else 'PASS'}: {len(fails)} failed: {fails}", flush=True)
sys.exit(1 if fails else 0)
