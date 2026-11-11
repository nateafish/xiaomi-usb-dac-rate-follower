#!/usr/bin/env python3
"""Fail-closed matching contract for alternative firmware signatures."""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture(path: Path, contents: bytes) -> None:
    identity = b"\x7fELF\x02\x01\x01" + bytes(9)
    header = struct.pack(
        "<16sHHIQQQIHHHHHH", identity, 3, 183, 1, 0, 64, 120,
        0, 64, 56, 1, 64, 1, 0,
    )
    program = struct.pack(
        "<IIQQQQQQ", 1, 5, 256, 4096, 4096, len(contents), len(contents), 4,
    )
    path.write_bytes((header + program + bytes(64)).ljust(256, b"\x00") + contents)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} HOST_ELFPATCHER")
    executable = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "fixture.so"

        def check(contents: bytes, pattern: str, expected: str) -> None:
            fixture(source, contents)
            before = source.read_bytes()
            result = subprocess.run(
                [executable, "find", str(source), "exec", pattern],
                capture_output=True, text=True, check=False,
            )
            if expected.startswith("0x"):
                assert result.returncode == 0, result.stderr
                assert result.stdout.strip() == expected, result.stdout
            else:
                assert result.returncode != 0, result.stdout
                assert expected in result.stderr, result.stderr
            assert source.read_bytes() == before

        check(bytes.fromhex("11223344"), "11223344|55667788", "0x100")
        check(bytes.fromhex("55667788"), "11223344|55667788", "0x100")
        check(bytes.fromhex("11223344"), "11223344|11??3344", "0x100")
        check(bytes.fromhex("11223344"), "11223344|11223344", "0x100")
        check(bytes.fromhex("1122334455667788"), "11223344|55667788", "matched more than once")
        check(bytes.fromhex("1122334411223344"), "11223344|55667788", "matched more than once")
        check(bytes.fromhex("99aabbcc"), "11223344|55667788", "did not match")
        check(bytes.fromhex("11223344"), "11223344|", "complete byte pairs")
        check(bytes.fromhex("11223344"), "11223344|zz", "invalid hexadecimal digit")
        check(bytes.fromhex("11223344"), "7f454c46|55667788", "did not match")
    print("ELF alternative-signature fail-closed model: PASS")


if __name__ == "__main__":
    main()
