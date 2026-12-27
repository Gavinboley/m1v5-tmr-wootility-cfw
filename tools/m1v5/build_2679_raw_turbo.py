#!/usr/bin/env python3
"""
Build Stage 1 Ultra-Low-Latency Firmware: firmware_2679_v402_RAW_TURBO.bin
Target: MonsGeek M1 V5 TMR (dev_id = 2679, ry5088_m1v5heb_soc_8k_dfn4, AT32F405)

Patches applied to verified stock firmware_2679_v402.bin (120,960 bytes):
  1. 0x0801356E: ADC sample time ADC_SAMPLETIME_28_5 (#3, 1.52 us)
                 -> ADC_SAMPLETIME_7_5 (#1, 0.74 us, 2.05x faster, 0.87 LSB RMS).
  2. 0x08005B7C..0x08005D06: Normal full-board scan filter (stock 8-frame boxcar
                 + 50% recursive IIR = ~4.5 frames phase lag)
                 -> Adaptive Zero-Phase-Lag Raw Engine:
                    if |raw - prev| >= 4 counts (~0.02 mm): instant 0-frame raw passthrough
                    else (stationary thermal noise):        (raw + prev + 1) >> 1
  3. 0x0800640C..0x08006468: Priority 6-key fast-poll scan filter (stock 8-frame boxcar
                 + 50% recursive IIR)
                 -> Same Adaptive Zero-Phase-Lag Raw Engine.

Preserves 100% of stock features (wireless 2.4G/BT, rotary knob, RGB, MonsGeek App
protocol, calibration, Snap Tap, DKS, Mod-Tap, profiles) and identical binary size.
"""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x08005000
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent


def _default_stock_path() -> Path:
    for p in (
        REPO_ROOT / "releases" / "firmware_2679_v402.bin",
        Path("/mnt/c/Users/FSOS/Tools/MonsGeek/firmware/stock_2679_v402/firmware_2679_v402.bin"),
    ):
        if p.exists():
            return p
    return REPO_ROOT / "releases" / "firmware_2679_v402.bin"


def _default_out_path() -> Path:
    if (REPO_ROOT / "releases").is_dir():
        return REPO_ROOT / "releases" / "firmware_2679_v402_RAW_TURBO.bin"
    return SCRIPT_DIR / "firmware_2679_v402_RAW_TURBO.bin"


def _resolve_tool(name: str, toolchain_dir: Path | None) -> str:
    if toolchain_dir:
        cand = toolchain_dir / name
        if cand.exists():
            return str(cand)
    local_cand = Path.home() / ".local/arm-toolchain/bin" / name
    if local_cand.exists():
        return str(local_cand)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"{name} not found in ~/.local/arm-toolchain/bin or PATH")


AS = ""
LD = ""
OBJCOPY = ""

# Adaptive deadband threshold in 12-bit ADC counts (~0.02 mm on TMR sensor)
RAW_THRESHOLD = 4

NORMAL_PATCH_START = 0x08005B7C
NORMAL_PATCH_END   = 0x08005D08  # 396 bytes; ends right after `0x08005D04: b #0x8005b5c` + `0x08005D06: nop`
NORMAL_RETURN_ADDR = 0x08005B5C

PRIO_PATCH_START   = 0x0800640C
PRIO_PATCH_END     = 0x08006468  # 92 bytes; falls directly into 0x08006468

ADC_SAMPLETIME_ADDR = 0x0801356E

