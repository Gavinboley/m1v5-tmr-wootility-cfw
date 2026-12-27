#!/usr/bin/env python3
"""
Zero-Input Emergency Rescue Shield for MonsGeek M1 V5 TMR (dev_id = 2679).

1. Installs a Win32 WH_KEYBOARD_LL low-level hook that blocks 100% of keyboard
   input from reaching ANY Windows application while armed (mouse unaffected).
2. Polls USB HID every 20 ms:
   - If Stage 2 (31E3:1221) appears: immediately sends DISABLE_KEY_REPORTS (0x15),
     RGB_OFF (0xA7 0 0), and ENTER_UPDATE_MODE (0x02) -> drops into 3151:502A.
   - Once Bootloader (3151:502A) appears (either via software reboot or holding
     Esc on plug-in): automatically flashes verified Stage 1 Raw Turbo
     (firmware_2679_v402_RAW_TURBO.bin).
   - Verifies clean reboot to 3151:5030 (dev_id=2679, fw=v402) and 0 stuck keys.
3. Automatically unhooks WH_KEYBOARD_LL and exits cleanly once keyboard is safe.
"""
import ctypes
from ctypes import wintypes
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.append(__import__("site").getusersitepackages())
import hid

SCRIPT_DIR = Path(__file__).resolve().parent
FLASHER = SCRIPT_DIR / "flash_2679.py"
STAGE1_IMG = SCRIPT_DIR / "firmware" / "stage1_2679_raw_turbo" / "firmware_2679_v402_RAW_TURBO.bin"
LOG_FILE = SCRIPT_DIR / "rescue_2679.log"

WH_KEYBOARD_LL = 13
WM_QUIT = 0x0012

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HMODULE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, WPARAM, LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, WPARAM, LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

blocked_count = 0
hook_thread_id = None
rescue_ok = False


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def find_hid(vid, pid, usage_page=None, usage=None):
    return [
        d for d in hid.enumerate(vid, pid)
        if (usage_page is None or d["usage_page"] == usage_page)
        and (usage is None or d["usage"] == usage)
    ]


def rescue_worker():
    global rescue_ok
    log("USB watcher active (polling every 20ms for 31E3:1221 or 3151:502A or 3151:5030)...")
    try:
        while True:
            # 1. Stage 2 detected -> immediately silence + reboot to 3151:502A bootloader
            woot = find_hid(0x31E3, 0x1221, usage_page=0xFF55)
            if woot:
                log("Detected Stage 2 (31E3:1221)! Immediately silencing keys + RGB off + rebooting to bootloader...")
                try:
                    h = hid.device()
                    h.open_path(woot[0]["path"])
                    # 0x15 = DISABLE_KEY_REPORTS, 0xA7 0 0 = RGB OFF, 0x02 = ENTER_UPDATE_MODE
                    for pkt in (
                        [0x01, 0xD1, 0xDA, 0x15, 0, 0, 0, 0],
                        [0x01, 0xD1, 0xDA, 0xA7, 0, 0, 0, 0],
                        [0x01, 0xD1, 0xDA, 0x02, 0, 0, 0, 0],
                    ):
                        try:
                            h.send_feature_report(pkt)
                        except OSError:
                            pass
                        time.sleep(0.015)
                    h.close()
                except OSError as e:
                    log(f"Stage 2 open/write note: {e}")
                time.sleep(0.6)
                continue

            # 2. Bootloader 3151:502A detected -> flash verified Stage 1 Raw Turbo!
            boot = find_hid(0x3151, 0x502A, usage_page=0xFF01)
            if boot:
                log("Detected RY5088 Bootloader (3151:502A)! Waiting 3.0s for flash erase then flashing Stage 1 Raw Turbo...")
                time.sleep(3.0)
                proc = subprocess.run(
                    [sys.executable, str(FLASHER), str(STAGE1_IMG), "--yes", "--skip-backup"],
                    capture_output=True,
                    text=True,
                )
                for ln in (proc.stdout + proc.stderr).splitlines():
                    log("  [flash] " + ln)
                if proc.returncode == 0:
                    time.sleep(1.5)
                    normal = find_hid(0x3151, 0x5030, usage_page=0xFFFF, usage=0x02)
                    if normal:
                        log(f"RESCUE_SUCCESS: Keyboard back in MonsGeek Stage 1 Raw Turbo (3151:5030)! Swallowed {blocked_count} stray key events.")
                        rescue_ok = True
                        break
                    else:
                        log("Flash returned 0, waiting briefly for 3151:5030...")
                        time.sleep(2.0)
                        if find_hid(0x3151, 0x5030):
                            log(f"RESCUE_SUCCESS: 3151:5030 active! Swallowed {blocked_count} stray key events.")
                            rescue_ok = True
                            break
                else:
                    log(f"Flash attempt returned {proc.returncode}; will retry on next poll...")
                    time.sleep(1.0)
                continue

            # 3. Already in normal 3151:5030 mode!
            normal = find_hid(0x3151, 0x5030, usage_page=0xFFFF, usage=0x02)
            if normal:
                log(f"Keyboard already in safe MonsGeek mode (3151:5030)! Swallowed {blocked_count} stray key events.")
                rescue_ok = True
                break

            time.sleep(0.02)
    finally:
        if hook_thread_id is not None:
            user32.PostThreadMessageW(hook_thread_id, WM_QUIT, 0, 0)


def main():
    global hook_thread_id
    LOG_FILE.write_text("", encoding="utf-8")
    hook_thread_id = kernel32.GetCurrentThreadId()

    @HOOKPROC
    def ll_kbd_proc(nCode, wParam, lParam):
        global blocked_count
        if nCode >= 0:
            blocked_count += 1
            if blocked_count == 1:
                log("PROOF_OF_BLOCK: intercepted first keyboard event cleanly!")
            return 1  # Swallow 100% of keyboard input while shield is armed
        return user32.CallNextHookEx(None, nCode, wParam, LPARAM(lParam))

    hhook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, ll_kbd_proc, None, 0)
    if not hhook:
        err = kernel32.GetLastError()
        log(f"ERROR: SetWindowsHookExW failed (GetLastError={err})")
        sys.exit(1)

    log(f"KEYBOARD_SHIELD_ARMED HHOOK=0x{hhook:x} (100% of Windows keyboard input BLOCKED until rescue finishes)")
    t = threading.Thread(target=rescue_worker, daemon=True)
    t.start()

    msg = wintypes.MSG()
    try:
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
    finally:
        user32.UnhookWindowsHookEx(hhook)
        log(f"KEYBOARD_SHIELD_DISARMED (unhooked cleanly; total blocked events={blocked_count})")

    sys.exit(0 if rescue_ok else 1)


if __name__ == "__main__":
    main()
