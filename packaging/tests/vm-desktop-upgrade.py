#!/usr/bin/env python3
"""Server to Desktop upgrade in a VM, from a test server ISO (make iso TAG=...) whose packaging/extra
debs are in the image at /opt/tetronos-test-debs (TestIsoCarriesExtraDebs): apt install tetronos-desktop
takes them, and tetron-appstore lists the collections. RELEASE=1: a release ISO (no TAG), which must
have no test debs; the upgrade then takes the released packages from the tetronos apt repository.
Usage: [RELEASE=1] packaging/tests/vm-desktop-upgrade.py ISO   (needs kvm, qemu, network for the apt repositories)
Work dir: DO-NOT-COMMIT/work/vm-desktop-upgrade. V=1 prints each command's output."""
import os, re, socket, subprocess, sys, time

iso = os.path.abspath(sys.argv[1])
here = os.path.dirname(os.path.abspath(__file__))
w = os.path.join(here, "..", "..", "DO-NOT-COMMIT", "work", "vm-desktop-upgrade"); os.makedirs(w, exist_ok=True)
sock = f"{w}/ser-{int(time.time())}.sock"
q = subprocess.Popen(["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", os.environ.get("MEM", "16384"), "-smp", "4",
    "-drive", f"file={iso},media=cdrom,readonly=on", "-boot", "d",
    "-display", "none", "-nic", "user,model=virtio-net-pci", "-serial", f"unix:{sock},server=on,wait=off"])
