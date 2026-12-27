import hid, json, struct, time
from datetime import datetime

devs = [d for d in hid.enumerate(0x3151, 0x5030)]
target = next((d for d in devs if d["usage_page"] == 0xFFFF and d["usage"] == 0x02), None)
if not target:
    raise SystemExit("Keyboard not found")

h = hid.device()
h.open_path(target["path"])

def cmd(b):
    pkt = bytearray(65)
    pkt[0] = 0
    for i, v in enumerate(b):
        pkt[1 + i] = v
    pkt[8] = (255 - (sum(pkt[1:8]) & 0xFF)) & 0xFF
    h.send_feature_report(bytes(pkt))
    time.sleep(0.025)
    return bytes(h.get_feature_report(0, 65))

def read_mag_table(sub, pages=4):
    out = bytearray()
    for pg in range(pages):
        r = cmd([0xE5, sub, 1, pg])
        out.extend(r[2:58])
    return bytes(out)

r8f = cmd([0x8F])
dev_id = struct.unpack_from("<I", r8f, 2)[0]
fw_ver = struct.unpack_from("<H", r8f, 8)[0]
r83 = cmd([0x83])
r84 = cmd([0x84])
r86 = cmd([0x86])
r87 = cmd([0x87])
r89 = cmd([0x89])
r91 = cmd([0x91])

# Read magnetism tables for current profile
act_raw = read_mag_table(0, 5)
rel_raw = read_mag_table(1, 5)
rtp_raw = read_mag_table(2, 5)
rtr_raw = read_mag_table(3, 5)
dzb_raw = read_mag_table(6, 5)
dzt_raw = read_mag_table(251, 5)
mode_raw = read_mag_table(7, 3)
sw_raw = read_mag_table(252, 3)

# Parse u16 big/little endian? Notice earlier first 16 u16 were [6400, ..., 2560]!
# Wait: 6400 = 0x1900 -> big endian 0x0019 = 25 (0.25mm)! 2560 = 0x0A00 -> big endian 0x000A = 10 (0.10mm)!
# Let's check both bytes!
print(f"Device: dev_id={dev_id} fw=v{fw_ver:04x}")
print(f"Polling idx={r83[3]} (0=8kHz) | Profile={r84[2]} | Debounce={r86[2]}ms")
print(f"KB_OPTION: OS={r89[2]} fnIdx={r89[3]} antiMistouch={r89[4]} rtStab={r89[5]} wasdSwap={r89[6]}")
print(f"act_raw[:16] hex: {act_raw[:16].hex()}")
print(f"rtp_raw[:16] hex: {rtp_raw[:16].hex()}")
print(f"rtr_raw[:16] hex: {rtr_raw[:16].hex()}")
print(f"dzb_raw[:16] hex: {dzb_raw[:16].hex()}")
print(f"dzt_raw[:16] hex: {dzt_raw[:16].hex()}")

# Read keymatrix pages for current profile
km_pages = [cmd([0x8A, r84[2], 0xFF, pg, 0])[1:].hex() for pg in range(8)]

backup = {
    "timestamp": datetime.now().isoformat(),
    "dev_id": dev_id,
    "fw_ver": f"0x{fw_ver:04X}",
    "report_rate_raw": r83[1:].hex(),
    "profile": r84[2],
    "debounce_ms": r86[2],
    "led_param_raw": r87[1:].hex(),
    "kb_option_raw": r89[1:].hex(),
    "sleep_time_raw": r91[1:].hex(),
    "keymatrix_layer0": km_pages,
    "mag_actuation": act_raw.hex(),
    "mag_release": rel_raw.hex(),
    "mag_rt_press": rtp_raw.hex(),
    "mag_rt_release": rtr_raw.hex(),
    "mag_dz_bottom": dzb_raw.hex(),
    "mag_dz_top": dzt_raw.hex(),
    "mag_mode": mode_raw.hex(),
    "mag_switch_type": sw_raw.hex(),
}
out_path = r"C:\Users\FSOS\Tools\MonsGeek\backup_2679_v401_live.json"
with open(out_path, "w") as f:
    json.dump(backup, f, indent=2)
print("Saved backup to", out_path)
h.close()