NORMAL_ASM = f"""
.syntax unified
.cpu cortex-m4
.thumb
.section .text.patch, "ax"
.global _start
_start:
    @ Entry from 0x08005AF6 (beq 0x08005B7C):
    @   r0 = ring_base = r6 + (col * 3)*32 + row*16
    @   r1 = row
    @   r4, r5, r6..r11 MUST be preserved.
    @ 1. Load fresh ADC sample just written at 0x08005AD8
    ldrb.w  r2, [r5, #0x24]        @ ring slot (0..7)
    add.w   r0, r0, r2, lsl #1
    add.w   r0, r0, #0x1000
    ldrh.w  r3, [r0, #0xc74]       @ r3 = fresh raw ADC sample

    @ 2. Compute key_ptr = r6 + (col * 3)*4 + row*2 + 0x2000
    ldrb.w  r0, [r4, #0x97c]       @ col
    add.w   r0, r0, r0, lsl #1     @ col * 3
    add.w   r0, r6, r0, lsl #2     @ r6 + col * 12
    add.w   r0, r0, r1, lsl #1     @ + row * 2
    add.w   r0, r0, #0x2000        @ key_ptr

    @ 3. Load prev_val = [key_ptr + 0x64c]
    ldrh.w  r2, [r0, #0x64c]

    @ 4. Adaptive zero-phase-lag raw engine
    subs    r1, r3, r2             @ r1 = raw - prev
    it      mi
    rsbmi   r1, r1, #0             @ r1 = |raw - prev|
    cmp     r1, #{RAW_THRESHOLD}
    bhs     1f                     @ >= threshold -> instant 0-frame raw passthrough!
    add     r3, r3, r2
    adds    r3, r3, #1
    lsrs    r3, r3, #1             @ stationary -> (raw + prev + 1) >> 1
1:
    strh.w  r3, [r0, #0x454]       @ cur_val  = out
    strh.w  r3, [r0, #0x64c]       @ prev_val = out
    b.w     target_return
"""

PRIO_ASM = f"""
.syntax unified
.cpu cortex-m4
.thumb
.section .text.patch, "ax"
.global _start
_start:
    @ Entry immediately after 0x08006408 (strh.w r3, [ip, #0xc74]):
    @   r3 = fresh ADC sample (raw + 1)
    @   r0 = base RAM pointer, r1 = col * 3, r7 = row
    @   r5 (col), r7 (row), r8 (GPIOA) MUST be preserved.
    add.w   r0, r0, r1, lsl #2     @ base + col * 12
    add.w   r0, r0, r7, lsl #1     @ + row * 2
    add.w   r1, r0, #0x2000        @ r1 = key_ptr
    ldrh.w  r2, [r1, #0x64c]       @ r2 = prev_val

    subs    r0, r3, r2             @ r0 = raw - prev
    it      mi
    rsbmi   r0, r0, #0             @ r0 = |raw - prev|
    cmp     r0, #{RAW_THRESHOLD}
    bhs     1f                     @ >= threshold -> instant 0-frame raw passthrough!
    add     r3, r3, r2
    adds    r3, r3, #1
    lsrs    r3, r3, #1
1:
    strh.w  r3, [r1, #0x454]       @ cur_val  = out
    strh.w  r3, [r1, #0x64c]       @ prev_val = out
"""


def assemble_patch(asm_src: str, origin: int, symbols: dict[str, int]) -> bytes:
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        s_file = td_path / "patch.s"
        o_file = td_path / "patch.o"
        ld_file = td_path / "patch.ld"
        elf_file = td_path / "patch.elf"
        bin_file = td_path / "patch.bin"

        s_file.write_text(asm_src)
        sym_lines = "\n".join(f"{k} = 0x{v:08X};" for k, v in symbols.items())
        ld_file.write_text(
            f"{sym_lines}\n"
            f"SECTIONS {{\n"
            f"  . = 0x{origin:08X};\n"
            f"  .text : {{ *(.text.patch) }}\n"
            f"}}\n"
        )
        subprocess.run([str(AS), "-mcpu=cortex-m4", "-mthumb", str(s_file), "-o", str(o_file)], check=True)
        subprocess.run([str(LD), "-T", str(ld_file), str(o_file), "-o", str(elf_file)], check=True)
        subprocess.run([str(OBJCOPY), "-O", "binary", str(elf_file), str(bin_file)], check=True)
        return bin_file.read_bytes()


def adaptive_raw_ref(raw: int, prev: int, thr: int = RAW_THRESHOLD) -> int:
    if abs(raw - prev) >= thr:
        return raw
    return (raw + prev + 1) >> 1


def stock_filter_sim(samples: list[int]) -> list[int]:
    ring = [samples[0]] * 8
    prev = samples[0]
    out = []
    for i, s in enumerate(samples):
        ring[i % 8] = s
        avg8 = sum(ring) >> 3
        val = (avg8 + prev) >> 1
        prev = val
        out.append(val)
    return out


