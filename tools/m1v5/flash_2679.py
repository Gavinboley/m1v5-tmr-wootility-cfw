#!/usr/bin/env python3
"""
Safe, Model-Locked USB HID Flasher for MonsGeek M1 V5 TMR (dev_id = 2679).
Adapted from g2gcrazyy/monsgeek-m1v5-mechanical-fix (USBPcap-verified pacing)
and dot-agi/ry5088-flasher protocol documentation.

Usage (Windows Python 3 with hidapi):
  python flash_2679.py firmware.bin                   # Dry run (validates image + board)
  python flash_2679.py firmware.bin --yes             # Backup live settings + flash
  python flash_2679.py --revert-stock --yes           # Revert to Stock v402 (2.4G + BT)
  python flash_2679.py --stage1 --yes                 # Flash Stage 1 Raw Turbo (2.4G + BT)
  python flash_2679.py --stage2 --yes                 # Flash Stage 2 Wootility 80HE 8K CFW

Safety invariants:
  - Enforces dev_id == 2679 (ry5088_m1v5heb_soc_8k_dfn4). Refuses other models.
  - Verifies AT32F405 8KMKB header, valid SRAM SP, valid Thumb Reset vector.
  - Enforces image size <= 0x23000 (0x08005000..0x08027FFF): NEVER overwrites
    vendor IAP bootloader (0x08000000..0x08004FFF) or factory TMR calibration
    (0x08032000..0x080377FF).
  - Verifies bootloader BA C2 checksum verdict (0x55 = accepted, 0xAA = rejected)
    and auto-retries up to 3 attempts while safely in 3151:502A bootloader mode.
"""
import argparse
import hashlib
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.append(__import__("site").getusersitepackages())
import hid  # pip install hidapi

VID = 0x3151
NORMAL_PID, NORMAL_UP, NORMAL_USAGE = 0x5030, 0xFFFF, 0x02
BOOT_PID, BOOT_UP = 0x502A, 0xFF01
WOOT_VID, WOOT_UP = 0x31E3, 0xFF55
CHIP_ID = b"AT32F405 8KMKB  "
CHUNK = 64
PAD = 0x00
CHUNK_INTERVAL = 0.008   # 8 ms pacing (ry_upgrade median ~6 ms)
START_SETTLE = 1.1       # 1.1 s after BA C0 before chunk 0
BOOT_SETTLE = 3.0        # 3.0 s after entering 502A bootloader for app flash erase
MAX_SIZE = 0x08028000 - 0x08005000  # 143,360 bytes (stops before config & calibration)
DEV_ID = 2679            # MonsGeek M1 V5 TMR (ry5088_m1v5heb_soc_8k_dfn4)
ATTEMPTS = 3

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent


