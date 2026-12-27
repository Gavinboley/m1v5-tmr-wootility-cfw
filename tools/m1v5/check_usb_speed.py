import ctypes
import struct
import winreg
from ctypes import wintypes

k32 = ctypes.windll.kernel32
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x00220448

hub_paths = []
key = winreg.OpenKey(
    winreg.HKEY_LOCAL_MACHINE,
    r"SYSTEM\CurrentControlSet\Control\DeviceClasses\{f18a0e88-c30c-11d0-8815-00a0c906bed8}",
)
for i in range(128):
    try:
        sub = winreg.EnumKey(key, i)
    except OSError:
        break
    if "ROOT_HUB30" in sub.upper() and "49CBC56" in sub.upper():
        hub_paths.append("\\\\?\\" + sub[4:])

print("Hub paths:", hub_paths)
for hp in hub_paths:
    h = k32.CreateFileW(hp, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if h in (-1, 0xFFFFFFFFFFFFFFFF):
        print("Open failed:", hp, ctypes.GetLastError())
        continue
    buf = ctypes.create_string_buffer(1024)
    ctypes.memmove(buf, ctypes.byref(wintypes.DWORD(2)), 4)
    br = wintypes.DWORD(0)
    ok = k32.DeviceIoControl(
        h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, buf, len(buf), buf, len(buf), ctypes.byref(br), None
    )
    if ok:
        (
            port, bLen, bType, bcdUSB, devCls, devSub, devProt, maxPkt,
            vid, pid, bcdDev, iMfg, iProd, iSer, nCfg, curCfg,
            speed, isHub, devAddr, numPipes, status,
        ) = struct.unpack_from("<IBBHBBBBHHHBBBBBBBHII", buf.raw, 0)
        spd_map = {0: "LowSpeed(1.5M)", 1: "FullSpeed(12M)", 2: "HighSpeed(480M)", 3: "SuperSpeed(5G)"}
        print(
            f"Port {port}: VID={vid:04X} PID={pid:04X} bcdUSB={bcdUSB:04X} "
            f"speed={spd_map.get(speed, speed)} status={status} openPipes={numPipes}"
        )
        off = 35
        for _ in range(min(numPipes, 16)):
            eLen, eType, eAddr, eAttr, eMaxPkt, eInt, sched = struct.unpack_from("<BBBBHBI", buf.raw, off)
            off += 11
            rate_str = ""
            if speed == 2 and (eAttr & 3) == 3:
                us = (1 << (eInt - 1)) * 125
                rate_str = f" -> {1000000 // us} Hz ({us} us)"
            elif speed == 1 and (eAttr & 3) == 3:
                rate_str = f" -> {1000 // max(1, eInt)} Hz ({eInt} ms)"
            print(f"  EP 0x{eAddr:02X} attr=0x{eAttr:02X} maxPkt={eMaxPkt} bInterval={eInt}{rate_str}")
    else:
        print("IOCTL failed:", ctypes.GetLastError())
    k32.CloseHandle(h)
