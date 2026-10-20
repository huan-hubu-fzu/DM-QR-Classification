from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_hls_ii.py <vivado_hls.log>")
        return 2
    log = Path(sys.argv[1])
    text = log.read_text(encoding="utf-8", errors="replace")
    values = [int(value) for value in re.findall(r"Final II\s*=\s*(\d+)", text)]
    if not values:
        print("HLS_II_GATE_FAIL: no pipeline scheduling results found")
        return 3
    bad = [value for value in values if value != 1]
    if bad:
        print(f"HLS_II_GATE_FAIL: non-II1 pipelines found: {bad}")
        return 4
    print(f"HLS_II_GATE_PASS: {len(values)} pipelined loops all reached II=1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
