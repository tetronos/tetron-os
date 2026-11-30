#!/usr/bin/env python3
"""tetronos-sound in a VM: an installed TetronOS Server (no sound) with an emulated Intel HDA card; the
logged-in user installs tetronos-sound with apt and, without logging in again, wpctl shows the card's sink.
Usage: packaging/tests/vm-sound.py DISK USER PASSWORD DEB
  DISK  an installed server disk (qcow2; run on a throwaway overlay, the disk is not changed), e.g. the
        disk of packaging/tests/vm-console.py; DEB the tetronos-sound .deb. Needs kvm, qemu, network.
Work dir: DO-NOT-COMMIT/work/vm-sound."""
import os, re, shutil, socket, subprocess, sys, time

disk, user, pw, deb = sys.argv[1], sys.argv[2], sys.argv[3], os.path.abspath(sys.argv[4])
here = os.path.dirname(os.path.abspath(__file__))
w = os.path.abspath(os.path.join(here, "..", "..", "DO-NOT-COMMIT", "work", "vm-sound")); os.makedirs(w, exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M%S")
top, carry, sock = (f"{w}/{n}-{stamp}" for n in ("top.qcow2", "carry.raw", "ser.sock"))
subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", os.path.abspath(disk), top], check=True)
d = f"{w}/carry-{stamp}"; os.makedirs(d); shutil.copy(deb, d)
subprocess.run(["mke2fs", "-q", "-t", "ext4", "-L", "carry", "-d", d, carry, "32M"], check=True); shutil.rmtree(d)
q = subprocess.Popen(["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", "2048", "-smp", "2",
    "-drive", f"file={top},format=qcow2,if=virtio", "-drive", f"file={carry},format=raw,if=virtio",
    "-audiodev", "none,id=snd", "-device", "intel-hda", "-device", "hda-duplex,audiodev=snd",
    "-device", "virtio-vga", "-display", "none", "-nic", "user,model=virtio-net-pci",
    "-serial", f"unix:{sock},server=on,wait=off"])
fails = []
def check(name, ok, out=""):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        fails.append(name)
        if out: print("     " + out[-600:].replace("\n", "\n     "), flush=True)
try:
    for _ in range(100):
        if os.path.exists(sock): break
        time.sleep(0.2)
    s = socket.socket(socket.AF_UNIX); s.connect(sock); s.settimeout(1)
    buf = ""
    def expect(rx, timeout):
        global buf
        end = time.time() + timeout
        while time.time() < end:
            m = re.search(rx, buf)
            if m:
                out, buf = buf[:m.end()], buf[m.end():]; return out
            try: buf += s.recv(65536).decode(errors="replace")
            except socket.timeout: pass
        raise SystemExit(f"timeout waiting for {rx!r}; tail: {buf[-400:]!r}")
    def send(t): s.sendall(t.encode())
    n = [0]
    def run(cmd, timeout=60):
        n[0] += 1; tag = f"M{n[0]}X"
        send(f"{cmd}; echo {tag}$?\n")
        out = expect(tag + r"\d+\r", timeout)
        rc = int(re.search(tag + r"(\d+)\r", out).group(1)); expect(r"\$ ", 10)
        return rc, out
    expect(r"login: ", 300); send(user + "\n"); expect(r"Password:", 20); send(pw + "\n"); expect(r"\$ ", 60)
    run("export TERM=dumb SYSTEMD_PAGER= SYSTEMD_COLORS=0")
    run(f"echo {pw} | sudo -S -v 2>/dev/null")
    rc, out = run("command -v wpctl"); check("before: no wpctl (no sound on the Server)", rc != 0, out)
    rc, out = run("aplay -l 2>&1 | grep -c '^card' || cat /proc/asound/cards"); print("cards:", out.splitlines()[-2:], flush=True)
    run("sudo mkdir -p /carry && sudo mount /dev/vdb /carry")
    rc, out = run("sudo apt-get update -qq 2>&1 | tail -2; sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq /carry/tetronos-sound_*.deb 2>&1 | tail -3", 1200)
    check("apt install tetronos-sound", rc == 0, out)
    time.sleep(5)
    rc, out = run("systemctl --user is-active pipewire.socket pipewire-pulse.socket wireplumber.service")
    check("PipeWire runs in the logged-in session without a new login", rc == 0, out)
    ok = False
    for _ in range(12):
        rc, out = run("wpctl status 2>&1 | sed -n '/Sinks:/,/Sources:/p'")
        if re.search(r"\d+\. .*(Built-in|HDA|Audio)", out) and "Dummy" not in out: ok = True; break
        time.sleep(5)
    check("wpctl shows the sound card's sink", ok, out)
    rc, out = run("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.40 && wpctl get-volume @DEFAULT_AUDIO_SINK@")
    check("wpctl sets the volume (tetron-wm's volume control)", rc == 0 and "0.40" in out, out)
    send("sudo systemctl poweroff\n")
    try: q.wait(timeout=120)
    except subprocess.TimeoutExpired: q.kill(); q.wait()
finally:
    if q.poll() is None: q.kill(); q.wait()
    for f in (top, carry):
        if os.path.exists(f): os.remove(f)
print(f"{'FAIL' if fails else 'PASS'}: {len(fails)} failed: {fails}", flush=True)
sys.exit(1 if fails else 0)
