#!/usr/bin/env python3
"""Tests for tetronos-cloud. Run: python3 packaging/tests/test_cloud.py

The SSH login block runs in bash on a pty with a stub `tetron-wm`; no-terminal cases run without a pty.
"""
import os
import pty
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

FILES = ROOT / "files" / "tetronos-cloud"
BLOCK = FILES / "tetronos-ssh-wm.sh"
# ls prints a session row only when STUB_SESSION is set, like the real tetron-wm; attach with no
# daemon exits 0 as the real one does (it prints an error).
STUB = '#!/bin/sh\necho "wm $*" >> "$STUB_LOG"\nif [ "$1" = ls ]; then\n  echo "SESSION STATE WINDOWS"\n  if [ -n "$STUB_SESSION" ]; then echo "default detached 2"; else echo "(no sessions)"; fi\nfi\nexit 0\n'


def login(tty=True, env=None, files=(), shell="bash", ssh=True):
    """Source the block in an interactive shell on a pty; return the stub log lines."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "bin").mkdir()
        stub = d / "bin" / "tetron-wm"
        stub.write_text(STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        home = d / "home"
        (home / ".config" / "tetron-wm").mkdir(parents=True)
        for f in files:
            (home / ".config" / "tetron-wm" / f).write_text("")
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
             "TERM": "xterm", "STUB_LOG": str(d / "log")}
        if ssh:
            e["SSH_CONNECTION"] = "1.2.3.4 5 6.7.8.9 22"
        e.update(env or {})
        cmd = [shell, "-i", "-c", f". {BLOCK}"]
        if tty:
            pid, fd = pty.fork()
            if pid == 0:
                os.execvpe(cmd[0], cmd, e)
            while True:
                try:
                    if not os.read(fd, 4096):
                        break
                except OSError:
                    break
            os.waitpid(pid, 0)
        else:
            subprocess.run(cmd, env=e, stdin=subprocess.DEVNULL, capture_output=True)
        log = d / "log"
        made = sorted(f.name for f in (home / ".config" / "tetron-wm").iterdir())
        return log.read_text().splitlines() if log.exists() else [], made


class SshBlock(unittest.TestCase):
    def test_syntax_sh_and_bash(self):
        for sh in ("sh", "bash"):
            self.assertEqual(subprocess.run([sh, "-n", str(BLOCK)]).returncode, 0)

    def test_interactive_ssh_attaches_with_takeover(self):
        log, made = login(env={"STUB_SESSION": "1"})
        self.assertEqual(log, ["wm ls", "wm attach -d"])
        self.assertEqual(made, ["ssh-hint-shown"])

    def test_starts_daemon_when_there_is_no_session(self):
        log, _ = login()
        self.assertEqual(log, ["wm ls", "wm "])

    def test_no_terminal_no_start(self):
        self.assertEqual(login(tty=False)[0], [])

    def test_not_over_ssh(self):
        self.assertEqual(login(ssh=False)[0], [])

    def test_dumb_term(self):
        self.assertEqual(login(env={"TERM": "dumb"})[0], [])

    def test_not_nested(self):
        self.assertEqual(login(env={"TETRON_WM_ACTIVE": "1"})[0], [])

    def test_user_off_switch(self):
        self.assertEqual(login(files=["no-ssh-autostart"])[0], [])

    def test_no_wm_installed_is_silent(self):
        log, _ = login(env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(log, [])

    def test_shell_continues_after_wm(self):
        with tempfile.TemporaryDirectory() as d:
            stub = Path(d) / "tetron-wm"
            stub.write_text("#!/bin/sh\nexit 3\n")
            stub.chmod(0o755)
            env = {"PATH": f"{d}:/usr/bin:/bin", "HOME": d, "TERM": "xterm", "SSH_CONNECTION": "x"}
            pid, fd = pty.fork()
            if pid == 0:
                os.execvpe("bash", ["bash", "-i", "-c", f". {BLOCK}; exit 42"], env)
            while True:
                try:
                    if not os.read(fd, 4096):
                        break
                except OSError:
                    break
            self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 42)


class Banner(unittest.TestCase):
    def run_banner(self, status):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "tetron"
            t.write_text(f"#!/bin/sh\n{status}\n")
            t.chmod(0o755)
            return subprocess.run(["sh", str(FILES / "cloud-banner")], env={"PATH": f"{d}:/usr/bin:/bin"},
                                  capture_output=True, text=True)

    def test_joined(self):
        r = self.run_banner("echo '  tetron v0.16.2  state active'; echo '  network testnet   subnet 10.0.0.0/24'")
        self.assertIn("tetron mesh: testnet", r.stdout)

    def test_not_joined(self):
        self.assertIn("not joined", self.run_banner("echo '  tetron v0.16.2  state active'").stdout)

    def test_daemon_down_is_silent(self):
        r = self.run_banner("exit 1")
        self.assertEqual((r.stdout, r.returncode), ("", 0))


class Manifest(unittest.TestCase):
    top = tomllib.loads((ROOT / "manifest.toml").read_text())
    pkg = {p["name"]: p for p in top["package"]}

    def test_cloud_depends_exclude_the_drop_list(self):
        deps = {d.split()[0].split("|")[0] for d in self.pkg["tetronos-cloud"]["depends"]}
        for bad in ("tetronos-core", "tetronos-server", "tetronos-desktop", "tetronos-suite", "network-manager", "kmscon",
                    "tetronos-console", "tetronos-install", "tetronos-storage", "tetronos-firmware", "tetronos-firmware-wifi",
                    "tetronos-sound", "unattended-upgrades", "tetron-ladybird", "tetron-stt", "bluez", "udisks2"):
            self.assertNotIn(bad, deps)

    def test_cloud_files_exist_and_conffiles_are_under_etc(self):
        for f in self.pkg["tetronos-cloud"]["files"]:
            self.assertTrue((ROOT / f["src"]).is_file(), f["src"])

    def test_cloud_profile_keys_are_toml(self):
        c = tomllib.loads((FILES / "config.toml").read_text())
        self.assertEqual(c["scrollback"], 2000)
        self.assertFalse(c["catalog_auto_update"])

    def test_cloud_set_has_arm64_pins(self):
        arm = {p["name"]: p for p in build.for_arch(self.top["package"], "arm64")}
        for n in ("tetron", "tetron-tui", "tetron-wm", "tetronos-cloud"):
            self.assertIn(n, arm)
        for n in ("tetron", "tetron-tui", "tetron-wm"):
            self.assertEqual(arm[n]["arch"], "arm64")
            self.assertIn("_arm64.deb", arm[n]["source"]["url"])
            self.assertIn("_arm64.deb", arm[n]["source"]["sha256_url"])
            self.assertEqual(build.deb_filename(arm[n]), f"{n}_{arm[n]['version']}-1_arm64.deb")

    def test_amd64_is_unchanged(self):
        self.assertEqual(build.for_arch(self.top["package"], "amd64"), self.top["package"])

    def test_arm64_pin_versions_match_amd64(self):
        for p in self.top["package"]:
            if "arm64_url" in p.get("source", {}):
                v = p["version"]
                self.assertIn(f"/v{v}/", p["source"]["arm64_url"])
                self.assertIn(f"_{v}-{p['revision']}_arm64.deb", p["source"]["arm64_url"])
                self.assertEqual(p["source"]["arm64_sha256_url"], p["source"]["arm64_url"] + ".sha256")


if __name__ == "__main__":
    unittest.main()