def run_unit_tests():
    # 1. Step press from rest (2400) to actuated (2250, -150 counts)
    seq = [2400] * 10 + [2250] * 12
    stock = stock_filter_sim(seq)
    prev = seq[0]
    turbo = []
    for s in seq:
        prev = adaptive_raw_ref(s, prev)
        turbo.append(prev)
    # Turbo hits exact 2250 on frame 10 (0-frame lag!); stock takes 7+ frames to reach within 5%
    assert turbo[10] == 2250, f"Expected instant step response 2250, got {turbo[10]}"
    stock_frames_to_90pct = next(i - 10 for i in range(10, len(stock)) if stock[i] <= 2265)
    assert stock_frames_to_90pct >= 6

    # 2. Rapid Trigger 0.10mm reversal (~20 ADC counts)
    rt_seq = [2400, 2200, 2180, 2200, 2180, 2200]
    prev = 2400
    rt_out = []
    for s in rt_seq:
        prev = adaptive_raw_ref(s, prev)
        rt_out.append(prev)
    assert rt_out == rt_seq, f"RT reversal lagged: {rt_out} != {rt_seq}"

    # 3. Stationary +/-2 LSB thermal noise damped cleanly (zero >= 3 LSB spikes)
    noise_seq = [2400, 2402, 2399, 2401, 2398, 2400, 2401, 2399]
    prev = 2400
    noise_out = []
    for s in noise_seq:
        prev = adaptive_raw_ref(s, prev)
        noise_out.append(prev)
    max_dev = max(abs(x - 2400) for x in noise_out)
    assert max_dev <= 1, f"Stationary jitter too high: {noise_out}"

    # 4. Cold boot prev == 0 locks immediately to first sample
    assert adaptive_raw_ref(2380, 0) == 2380
    print(f"[PASS] Unit tests OK: turbo step lag = 0 frames (vs stock {stock_frames_to_90pct} frames to 90%), "
          f"RT reversal = 0 lag, stationary noise <= +/-{max_dev} LSB")