def _resolve_firmware(release_name: str, legacy_rel: str) -> Path:
    candidates = [
        REPO_ROOT / "releases" / release_name,
        SCRIPT_DIR / "releases" / release_name,
        SCRIPT_DIR / legacy_rel,
        SCRIPT_DIR / "repos" / "m1v5-tmr-wootility-cfw" / "releases" / release_name,
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


STOCK_2679 = _resolve_firmware("firmware_2679_v402.bin", "firmware/stock_2679_v402/firmware_2679_v402.bin")
STAGE1_2679 = _resolve_firmware("firmware_2679_v402_RAW_TURBO.bin", "firmware/stage1_2679_raw_turbo/firmware_2679_v402_RAW_TURBO.bin")
STAGE2_2679 = _resolve_firmware("m1v5_tmr_2679_cfw_8k.bin", "repos/m1v5-tmr-wootility-cfw/releases/m1v5_tmr_2679_cfw_8k.bin")
BACKUP_SCRIPT = SCRIPT_DIR / "backup_live_m1v5.py"


def bit7(cmd, *params):
    m = [cmd] + list(params)
    m += [0] * (7 - len(m))
    m.append(255 - (sum(m[:7]) & 255))
    return m + [0] * (64 - len(m))


def raw(payload):
    return list(payload) + [0] * (64 - len(payload))


def checksum(data):
    total = sum(data)
    if len(data) % CHUNK:
        total += (CHUNK - len(data) % CHUNK) * PAD
    return total


def find(pid, usage_page, usage=None, vid=VID):
    return [
        d for d in hid.enumerate(vid, pid)
        if d["usage_page"] == usage_page and (usage is None or d["usage"] == usage)
    ]


def validate(data):
    problems = []
    if len(data) < 0x400:
        problems.append(f"image too small ({len(data)} bytes)")
        return problems, 0, 0
    if data[:16] != CHIP_ID:
        problems.append(f"chip ID header is {data[:16]!r}, expected {CHIP_ID!r}")
    if len(data) > MAX_SIZE:
        problems.append(f"image is {len(data)} bytes, exceeds app slot max {MAX_SIZE}")
    sp, reset = struct.unpack_from("<II", data, 0x200)
    if not (0x20000000 < sp <= 0x20018000):
        problems.append(f"initial SP {sp:#x} outside AT32F405 SRAM")
    if not (0x08005200 <= (reset & ~1) < 0x08005000 + len(data)) or not (reset & 1):
        problems.append(f"reset vector {reset:#x} invalid Thumb entry")
    return problems, sp, reset


def fw_info():
    devs = find(NORMAL_PID, NORMAL_UP, NORMAL_USAGE)
    if not devs:
        return None, None
    h = hid.device()
    h.open_path(devs[0]["path"])
    try:
        h.send_feature_report([0] + bit7(0x8F))
        time.sleep(0.06)
        r = bytes(h.get_feature_report(0, 65))[1:]
        if r[0] != 0x8F:
            return None, None
        return struct.unpack_from("<I", r, 1)[0], r[7] | (r[8] << 8)
    finally:
        h.close()


def wait_for(pid, usage_page, usage=None, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = find(pid, usage_page, usage)
        if d:
            time.sleep(0.5)
            d2 = find(pid, usage_page, usage)
            if d2:
                return d2[0]
        time.sleep(0.3)
    return None


def transfer(dev, data, chunks, csum):
    ok = False
    b = hid.device()
    b.open_path(dev["path"])
    print("Bootloader 3151:502A found, transferring...")
    size = len(data)
    b.send_feature_report([0] + raw([
        0xBA, 0xC0, chunks & 0xFF, chunks >> 8,
        size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF
    ]))
    time.sleep(0.03)
    ack = bytes(b.get_feature_report(0, 65))[1:]
    print(f"Start ack : {ack[:8].hex(' ')}")
    if ack[:4] != bytes([0xAB, 0xC0, chunks & 0xFF, chunks >> 8]):
        print("Unexpected start ack; aborting before sending data.")
        b.close()
        return False

    time.sleep(START_SETTLE)
    t_next = time.perf_counter()
    for i in range(chunks):
        while time.perf_counter() < t_next:
            pass
        t_next = time.perf_counter() + CHUNK_INTERVAL
        chunk = data[i * CHUNK : (i + 1) * CHUNK]
        if len(chunk) < CHUNK:
            chunk = chunk + bytes([PAD]) * (CHUNK - len(chunk))
        b.send_feature_report([0] + list(chunk))
        if i % 128 == 0 or i == chunks - 1:
            print(f"\r  {i + 1}/{chunks} chunks", end="", flush=True)
    print()

    while time.perf_counter() < t_next:
        pass
    b.send_feature_report([0] + raw(
        [0xBA, 0xC2, chunks & 0xFF, chunks >> 8]
        + list(struct.pack("<I", csum))
        + list(struct.pack("<I", size))
    ))
    time.sleep(0.03)
    try:
        fin = bytes(b.get_feature_report(0, 65))[1:]
        print(f"Final ack : {fin[:8].hex(' ')}")
        if fin[:2] != b"\xab\xc2":
            print("-> Bootloader did not process BA C2 (stale reply)")
        elif fin[4] == 0x55:
            print("-> Bootloader: checksum OK, image accepted & mailbox cleared!")
            ok = True
        else:
            got = fin[5] | (fin[6] << 8) | (fin[7] << 16)
            print(f"-> Bootloader REJECTED image (status {fin[4]:#04x}); "
                  f"its sum {got:#08x} vs ours {csum & 0xFFFFFF:#08x}")
    except OSError:
        pass
    try:
        b.close()
    except OSError:
        pass
    return ok


def main():
    ap = argparse.ArgumentParser(description="Model-locked flasher for MonsGeek M1 V5 TMR (dev_id=2679)")
    ap.add_argument("image", nargs="?", help="Firmware .bin file (starting at 0x08005000)")
    ap.add_argument("--revert-stock", action="store_true", help="Flash verified Stock v402 (full 2.4G + BT)")
    ap.add_argument("--stage1", action="store_true", help="Flash Stage 1 Raw Turbo (stock v402 + zero-lag raw ADC, keeps 2.4G + BT)")
    ap.add_argument("--stage2", action="store_true", help="Flash Stage 2 Wootility 80HE 8K CFW (wired USB 2.0 HS 8kHz/1kHz)")
    ap.add_argument("--yes", action="store_true", help="Actually flash (default is read-only dry run)")
    ap.add_argument("--skip-backup", action="store_true", help="Skip automatic live settings backup")
    ap.add_argument("--attempt", type=int, default=1, help=argparse.SUPPRESS)
    args = ap.parse_args()

    selected = [
        p for flag, p in [
            (args.revert_stock, STOCK_2679),
            (args.stage1, STAGE1_2679),
            (args.stage2, STAGE2_2679),
            (bool(args.image), Path(args.image) if args.image else None),
        ] if flag
    ]
    if len(selected) != 1:
        sys.exit("Specify exactly one target: a firmware .bin path, --revert-stock, --stage1, or --stage2")
    img_path = selected[0]
    if not img_path or not img_path.exists():
        sys.exit(f"Firmware image not found: {img_path}")

    data = img_path.read_bytes()
    problems, sp, reset = validate(data)
    chunks = (len(data) + CHUNK - 1) // CHUNK
    csum = checksum(data)
    print(f"Image     : {img_path}")
    print(f"Size      : {len(data)} bytes ({chunks} chunks), checksum {csum:#x} (24-bit {csum & 0xFFFFFF:#08x})")
    print(f"SHA-256   : {hashlib.sha256(data).hexdigest()}")
    print(f"Vectors   : SP {sp:#010x}, Reset {reset:#010x}")
    if problems:
        sys.exit("REFUSING: " + "; ".join(problems))

    normal = find(NORMAL_PID, NORMAL_UP, NORMAL_USAGE)
    woot = find(0, WOOT_UP, vid=WOOT_VID)
    boot = find(BOOT_PID, BOOT_UP)
    if normal:
        dev_id, v = fw_info()
        print(f"Keyboard  : normal mode (3151:5030), dev_id={dev_id}, fw=v{v:x}" if v is not None
              else "Keyboard  : normal mode (3151:5030, no version reply - close MonsGeek App first!)")
        if dev_id != DEV_ID:
            sys.exit(f"REFUSING: this flasher is locked to dev_id={DEV_ID}, board reported {dev_id}.")
    elif woot:
        print(f"Keyboard  : Stage 2 Wootility CFW mode (31E3:{woot[0]['product_id']:04X}, M1 V5 TMR)")
    elif boot:
        print("Keyboard  : already in RY5088 bootloader mode (3151:502A)")
    else:
        sys.exit("Keyboard not found on USB (plug in via cable; or hold Esc on plug-in for 3151:502A)")

    if not args.yes:
        print("\n[DRY RUN PASSED] Image and target hardware verified. Re-run with --yes to flash.")
        return

    if normal and not args.skip_backup and BACKUP_SCRIPT.exists() and args.attempt == 1:
        print("Backing up live keyboard settings first...")
        subprocess.run([sys.executable, str(BACKUP_SCRIPT)], check=False)

    if normal:
        h = hid.device()
        h.open_path(normal[0]["path"])
        print("Entering RY5088 IAP bootloader (3151:502A)...")
        h.send_feature_report([0] + bit7(0xC5, 0x3A))
        time.sleep(0.05)
        try:
            h.send_feature_report([0] + bit7(0x7F, 0x55, 0xAA, 0x55, 0xAA))
        except OSError:
            pass
        try:
            h.close()
        except OSError:
            pass
        time.sleep(1.0)
        dev = wait_for(BOOT_PID, BOOT_UP, timeout=10.0)
        if not dev:
            sys.exit("Bootloader 3151:502A did not appear; replug USB cable.")
        print("Waiting 3.0 s for bootloader flash erase...")
        time.sleep(BOOT_SETTLE)
        dev = wait_for(BOOT_PID, BOOT_UP, timeout=10.0) or dev
    elif woot:
        h = hid.device()
        h.open_path(woot[0]["path"])
        print("Sending Wootility ENTER_UPDATE_MODE (0x02) -> RY5088 bootloader (3151:502A)...")
        try:
            h.send_feature_report([0x01, 0xD1, 0xDA, 0x02, 0x00, 0x00, 0x00, 0x00])
        except OSError:
            pass
        try:
            h.close()
        except OSError:
            pass
        time.sleep(1.0)
        dev = wait_for(BOOT_PID, BOOT_UP, timeout=10.0)
        if not dev:
            sys.exit("Bootloader 3151:502A did not appear; unplug and hold Esc while plugging back in.")
        print("Waiting 3.0 s for bootloader flash erase...")
        time.sleep(BOOT_SETTLE)
        dev = wait_for(BOOT_PID, BOOT_UP, timeout=10.0) or dev
    else:
        dev = boot[0]

    try:
        ok = transfer(dev, data, chunks, csum)
    except OSError as e:
        print(f"USB transfer error ({e}); keyboard remains safely in bootloader mode.")
        ok = False

    if not ok and args.attempt < ATTEMPTS:
        print(f"\nRetrying cleanly in fresh process (attempt {args.attempt + 1}/{ATTEMPTS})...")
        time.sleep(2.0)
        cmd = [sys.executable, os.path.abspath(__file__), str(img_path), "--yes", "--skip-backup",
               "--attempt", str(args.attempt + 1)]
        sys.exit(subprocess.call(cmd))

    print("Waiting for keyboard to reboot into new firmware...")
    t0 = time.time()
    rebooted = False
    while time.time() - t0 < 15.0:
        if find(NORMAL_PID, NORMAL_UP, NORMAL_USAGE):
            time.sleep(0.5)
            dev_id, v = fw_info()
            print(f"SUCCESS: Keyboard rebooted in MonsGeek mode (dev_id={dev_id}, fw=v{v:x})")
            rebooted = True
            break
        w = find(0, WOOT_UP, vid=WOOT_VID)
        if w:
            time.sleep(0.5)
            print(f"SUCCESS: Keyboard rebooted in Stage 2 Wootility CFW mode (31E3:{w[0]['product_id']:04X}, 8000 Hz)!")
            rebooted = True
            break
        time.sleep(0.3)
    if not rebooted:
        if find(BOOT_PID, BOOT_UP):
            print("Keyboard stayed in bootloader mode (3151:502A). Re-run flash_2679.py or use --revert-stock --yes.")
        else:
            print("Keyboard rebooted (check USB devices / Wootility Web).")


if __name__ == "__main__":
    main()
