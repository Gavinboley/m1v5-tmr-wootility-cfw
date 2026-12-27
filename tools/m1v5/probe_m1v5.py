import hid
import struct
import time

devs = [d for d in hid.enumerate(0x3151, 0x5030)]
for d in devs:
    p = d["path"].decode(errors="ignore")
    print(f"IF={d['interface_number']} UP=0x{d['usage_page']:04x} U=0x{d['usage']:04x} rel=0x{d['release_number']:04x} prod={d['product_string']!r} path={p[:70]}")

target = next((d for d in devs if d["usage_page"] == 0xFFFF and d["usage"] == 0x02), None)
if not target:
    target = next((d for d in devs if d["usage_page"] == 0xFFFF), None)
if not target:
    print("No vendor interface found")
    raise SystemExit(1)

h = hid.device()
h.open_path(target["path"])

def cmd(b):
    pkt = bytearray(65)
    pkt[0] = 0
    for i, v in enumerate(b):
        pkt[1 + i] = v
    pkt[8] = (255 - (sum(pkt[1:8]) & 0xFF)) & 0xFF
    h.send_feature_report(bytes(pkt))
    time.sleep(0.035)
    return bytes(h.get_feature_report(0, 65))

r8f = cmd([0x8F])
dev_id = struct.unpack_from("<I", r8f, 2)[0]
fw_ver = struct.unpack_from("<H", r8f, 8)[0]
print(f"\nGET_USB_VERSION (0x8F): dev_id={dev_id}, fw_ver=0x{fw_ver:04X} (dec {fw_ver}), raw={r8f[1:18].hex()}")

r80 = cmd([0x80])
print(f"GET_RF_VERSION  (0x80): raw={r80[1:18].hex()}")

r83 = cmd([0x83])
rates = {0: 8000, 1: 4000, 2: 2000, 3: 1000, 4: 500, 5: 250, 6: 125}
print(f"GET_REPORT      (0x83): byte2={r83[2]} byte3={r83[3]} ({rates.get(r83[3], '?')} Hz), raw={r83[1:12].hex()}")

r84 = cmd([0x84])
print(f"GET_PROFILE     (0x84): profile={r84[2]}, raw={r84[1:12].hex()}")

r86 = cmd([0x86])
print(f"GET_DEBOUNCE    (0x86): debounce={r86[2]} ms, raw={r86[1:12].hex()}")

r87 = cmd([0x87])
print(f"GET_LEDPARAM    (0x87): raw={r87[1:12].hex()}")

r89 = cmd([0x89])
print(f"GET_KBOPTION    (0x89): raw={r89[1:16].hex()}")

re6 = cmd([0xE6])
print(f"GET_FEATURE_LIST(0xE6): raw={re6[1:16].hex()}")

r91 = cmd([0x91])
print(f"GET_SLEEPTIME   (0x91): raw={r91[1:18].hex()}")

# Also check switch types (GET_MULTI_MAGNETISM sub=252, page 0..1)
sw_types = bytearray()
for pg in range(3):
    r = cmd([0xE5, 252, 1, pg])
    sw_types.extend(r[2:58])
from collections import Counter
print(f"SWITCH_TYPES (0xE5/252): counts={dict(Counter(sw_types[:96]))}")

# Check key modes (GET_MULTI_MAGNETISM sub=7)
modes = bytearray()
for pg in range(3):
    r = cmd([0xE5, 7, 1, pg])
    modes.extend(r[2:58])
print(f"KEY_MODES    (0xE5/7)  : counts={dict(Counter(modes[:96]))}")

# Check precision / actuation sample (sub=0, page 0)
act = cmd([0xE5, 0, 1, 0])
vals = [struct.unpack_from("<H", act, 2 + 2*i)[0] for i in range(16)]
print(f"ACTUATION    (0xE5/0)  : first 16 u16={vals}")

h.close()
