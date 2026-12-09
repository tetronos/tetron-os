#!/usr/bin/env python3
"""Tests for iso_size_check.py. Run: python3 scripts/test_iso_size_check.py"""
import os
import tempfile
import unittest
from pathlib import Path

import iso_size_check as c


def sparse(d: str, name: str, size: int) -> Path:
    p = Path(d) / name
    with open(p, "wb") as f:
        f.truncate(size)
    return p


class IsoSizeCheck(unittest.TestCase):
    def test_budget_is_1_9_gib(self):
        self.assertEqual(c.BUDGETS["desktop"], 2_040_109_465)

    def test_desktop_at_budget_passes(self):
        with tempfile.TemporaryDirectory() as d:
            ok, _ = c.check(sparse(d, "tetronos-desktop-20261209-amd64.iso", c.BUDGETS["desktop"]))
            self.assertTrue(ok)

    def test_desktop_over_budget_fails(self):
        with tempfile.TemporaryDirectory() as d:
            ok, msg = c.check(sparse(d, "tetronos-desktop-v0158-20261209-amd64.iso", c.BUDGETS["desktop"] + 1))
            self.assertFalse(ok)
            self.assertIn("OVER", msg)

    def test_server_has_no_gate(self):
        with tempfile.TemporaryDirectory() as d:
            ok, _ = c.check(sparse(d, "tetronos-server-fw-20261209-amd64.iso", 3 * c.GIB))
            self.assertTrue(ok)


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    unittest.main()