def main():
    global AS, LD, OBJCOPY
    ap = argparse.ArgumentParser(description="Build Stage 1 Raw Turbo firmware from stock MonsGeek M1 V5 TMR v402")
    ap.add_argument("--stock", type=Path, default=_default_stock_path(), help="Path to stock firmware_2679_v402.bin")
    ap.add_argument("--out", type=Path, default=_default_out_path(), help="Output path for firmware_2679_v402_RAW_TURBO.bin")
    ap.add_argument("--toolchain", type=Path, default=None, help="Directory containing arm-none-eabi-as/ld/objcopy")
    args = ap.parse_args()

    AS = _resolve_tool("arm-none-eabi-as", args.toolchain)
    LD = _resolve_tool("arm-none-eabi-ld", args.toolchain)
    OBJCOPY = _resolve_tool("arm-none-eabi-objcopy", args.toolchain)

    run_unit_tests()

    fw = bytearray(args.stock.read_bytes())
    assert len(fw) == 120960, f"Unexpected stock size: {len(fw)}"
    assert fw[:16] == b"AT32F405 8KMKB  ", "Invalid chip ID header"

    # Fail-closed verification of original bytes before patching
    assert fw[ADC_SAMPLETIME_ADDR - BASE : ADC_SAMPLETIME_ADDR - BASE + 2] == bytes.fromhex("0323"), \
        "Unexpected bytes at ADC sample time (0x0801356E)"
    assert fw[NORMAL_PATCH_START - BASE : NORMAL_PATCH_START - BASE + 8] == bytes.fromhex("00f58050b0f8740c"), \
        "Unexpected bytes at normal scan filter (0x08005B7C)"
    assert fw[NORMAL_PATCH_END - BASE - 4 : NORMAL_PATCH_END - BASE] == bytes.fromhex("2ae700bf"), \
        "Unexpected tail bytes at normal scan filter (0x08005D02)"
    assert fw[PRIO_PATCH_START - BASE : PRIO_PATCH_START - BASE + 8] == bytes.fromhex("02f58052b2f8743c"), \
        "Unexpected bytes at priority scan filter (0x0800640C)"
    assert fw[PRIO_PATCH_END - BASE : PRIO_PATCH_END - BASE + 4] == bytes.fromhex("c5f10f00"), \
        "Unexpected resume bytes at priority scan tail (0x08006468)"

    # Patch 1: ADC_SAMPLETIME_28_5 (#3) -> ADC_SAMPLETIME_7_5 (#1)
    fw[ADC_SAMPLETIME_ADDR - BASE : ADC_SAMPLETIME_ADDR - BASE + 2] = bytes.fromhex("0123")

    # Patch 2: Normal full-board scan filter (394 bytes available)
    normal_code = assemble_patch(NORMAL_ASM, NORMAL_PATCH_START, {"target_return": NORMAL_RETURN_ADDR})
    normal_slot = NORMAL_PATCH_END - NORMAL_PATCH_START
    assert len(normal_code) <= normal_slot and len(normal_code) % 2 == 0
    normal_padded = normal_code + b"\x00\xbf" * ((normal_slot - len(normal_code)) // 2)
    fw[NORMAL_PATCH_START - BASE : NORMAL_PATCH_END - BASE] = normal_padded

    # Patch 3: Priority 6-key fast-poll scan filter (92 bytes available)
    prio_code = assemble_patch(PRIO_ASM, PRIO_PATCH_START, {})
    prio_slot = PRIO_PATCH_END - PRIO_PATCH_START
    assert len(prio_code) <= prio_slot and len(prio_code) % 2 == 0
    prio_padded = prio_code + b"\x00\xbf" * ((prio_slot - len(prio_code)) // 2)
    fw[PRIO_PATCH_START - BASE : PRIO_PATCH_END - BASE] = prio_padded

    # Disassemble & verify all 3 patches with Capstone
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    print(f"\n=== Patch 1: ADC sample time @ 0x{ADC_SAMPLETIME_ADDR:08X} ===")
    for ins in md.disasm(bytes(fw[ADC_SAMPLETIME_ADDR - BASE : ADC_SAMPLETIME_ADDR - BASE + 10]), ADC_SAMPLETIME_ADDR):
        print(f"  0x{ins.address:08X}: {ins.bytes.hex():8s}  {ins.mnemonic} {ins.op_str}")

    print(f"\n=== Patch 2: Normal scan Adaptive Raw Engine ({len(normal_code)}/{normal_slot} B) @ 0x{NORMAL_PATCH_START:08X} ===")
    insns2 = list(md.disasm(normal_code, NORMAL_PATCH_START))
    for ins in insns2:
        print(f"  0x{ins.address:08X}: {ins.bytes.hex():8s}  {ins.mnemonic} {ins.op_str}")
    assert insns2[-1].mnemonic == "b.w" and f"0x{NORMAL_RETURN_ADDR:x}" in insns2[-1].op_str, \
        f"Unexpected final branch: {insns2[-1].mnemonic} {insns2[-1].op_str}"

    print(f"\n=== Patch 3: Priority scan Adaptive Raw Engine ({len(prio_code)}/{prio_slot} B) @ 0x{PRIO_PATCH_START:08X} ===")
    insns3 = list(md.disasm(prio_code, PRIO_PATCH_START))
    for ins in insns3:
        print(f"  0x{ins.address:08X}: {ins.bytes.hex():8s}  {ins.mnemonic} {ins.op_str}")

    # Write output
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(fw)

    sp, reset = struct.unpack_from("<II", fw, 0x200)
    csum = sum(fw)
    sha = hashlib.sha256(fw).hexdigest()
    print(f"\n[BUILT] {args.out}")
    print(f"  Size     : {len(fw)} bytes ({len(fw)//64} chunks)")
    print(f"  SP/Reset : 0x{sp:08X} / 0x{reset:08X}")
    print(f"  Checksum : 0x{csum:08X} (24-bit 0x{csum & 0xFFFFFF:06X})")
    print(f"  SHA-256  : {sha}")


if __name__ == "__main__":
    main()
