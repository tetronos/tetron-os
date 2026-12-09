#!/usr/bin/env python3
"""Fail when an ISO is over its edition's size budget (spec DesktopSizeBudget).

Usage: iso_size_check.py ISO
The edition comes from the file name (tetronos-<edition>-...). Editions
without a budget pass; the Server size is a target, not a gate.
Prints the size and exits 1 when over the budget.
"""
import re
import sys
from pathlib import Path

GIB = 1 << 30
BUDGETS = {"desktop": int(1.9 * GIB)}  # 2,040,109,465 bytes


def edition(iso: Path) -> str:
    m = re.match(r"tetronos-([a-z]+)", iso.name)
    return m.group(1) if m else ""


def check(iso: Path) -> tuple[bool, str]:
    size = iso.stat().st_size
    budget = BUDGETS.get(edition(iso))
    if budget is None:
        return True, f"iso size: {iso.name} {size:,} bytes, no budget"
    left = budget - size
    word = "under" if left >= 0 else "OVER"
    return left >= 0, f"iso size: {iso.name} {size:,} bytes ({size / GIB:.2f} GiB), {word} the {budget / GIB:.1f} GiB budget by {abs(left):,} bytes"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip())
    ok, msg = check(Path(sys.argv[1]))
    print(msg)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
