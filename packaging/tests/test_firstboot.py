#!/usr/bin/env python3
"""Tests for packaging/files/tetronos-firstboot. Run: python3 packaging/tests/test_firstboot.py

The script runs unprivileged against stub `tetron`, a fake passwd file, a fake route table and temp paths.
There is no `nm-online` on the stub PATH: the script must not need NetworkManager.
"""
import os
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "files" / "tetronos-firstboot" / "firstboot"
UNIT = ROOT / "files" / "tetronos-firstboot" / "tetronos-firstboot.service"
ROUTE_UP = "Iface\tDestination\tGateway\tFlags\nens5\t00000000\t0100000A\t0003\nens5\t0000000A\t00000000\t0001\n"
ROUTE_DOWN = "Iface\tDestination\tGateway\tFlags\nens5\t0000000A\t00000000\t0001\n"
PASSWD = "root:x:0:0::/root:/bin/sh\ndebian:x:1000:1000::/home/debian:/bin/bash\nsvc:x:1001:1001::/:/bin/false\n"
TETRON_STUB = """#!/bin/sh
echo "$@" >> "$STUB_LOG"
case "$1" in
  status) exit 0 ;;
  set-operator) exit 0 ;;
  join) cp "$3" "$STUB_JOIN_FILE"; echo x >> "$STUB_JOIN_FILE.tries"
    [ "$(wc -l < "$STUB_JOIN_FILE.tries")" -gt "${STUB_JOIN_FAILS:-0}" ] || exit 4
    exit "${STUB_JOIN_EXIT:-0}" ;;
esac
exit 0
"""


def run(route, invite_text="INVITE-XYZ", net_wait="1", join_exit="0", join_fails="0", join_time="2"):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        bin_dir = d / "bin"
        bin_dir.mkdir()
        stub = bin_dir / "tetron"
        stub.write_text(TETRON_STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        (d / "passwd").write_text(PASSWD)
        (d / "route").write_text(route)
        invite = d / "pending-invite"
        if invite_text is not None:
            invite.write_text(invite_text)
        env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "TETRONOS_INVITE": str(invite),
            "TETRONOS_STAMP": str(d / "state" / "firstboot.done"),
            "TETRONOS_PASSWD": str(d / "passwd"),
            "TETRONOS_ROUTE_FILE": str(d / "route"),
            "TETRONOS_NET_WAIT": net_wait,
            "STUB_LOG": str(d / "log"),
            "STUB_JOIN_FILE": str(d / "joined"),
            "STUB_JOIN_EXIT": join_exit,
            "STUB_JOIN_FAILS": join_fails,
            "TETRONOS_JOIN_TIME": join_time,
            "TETRONOS_JOIN_PAUSE": "1",
        }
        p = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
        joined = (d / "joined").read_text() if (d / "joined").exists() else None
        log = (d / "log").read_text() if (d / "log").exists() else ""
        return p, joined, log, invite.exists(), (d / "state" / "firstboot.done").exists()


class FirstBoot(unittest.TestCase):
    def test_joins_without_networkmanager_and_deletes_the_invite(self):
        p, joined, log, invite_left, stamp = run(ROUTE_UP)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("operator: debian", p.stdout)
        self.assertIn("join: ok", p.stdout)
        self.assertEqual(joined, "INVITE-XYZ")
        self.assertIn("set-operator debian", log)
        self.assertFalse(invite_left)
        self.assertTrue(stamp)
        self.assertNotIn("INVITE-XYZ", p.stdout + p.stderr)

    def test_no_default_route_still_tries_after_the_wait_and_says_so(self):
        p, joined, _, invite_left, _ = run(ROUTE_DOWN, net_wait="1")
        self.assertEqual(p.returncode, 0)
        self.assertIn("network not up after 1 s, trying anyway", p.stdout)
        self.assertEqual(joined, "INVITE-XYZ")
        self.assertFalse(invite_left)

    def test_failed_join_is_reported_and_invite_still_deleted(self):
        p, _, log, invite_left, stamp = run(ROUTE_UP, join_exit="3")
        self.assertIn("join: failed (exit 3, 2 tries)", p.stdout)
        self.assertEqual(log.count("join "), 2)
        self.assertFalse(invite_left)
        self.assertTrue(stamp)

    def test_join_is_tried_again(self):
        p, joined, _, invite_left, _ = run(ROUTE_UP, join_fails="2", join_time="9")
        self.assertIn("join: ok (try 3)", p.stdout)
        self.assertNotIn("failed", p.stdout)
        self.assertEqual(joined, "INVITE-XYZ")
        self.assertFalse(invite_left)

    def test_stamp_comes_last(self):
        text = SCRIPT.read_text()
        self.assertGreater(text.index(': > "$stamp"'), text.index('rm -f "$invite"'))

    def test_no_invite_means_no_join(self):
        p, joined, log, _, _ = run(ROUTE_UP, invite_text=None)
        self.assertIsNone(joined)
        self.assertNotIn("join", log)
        self.assertIn("operator: debian", p.stdout)


class Packaging(unittest.TestCase):
    def test_package_does_not_depend_on_networkmanager(self):
        m = tomllib.loads((ROOT / "manifest.toml").read_text())
        pkg = next(p for p in m["package"] if p["name"] == "tetronos-firstboot")
        deps = " ".join(pkg.get("depends", []))
        self.assertNotIn("network-manager", deps)
        self.assertIn("tetron", deps)

    def test_script_has_no_nm_online_call(self):
        self.assertNotIn("nm-online", SCRIPT.read_text())

    def test_unit_orders_after_cloud_config_and_network_online(self):
        text = UNIT.read_text()
        after = " ".join(line for line in text.splitlines() if line.startswith("After="))
        for name in ("tetron.service", "live-config.service", "network-online.target", "cloud-config.service"):
            self.assertIn(name, after)

    def test_unit_is_not_ordered_after_anything_that_waits_for_multi_user(self):
        # cloud-final.service is After=multi-user.target; the unit is WantedBy=multi-user.target, so
        # ordering it After=cloud-final.service is a cycle and systemd deletes the unit's job.
        text = UNIT.read_text()
        after = " ".join(line for line in text.splitlines() if line.startswith("After="))
        self.assertNotIn("cloud-final.service", after)
        self.assertNotIn("multi-user.target", after)
        self.assertIn("WantedBy=multi-user.target", text)

    def test_script_is_posix_sh_syntax_valid(self):
        self.assertEqual(subprocess.run(["sh", "-n", str(SCRIPT)]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
