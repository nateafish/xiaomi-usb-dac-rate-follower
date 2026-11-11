#!/usr/bin/env python3
"""PLT-tail reservation must preserve file size, mappings, and fail-closed checks."""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture() -> bytearray:
    data = bytearray(0x3000)
    identity = b"\x7fELF\x02\x01\x01" + bytes(9)
    struct.pack_into(
        "<16sHHIQQQIHHHHHH", data, 0, identity, 3, 183, 1, 0, 64, 0x400,
        0, 64, 56, 2, 64, 3, 2,
    )
    struct.pack_into("<IIQQQQQQ", data, 64, 1, 5, 0x1000, 0x1000, 0x1000, 0x800, 0x800, 0x1000)
    struct.pack_into("<IIQQQQQQ", data, 120, 1, 6, 0x2000, 0x2000, 0x2000, 0x100, 0x100, 0x1000)
    struct.pack_into("<IIQQQQIIQQ", data, 0x440, 1, 1, 6, 0x1700, 0x1700, 0x100, 0, 0, 16, 0)
    names = b"\x00.plt\x00.shstrtab\x00"
    struct.pack_into("<IIQQQQIIQQ", data, 0x480, 6, 3, 0, 0, 0x600, len(names), 0, 0, 1, 0)
    data[0x600:0x600 + len(names)] = names
    data[0x1700:0x1800] = bytes.fromhex("1f2003d5") * 64
    return data


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} HOST_ELFPATCHER")
    executable = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "fixture.so"

        def run(data: bytearray, size: int = 1340) -> subprocess.CompletedProcess[str]:
            source.write_bytes(data)
            return subprocess.run(
                [executable, "plt-cave", str(source), str(size)],
                capture_output=True, text=True, check=False,
            )

        def reject(data: bytearray, expected: str, size: int = 1340) -> None:
            result = run(data, size)
            assert result.returncode != 0, result.stdout
            assert expected in result.stderr, result.stderr
            assert source.read_bytes() == data

        original = fixture()
        source.write_bytes(original)
        for offset in (0x1804, 0x2000):
            result = subprocess.run(
                [executable, "assert-zero", str(source), hex(offset), "4", "exec"],
                capture_output=True, text=True, check=False,
            )
            assert result.returncode != 0 and "not inside an executable segment" in result.stderr
            assert source.read_bytes() == original
        result = run(original)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "0x1800", result.stdout
        reserved = bytearray(source.read_bytes())
        expected = bytearray(original)
        struct.pack_into("<QQ", expected, 96, 0xD3C, 0xD3C)
        assert reserved == expected
        result = run(reserved)
        assert result.returncode == 0 and source.read_bytes() == reserved
        occupied_reserved = bytearray(reserved)
        occupied_reserved[0x1800:0x1804] = bytes.fromhex("1f2003d5")
        result = run(occupied_reserved)
        assert result.returncode == 0 and source.read_bytes() == occupied_reserved
        occupied = fixture()
        occupied[0x1800] = 1
        reject(occupied, "padding is occupied")
        reject(fixture(), "geometry", 0)
        reject(fixture(), "geometry", 1341)
        reject(fixture(), "executable page", 2052)
        reject(fixture()[:0x1900], "outside the file")
        writable = fixture()
        struct.pack_into("<I", writable, 68, 7)
        reject(writable, "compatible executable segment tail")
        with_bss = fixture()
        struct.pack_into("<Q", with_bss, 104, 0x900)
        reject(with_bss, "compatible executable segment tail")
        overlap_file = fixture()
        struct.pack_into("<Q", overlap_file, 128, 0x1900)
        reject(overlap_file, "another segment")
        overlap_memory = fixture()
        struct.pack_into("<Q", overlap_memory, 136, 0x1900)
        reject(overlap_memory, "another segment")
        overlap_section = fixture()
        struct.pack_into("<IIQQQQIIQQ", overlap_section, 0x400, 0, 1, 2, 0x1900, 0x1900, 16, 0, 0, 4, 0)
        reject(overlap_section, "a section")
        mismatch = fixture()
        struct.pack_into("<Q", mismatch, 0x450, 0x1704)
        reject(mismatch, "incompatible PLT-tail load segment")
        ambiguous = fixture()
        struct.pack_into("<H", ambiguous, 56, 3)
        ambiguous[176:232] = ambiguous[64:120]
        reject(ambiguous, "ambiguous PLT-tail load segment")
        overflow = fixture()
        struct.pack_into("<Q", overflow, 80, 0xFFFFFFFFFFFFF000)
        reject(overflow, "incompatible PLT-tail load segment")
        bad_alignment = fixture()
        struct.pack_into("<Q", bad_alignment, 112, 3)
        reject(bad_alignment, "incompatible PLT-tail load segment")
        existing_header = fixture()
        struct.pack_into("<Q", existing_header, 40, 0x1800)
        existing_header[0x1800:0x18C0] = existing_header[0x400:0x4C0]
        reject(existing_header, "header table")
    print("ELF PLT-tail cave reservation model: PASS")


if __name__ == "__main__":
    main()
