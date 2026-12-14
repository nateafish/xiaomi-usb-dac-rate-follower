#!/usr/bin/env python3
"""Link two AArch64 layouts and verify only the named BL survives relocation."""

from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


ASSEMBLY = """
.text
.type expected_target, %function
.type other_target, %function
.type __cfi_slowpath, %function
.macro sequence
    mov x0, x22
    bl expected_target
    add x0, x0, #1
    ret
.endm
.globl probe
.type probe, %function
probe:
    sequence
#ifdef REPEAT
    sequence
#endif
.size probe, .-probe
.space PADDING
.globl other_probe
.type other_probe, %function
other_probe:
    bl other_target
    ret
.size other_probe, .-other_probe
.globl cfi_probe
.type cfi_probe, %function
cfi_probe:
.Lcfi_return:
    nop
    .space 0x9c
    mov x0, #0x4481
    fmov s8, s0
    movk x0, #0x8e82, lsl #16
    movk x0, #0xa6e8, lsl #32
    movk x0, #0xb25a, lsl #48
    bl __cfi_slowpath
    fmov s0, s8
    b .Lcfi_return
.size cfi_probe, .-cfi_probe
"""


def sections(data: bytes) -> dict[str, tuple[int, ...]]:
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    table = [
        struct.unpack_from("<IIQQQQIIQQ", data, header[6] + index * header[11])
        for index in range(header[12])
    ]
    name_table = table[header[13]]
    names = data[name_table[4]:name_table[4] + name_table[5]]
    return {names[entry[0]:].split(b"\0", 1)[0].decode(): entry for entry in table}


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} HOST_ELFPATCHER NDK_CLANG")
    executable, clang = (str(Path(arg).resolve()) for arg in sys.argv[1:])
    pattern = "e00316aa????????00040091c0035fd6"
    manifest = (Path(__file__).resolve().parents[1] /
                "targets/android-17/usecases/hifi-rate-lifecycle.conf").read_text()
    cave_pattern = re.search(r"^LIFECYCLE_CAVE_ANCHOR='([^']+)'$", manifest, re.M).group(1)
    cave_call_delta = int(re.search(r"^LIFECYCLE_CAVE_CALL_DELTA=(\d+)$", manifest, re.M).group(1))

    def patcher(*arguments: object, expect: str = "") -> str:
        result = subprocess.run(
            [executable, *map(str, arguments)], text=True, capture_output=True, check=False,
        )
        if expect:
            assert result.returncode != 0 and expect in result.stderr, result
        else:
            assert result.returncode == 0, result
        return result.stdout.strip()

    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = work / "probe.S"
        source.write_text(ASSEMBLY)

        def link(name: str, padding: int, *flags: str) -> Path:
            image = work / name
            subprocess.run(
                [clang, "--target=aarch64-linux-android35", "-nostdlib", "-shared",
                 f"-DPADDING={padding}", *flags, str(source), "-o", str(image)],
                check=True, capture_output=True,
            )
            return image

        words = []
        targets = []
        for image in (link("first.so", 0), link("second.so", 0x4000)):
            call = int(patcher("find", image, "symbol:probe", pattern), 0) + 4
            target = int(patcher("branch-target", image, call), 0)
            before = image.read_bytes()
            patcher("assert-plt-call", image, call, "expected_target")
            assert image.read_bytes() == before
            cave = int(patcher("find", image, "symbol:cfi_probe", cave_pattern), 0)
            patcher("assert-plt-call", image, cave + cave_call_delta, "__cfi_slowpath")
            assert image.read_bytes() == before
            words.append(patcher("word", image, call))
            targets.append(target)
        assert words[0] != words[1] and targets[0] != targets[1]

        duplicate = link("duplicate.so", 0, "-DREPEAT")
        patcher("find", duplicate, "symbol:probe", pattern, expect="matched more than once")

        image = work / "second.so"
        original = image.read_bytes()
        call = int(patcher("find", image, "symbol:probe", pattern), 0) + 4
        target = int(patcher("branch-target", image, call), 0)
        other_call = int(patcher("symbol", image, "other_probe"), 0)
        wrong_target = int(patcher("branch-target", image, other_call), 0)
        mutant = work / "mutant.so"

        def reject(data: bytes | bytearray, expected: str, site: int = call) -> None:
            mutant.write_bytes(data)
            patcher("assert-plt-call", mutant, site, "expected_target", expect=expected)
            assert mutant.read_bytes() == data

        for destination, kind, error in (
            (target, "B", "expected direct AArch64 BL"),
            (wrong_target, "BL", "expected relocation GOT slot"),
            (target + 4, "BL", "unsupported AArch64 PLT stub"),
            (call + 4, "BL", "not inside executable PLT"),
            (call - 4, "BL", "not inside executable PLT"),
        ):
            mutant.write_bytes(original)
            patcher("branch", mutant, call, destination, kind)
            reject(mutant.read_bytes(), error)
        reject(original, "unaligned", call + 1)
        reject(original, "non-executable", 0)

        changed = bytearray(original)
        struct.pack_into("<I", changed, target + 12, 0xd503201f)
        reject(changed, "unsupported AArch64 PLT stub")
        changed = bytearray(original)
        load, add = struct.unpack_from("<II", changed, target + 4)
        struct.pack_into("<II", changed, target + 4, load ^ 0x400, add ^ 0x2000)
        reject(changed, "expected relocation GOT slot")

        table = sections(original)
        relocations = table[".rela.plt"]
        symbols = table[".dynsym"]
        strings = table[".dynstr"]
        expected_rela = None
        other_rela = None
        for entry in range(relocations[4], relocations[4] + relocations[5], 24):
            _, info = struct.unpack_from("<QQ", original, entry)
            name_offset = struct.unpack_from("<I", original, symbols[4] + (info >> 32) * 24)[0]
            name = original[strings[4] + name_offset:].split(b"\0", 1)[0]
            if name == b"expected_target":
                expected_rela = entry
            elif name == b"other_target":
                other_rela = entry
        assert expected_rela is not None and other_rela is not None
        changed = bytearray(original)
        struct.pack_into("<I", changed, expected_rela + 8, 1025)
        reject(changed, "JUMP_SLOT")
        changed = bytearray(original)
        changed[other_rela:other_rela + 8] = original[expected_rela:expected_rela + 8]
        reject(changed, "ambiguous PLT GOT slot binding")

        dynamic = table[".dynamic"]
        changed = bytearray(original)
        for entry in range(dynamic[4], dynamic[4] + dynamic[5], 16):
            tag, value = struct.unpack_from("<qQ", original, entry)
            if tag == 23:
                struct.pack_into("<Q", changed, entry + 8, value + 24)
                break
        else:
            raise AssertionError("DT_JMPREL missing from fixture")
        reject(changed, "dynamic tag disagrees")
        cave = int(patcher("find", image, "symbol:cfi_probe", cave_pattern), 0)
        cfi_call = cave + cave_call_delta
        for kind, destination, expected in (
            ("B", target, "expected direct AArch64 BL"),
            ("BL", target, "expected relocation GOT slot"),
        ):
            mutant.write_bytes(original)
            patcher("branch", mutant, cfi_call, destination, kind)
            before = mutant.read_bytes()
            patcher("assert-plt-call", mutant, cfi_call, "__cfi_slowpath", expect=expected)
            assert mutant.read_bytes() == before
        for offset in (0, 4, 24, 28):
            changed = bytearray(original)
            changed[cave + offset] ^= 1
            mutant.write_bytes(changed)
            patcher("find", mutant, "symbol:cfi_probe", cave_pattern, expect="did not match")
            assert mutant.read_bytes() == changed
    print("ELF verified PLT calls: relocation, ambiguity and bad targets passed")


if __name__ == "__main__":
    main()
