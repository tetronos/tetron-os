#!/usr/bin/env python3
"""Report the size of a cloud image build; exit 1 when the compressed image is over budget.

Usage: cloud_size_check.py PREFIX
PREFIX is OUTDIR/tetronos-cloud-<version>-<arch>: reads PREFIX.raw.tar.gz, PREFIX.qcow2 and
PREFIX.packages.tsv (package, version, Installed-Size in KiB). The budget is the plan
target (compressed under 600 MB); it is a gate for the .raw.tar.gz.
"""
import sys
from pathlib import Path

MB = 1_000_000
BUDGET = 600 * MB


def top_packages(tsv: Path, n: int = 12) -> list[tuple[str, int]]:
    rows = []
    for line in tsv.read_text().splitlines():
        f = line.split("\t")
        if len(f) == 3 and f[2].isdigit():
            rows.append((f[0], int(f[2])))
    return sorted(rows, key=lambda r: -r[1])[:n]


def installed_kib(tsv: Path) -> tuple[int, int]:
    rows = [line.split("\t") for line in tsv.read_text().splitlines()]
    sizes = [int(f[2]) for f in rows if len(f) == 3 and f[2].isdigit()]
    return len(sizes), sum(sizes)


def check(prefix: Path) -> tuple[bool, list[str]]:
    tar = Path(f"{prefix}.raw.tar.gz")
    qcow = Path(f"{prefix}.qcow2")
    tsv = Path(f"{prefix}.packages.tsv")
    out = []
    for p in (tar, qcow):
        out.append(f"{p.name}: {p.stat().st_size:,} bytes ({p.stat().st_size / MB:.0f} MB)")
    if tsv.exists():
        n, kib = installed_kib(tsv)
        out.append(f"{n} packages, {kib / 1024:.0f} MiB installed size")
        out.append("largest: " + ", ".join(f"{name} {k // 1024} MiB" for name, k in top_packages(tsv)))
    size = tar.stat().st_size
    ok = size <= BUDGET
    out.append(f"budget: {'under' if ok else 'OVER'} {BUDGET // MB} MB compressed by {abs(BUDGET - size) / MB:.0f} MB")
    return ok, out


if __name__ == "__main__":
    ok, lines = check(Path(sys.argv[1]))
    print("\n".join(lines))
    sys.exit(0 if ok else 1)
