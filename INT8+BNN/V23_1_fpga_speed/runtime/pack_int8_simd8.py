"""Pack eight consecutive INT8 weight bytes into one little-lane 64-bit MEM word."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MEM = ROOT / "model" / "fpga_mem"
FILES = (
    "stage1_0_w_ohwi_i8.mem",
    "stage1_1_w_ohwi_i8.mem",
    "stage2_0_w_ohwi_i8.mem",
    "stage3_0_w_ohwi_i8.mem",
)


def main() -> None:
    for name in FILES:
        source = MEM / name
        values = [int(line.strip(), 16) for line in source.read_text().splitlines() if line.strip()]
        if len(values) % 8:
            raise RuntimeError(f"{source}: byte count is not divisible by eight")
        packed = []
        for index in range(0, len(values), 8):
            word = sum((values[index + lane] & 0xFF) << (8 * lane) for lane in range(8))
            packed.append(f"{word:016X}")
        target = source.with_name(source.stem + "x8.mem")
        target.write_text("\n".join(packed) + "\n")
        print(f"{source.name}: {len(values)} bytes -> {target.name}: {len(packed)} words")


if __name__ == "__main__":
    main()
