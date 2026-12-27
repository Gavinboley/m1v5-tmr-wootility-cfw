#!/usr/bin/env python3
"""
Controlled Windows WH_KEYBOARD_LL Keyboard Blocker Shield.
Blocks 100% of keyboard input while active (mouse unaffected), logs exact
blocked event count to shield_kbd.log, and disarms cleanly when shield_kbd.stop
appears (or after max_seconds safety timeout).
"""
import ctypes
from ctypes import wintypes
import sys
import threading
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
STOP_FILE = SCRIPT_DIR / "shield_kbd.stop"
LOG_FILE = SCRIPT_DIR / "shield_kbd.log"
COUNT_FILE = SCRIPT_DIR / "shield_kbd.count"

WH_KEYBOARD_LL = 13
WM_QUIT = 0x0012
MAX_SECONDS = 180.0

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
hook_tid = None


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def watcher():
    t0 = time.monotonic()
    while time.monotonic() - t0 < MAX_SECONDS:
        COUNT_FILE.write_text(str(blocked_count), encoding="utf-8")
        if STOP_FILE.exists():
            log("STOP_FILE detected; disarming shield cleanly.")
            break
        time.sleep(0.05)
    else:
        log("MAX_SECONDS watchdog reached; disarming shield cleanly.")
    if hook_tid is not None:
        user32.PostThreadMessageW(hook_tid, WM_QUIT, 0, 0)


def main():
    global hook_tid
    if STOP_FILE.exists():
        STOP_FILE.unlink()
    LOG_FILE.write_text("", encoding="utf-8")
    COUNT_FILE.write_text("0", encoding="utf-8")
    hook_tid = kernel32.GetCurrentThreadId()

    @HOOKPROC
    def ll_kbd(nCode, wParam, lParam):
        global blocked_count
        if nCode >= 0:
            blocked_count += 1
            if blocked_count <= 5:
                log(f"BLOCKED_EVENT #{blocked_count} (wParam={wParam:#x})")
            return 1
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    hhook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, ll_kbd, None, 0)
    if not hhook:
        log(f"ERROR: SetWindowsHookExW failed ({kernel32.GetLastError()})")
        sys.exit(1)

    log(f"SHIELD_ARMED HHOOK=0x{hhook:x}")
    threading.Thread(target=watcher, daemon=True).start()
    msg = wintypes.MSG()
    try:
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
    finally:
        user32.UnhookWindowsHookEx(hhook)
        COUNT_FILE.write_text(str(blocked_count), encoding="utf-8")
        log(f"SHIELD_DISARMED total_blocked={blocked_count}")


if __name__ == "__main__":
    main()
