#!/usr/bin/env python3
"""Tests for scripts/cloud-smoke.sh with stub gcloud and tetron (nothing touches a cloud or a mesh).
Run: python3 scripts/test_cloud_smoke.py"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "cloud-smoke.sh"
GCLOUD = """#!/bin/sh
echo "gcloud $*" >> "$STUB_LOG"
case "$*" in
  "config get-value project") echo test-project ;;
  *describe-from-family*) echo tetronos-cloud-1-amd64 ;;
  *"instances describe"*|*"networks describe"*|*"subnets describe"*|*"firewall-rules describe"*) [ -n "$STUB_EXISTS" ] || exit 1 ;;
esac
exit 0
"""
STATUS = {"networks": [{"network": "mesh-a", "network_key": "abcdef0123456789abcdef", "peers": [
    {"hostname": "tetronos-cloud-test", "ip": "10.1.0.9", "endpoint_id": "e" * 64}]}]}
TETRON = """#!/bin/sh
echo "tetron $*" >> "$STUB_LOG"
[ "$1" = status ] && cat "$STUB_STATUS"
exit 0
"""


def run(*args, env=None, exists=False, members=True):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "bin").mkdir()
        for n, t in (("gcloud", GCLOUD), ("tetron", TETRON)):
            (d / "bin" / n).write_text(t)
            (d / "bin" / n).chmod(0o755)
        (d / "status.json").write_text(json.dumps(STATUS if members else {"networks": [{"network": "mesh-a", "network_key": "abcdef0123456789abcdef", "peers": []}]}))
        e = {"PATH": f"{d}/bin:/usr/bin:/bin", "HOME": str(d), "STUB_LOG": str(d / "log"), "STUB_STATUS": str(d / "status.json"),
             "STUB_EXISTS": "1" if exists else "", "DRY": "1", "MESH": "mesh-a", **(env or {})}
        r = subprocess.run(["sh", str(SCRIPT), "gce", *args], env=e, capture_output=True, text=True)
        log = (d / "log").read_text() if (d / "log").exists() else ""
        return r, log


class Smoke(unittest.TestCase):
    def test_up_dry_run_defaults_are_hardened(self):
        r, log = run("up")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no inbound rule", r.stdout)
        self.assertIn("--no-service-account --no-scopes", r.stdout)
        self.assertNotIn("serial-port-enable", r.stdout)
        self.assertNotIn("firewall-rules create", r.stdout)
        self.assertIn("--image=tetronos-cloud-1-amd64", r.stdout)
        self.assertNotIn("tetron invite", log)  # no invite is minted in a dry run

    def test_up_options(self):
        r, _ = run("up", env={"SSH_FROM": "203.0.113.5/32", "SERIAL": "1", "WITH_SA": "1"})
        self.assertIn("firewall-rules create tetronos-cloud-test-ssh", r.stdout)
        self.assertIn("--source-ranges=203.0.113.5/32", r.stdout)
        self.assertIn("serial-port-enable=TRUE", r.stdout)
        self.assertNotIn("--no-service-account", r.stdout)

    def test_up_needs_mesh(self):
        r, _ = run("up", env={"MESH": ""})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("MESH", r.stderr)

    def test_down_kicks_with_a_long_enough_key_prefix(self):
        r, log = run("down", exists=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("instances delete tetronos-cloud-test", r.stdout)
        self.assertIn("networks delete tetronos-test-net", r.stdout)
        self.assertIn("tetron kick abcdef012345 " + "e" * 64, r.stdout)
        self.assertIn("kept: the GCE image and the bucket", r.stdout)
        self.assertNotIn("images delete", r.stdout)
        self.assertNotIn("storage rm", r.stdout)

    def test_down_with_nothing_is_quiet(self):
        r, _ = run("down", members=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nothing to kick", r.stdout)
        self.assertNotIn("delete", r.stdout)

    def test_image_names_follow_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "tetronos-cloud-0.15.0-2-amd64.raw.tar.gz"
            f.write_text("x")
            r, _ = run("image", str(f))
        self.assertIn("images create tetronos-cloud-0-15-0-2-amd64", r.stdout)
        self.assertIn("--family=tetronos-cloud", r.stdout)

    def test_no_delete_of_image_or_bucket_anywhere(self):
        text = SCRIPT.read_text()
        self.assertNotIn("images delete", text)
        self.assertNotIn("storage rm", text)
        self.assertNotIn("buckets delete", text)


if __name__ == "__main__":
    unittest.main()