fails = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok: fails.append(name)
try:
    for _ in range(50):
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
    expect(r"login:", 240); send("tetronos\n"); expect(r"Password:", 20); send("tetronos\n"); expect(r"\$ ", 60)
    n = [0]
    def run(cmd, timeout=60):
        n[0] += 1; tag = f"M{n[0]}X"
        send(f"{cmd}; echo {tag}$?\n")
        out = expect(tag + r"\d+", timeout)
        rc = int(re.search(tag + r"(\d+)", out).group(1)); expect(r"\$ ", 10)
        if os.environ.get("V"): print("---", cmd[:70], "\n", out[-900:], flush=True)
        return rc, out
    def ver(pkg):
        _, out = run(f"dpkg-query -W -f='V=${{Version}}\\n' {pkg} 2>/dev/null")
        m = re.search(r"V=(\S+)\r?\n", out); return m.group(1) if m else ""
    rc, _ = run("test -f /opt/tetronos-test-debs/Packages || test -f /etc/apt/sources.list.d/tetronos-test-debs.list")
    if os.environ.get("RELEASE"):
        check("release ISO: no test debs repository in the image", rc != 0)
        check("release ISO: tetron-wm is a released version", "~" not in ver("tetron-wm") and ver("tetron-wm") != "")
    else:
        check("test debs repository in the image", rc == 0)
        check("server has tetron-wm from the test debs", "~dev" in ver("tetron-wm"))
    rc, _ = run("command -v tetron-appstore"); check("server has no tetron-appstore yet", rc != 0)
    # tetron-wm's App Collections install row on a fresh live image (WMINST-007): no package lists
    # yet, so it must take the apt path because of the tetronos source, update, then install.
    rc, _ = run("ls /etc/apt/sources.list.d/tetronos*"); check("tetronos apt source present (install row takes the apt path)", rc == 0)
    rc, out = run("sudo apt-get update -q > /tmp/upd.log 2>&1 && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q tetron-appstore > /tmp/as.log 2>&1", 600)
    check("install row: apt-get update then install tetron-appstore", rc == 0)
    rc, out = run("ls ~/.local/bin/tetron-appstore 2>/dev/null; tetron-appstore --version </dev/null")
    check("fresh install row gives tetron-appstore 0.15.5 or later, nothing in ~/.local/bin",
          re.search(r"tetron-appstore 0\.(1[6-9]|[2-9]\d)\.\d|tetron-appstore 0\.15\.([5-9]|\d\d)|tetron-appstore [1-9]\.", out) is not None and ".local/bin/tetron-appstore" not in out.split("--version")[-1])
    rc, out = run("sudo apt-get update -qq 2>&1 | tail -3", 300); check("apt-get update", rc == 0)
    rc, out = run("sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q tetronos-desktop > /tmp/up.log 2>&1", 3600)
    check("apt install tetronos-desktop", rc == 0)
    _, out = run("df -h / /run /tmp | tail -3; grep -B2 -A6 -iE '^(E: |dpkg: error)|No space left' /tmp/up.log | head -40")
    print("after install:", out[-2500:], flush=True)
    _, out = run("for p in vim-motif vim-gui-common zutty libx11-6 libgtk-3-0t64; do echo \"== $p\"; apt-cache rdepends --installed $p 2>/dev/null | sed -n 3,12p; done; dpkg -l | grep -cE '^ii +(libx11-6|xserver|libgtk)'", 120)
    print("GUI packages and who wants them:", out[-3000:], flush=True)
    rc, out = run("sudo DEBIAN_FRONTEND=noninteractive apt-get purge -y -q zutty x11-utils libdecor-0-plugin-1-gtk > /tmp/purge.log 2>&1 && sudo DEBIAN_FRONTEND=noninteractive apt-get autoremove -y -q >> /tmp/purge.log 2>&1", 600)
    check("purge of the X11 leftovers (HOWTO upgrade section)", rc == 0)
    rc, out = run("dpkg -l | awk '/^ii/{print $2}' | grep -E '^(zutty|xiterm|xterm|x11-utils|libgtk-3-0t64|libgtk-4-1|libdecor-0-plugin-1-gtk|evince|vim-motif|vim-gtk3)(:|$)' | tr '\\n' ' '; echo END")
    left = out.split("\n")[-2] if "END" in out else out
    check("no GUI packages left after the purge", re.search(r"(zutty|xiterm|xterm|x11-utils|libgtk|libdecor-0-plugin|evince|vim-motif|vim-gtk3)\S* *END", out) is None)
    print("GUI left:", left, flush=True)
    for b in ("mpv", "ffmpeg", "pass", "yt-dlp"):
        rc, _ = run(f"{b} --version >/dev/null 2>&1 || {b} -version >/dev/null 2>&1 || {b} version >/dev/null 2>&1")
        check(f"{b} still runs after the purge", rc == 0)
    # RELEASE=1: the released versions from the tetronos apt repository, at least these (MIN_VERSIONS,
    # "pkg=ver,..." overrides); else the test builds from /opt/tetronos-test-debs.
    mins = dict(x.split("=") for x in os.environ.get("MIN_VERSIONS", "tetron-wm=0.15.45,tetron-wm-desktop=0.15.45,"
                "tetron-appstore=0.15.5,tetron-wm-essentials=0.15.20,tetron-wm-recommended=0.15.20").split(","))
    for p in ("tetron-wm", "tetron-wm-desktop", "tetron-appstore", "tetron-wm-essentials", "tetron-wm-recommended"):
        v = ver(p)
        if os.environ.get("RELEASE"):
            rc, _ = run(f"dpkg --compare-versions '{v}' ge '{mins[p]}'")
            check(f"{p} {v} is a release, {mins[p]} or later", "~" not in v and rc == 0)
        else:
            check(f"{p} {v} is the test build", "~dev" in v)
    rc, out = run("grep -cE '^(E|W): ' /tmp/up.log; grep -E '^(E|W): ' /tmp/up.log | head -10")
    print("apt errors/warnings:", out.splitlines()[-12:], flush=True)
    # tetron-wm uses the collection command only from tetron-appstore 0.15.5 on (WMINST-007)
    _, out = run("for b in $(which -a tetron-appstore); do echo \"$b $($b --version </dev/null)\"; done")
    print("tetron-appstore copies:", out[-400:], flush=True)
    m = re.search(r"/usr/bin/tetron-appstore tetron-appstore (\d+)\.(\d+)\.(\d+)", out)
    check("packaged tetron-appstore reports 0.15.5 or later (tetron-wm's version check)", m is not None and tuple(map(int, m.groups())) >= (0, 15, 5))
    rc, out = run("tetron-appstore collection list --json > /tmp/cl.json; for c in tetron-wm-tools essentials recommended extras; do grep -q \"\\\"$c\\\"\" /tmp/cl.json && echo has-$c; done", 60)
    check("collection list --json names tetron-wm-tools, essentials, recommended, extras",
          rc == 0 and all(f"has-{c}" in out for c in ("tetron-wm-tools", "essentials", "recommended", "extras")))
    rc, out = run("tetron-appstore collection install tetron-wm-tools --yes > /tmp/ci.log 2>&1; echo CI=$?; tail -15 /tmp/ci.log", 1800)
    print("collection install tetron-wm-tools:", out[-1800:], flush=True)
    # uv installs by its own installer (a recipe), which collection install does not run yet
    m = re.search(r"Still missing: ([^\r\n]*)", out)
    check("collection install tetron-wm-tools (only recipe apps left: uv)", "CI=0" in out or (m is not None and m.group(1).split() == ["uv"]))
    rc, out = run("tetron-appstore collection state tetron-wm-tools --json | head -c 800", 60); check("collection state tetron-wm-tools --json", rc == 0)
    rc, out = run("tetron-appstore collection plan essentials --json | head -c 1500", 120)
    check("collection plan essentials", rc == 0)
    print("plan essentials:", out[-700:], flush=True)
    for b in ("tmux", "nvim", "bluetui", "wlctl", "jolt", "pulsemixer", "btop", "lazygit"):
        rc, _ = run(f"command -v {b} >/dev/null || ls ~/.local/bin/{b} >/dev/null 2>&1")
        print(("have " if rc == 0 else "missing ") + b, flush=True)
finally:
    q.kill()
    try: os.remove(sock)
    except OSError: pass
print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(1 if fails else 0)
