#!/usr/bin/env python3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_size_check as c  # noqa: E402


def make(d, tar_bytes):
    p = Path(d) / "tetronos-cloud-1-amd64"
    Path(f"{p}.raw.tar.gz").write_bytes(b"x" * tar_bytes)
    Path(f"{p}.qcow2").write_bytes(b"x" * 10)
    Path(f"{p}.packages.tsv").write_text("a\t1\t2048\nb\t1\t10\nbad line\nc\t1\t4096\n")
    return p


class SizeCheck(unittest.TestCase):
    def test_under_budget(self):
        with tempfile.TemporaryDirectory() as d:
            ok, out = c.check(make(d, 1000))
        self.assertTrue(ok)
        self.assertIn("3 packages, 6 MiB installed size", "\n".join(out))
        self.assertIn("largest: c 4 MiB, a 2 MiB", "\n".join(out))

    def test_over_budget(self):
        with tempfile.TemporaryDirectory() as d:
            ok, out = c.check(make(d, c.BUDGET + 1))
        self.assertFalse(ok)
        self.assertIn("OVER", "\n".join(out))


if __name__ == "__main__":
    unittest.main()
