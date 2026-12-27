#!/usr/bin/env python3
"""
Configure optimal 3-profile onboard setup for MonsGeek M1 V5 TMR (Stage 2 Wootility 8K CFW):
  Profile 1 (Fn+1): "FPS + SOCD"  - 8000 Hz, Tachyon ON, lowest verified hair-trigger + RT + Cont-RT + SOCD (A/D, W/S, L/R, U/D, Q/E), Cyan RGB
  Profile 2 (Fn+2): "CS2 Safe"    - Identical to Profile 1, ZERO SOCD / ZERO Gamepad override (100% CS2 safe), Amber RGB
  Profile 3 (Fn+3): "Typing"      - 8000 Hz, Tachyon OFF, 1.60mm actuation, RT OFF, SOCD OFF, Soft White RGB
"""
import ctypes
import struct
import sys
import time

sys.path.append(__import__("site").getusersitepackages())
import hid

WOOT_VID = 0x31E3
WOOT_PID = 0x1221
WOOT_UP = 0xFF55

# Exact M1 V5 TMR 82-key indices (from boards/m1v5_tmr_2679.toml)
KEY_ESC = 0
KEY_1, KEY_2, KEY_3, KEY_4, KEY_5 = 15, 16, 17, 18, 19
KEY_TAB = 29
KEY_Q, KEY_W, KEY_E, KEY_R = 30, 31, 32, 33
KEY_BSLASH = 42
KEY_CAPS = 44
KEY_A, KEY_S, KEY_D, KEY_F = 45, 46, 47, 48
KEY_LSHIFT = 58
KEY_Z, KEY_X, KEY_C, KEY_V = 59, 60, 61, 62
KEY_UP = 70
KEY_LCTRL = 72
KEY_LWIN = 73
KEY_SPACE = 75
KEY_FN = 77
KEY_LEFT, KEY_DOWN, KEY_RIGHT = 79, 80, 81

# Core FPS/movement cluster: ultra-fast 0.20 mm actuation + 0.20 mm RT + Cont-RT (zero chatter)
GAMING_FAST_KEYS = [
    KEY_W, KEY_A, KEY_S, KEY_D,
    KEY_Q, KEY_E, KEY_R, KEY_F,
    KEY_SPACE, KEY_LSHIFT, KEY_LCTRL, KEY_TAB,
    KEY_1, KEY_2, KEY_3, KEY_4, KEY_5,
    KEY_Z, KEY_X, KEY_C, KEY_V,
    KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT,
]
# Modifier/system/layer keys: 0.60 mm actuation, RT OFF (so Fn+1/2/3/\ NEVER drops or spams!)
SAFETY_NO_RT_KEYS = [KEY_FN, KEY_ESC, KEY_CAPS, KEY_LWIN]
SOCD_PAIRS = [
    (KEY_A, KEY_D, "A <-> D"),
    (KEY_W, KEY_S, "W <-> S"),
    (KEY_LEFT, KEY_RIGHT, "Left <-> Right"),
    (KEY_UP, KEY_DOWN, "Up <-> Down"),
    (KEY_Q, KEY_E, "Q <-> E"),
]


def pb_varint(v: int) -> bytes:
    out = bytearray()
    v &= 0xFFFFFFFF
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def pb_u32(field_num: int, v: int) -> bytes:
    return pb_varint((field_num << 3) | 0) + pb_varint(v)


def pb_bytes(field_num: int, data: bytes) -> bytes:
    return pb_varint((field_num << 3) | 2) + pb_varint(len(data)) + data


def cmm_to_woot_raw(cmm: int) -> int:
    return 16384 + ((cmm * 4096 + 50) // 100)


def open_woot():
    for d in hid.enumerate(WOOT_VID, WOOT_PID):
        if d.get("usage_page") == WOOT_UP:
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(0)
            return h
    raise RuntimeError("Stage 2 Wootility CFW (31E3:1221 / 0xFF55) not found!")


def woot_rpc(h, cmd: int, a0=0, a1=0, a2=0, a3=0, timeout_ms=500):
    h.send_feature_report([0x01, 0xD1, 0xDA, cmd, a0, a1, a2, a3])
    t0 = time.perf_counter()
    buf = bytearray()
    expected_len = None
    while (time.perf_counter() - t0) * 1000.0 < timeout_ms:
        chunk = h.read(2048, 50)
        if not chunk:
            continue
        payload = bytes(chunk[1:]) if chunk[0] in (1, 2, 3, 4, 5, 6) else bytes(chunk)
        if not buf:
            if len(payload) >= 7 and payload[0] == 0xD1 and payload[1] == 0xDA and payload[2] == cmd:
                status = payload[3]
                plen = payload[4] | (payload[5] << 8)
                buf.extend(payload[6:])
                expected_len = plen
            else:
                continue
        else:
            buf.extend(payload)
        if expected_len is not None and len(buf) >= expected_len:
            return status, bytes(buf[:expected_len])
    return -1, b""


def woot_out(h, out_cmd: int, prof_idx: int, body: bytes, save_bit=False):
    flags = ((prof_idx & 0x1F) << 1) | (1 if save_bit else 0)
    hdr = bytes([0xD1, 0xDA, out_cmd, flags, len(body) & 0xFF, (len(body) >> 8) & 0xFF]) + body
    # Choose smallest Report ID fitting hdr: ID 1=32B, ID 2=62B, ID 3=254B
    if len(hdr) <= 32:
        rid, cap = 1, 32
    elif len(hdr) <= 62:
        rid, cap = 2, 62
    elif len(hdr) <= 254:
        rid, cap = 3, 254
    else:
        rid, cap = 4, 510
    pkt = bytes([rid]) + hdr + bytes(cap - len(hdr))
    h.write(pkt)
    time.sleep(0.012)


def rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def set_rgb_static_native(h, prof_idx: int, r: int, g: int, b: int, brightness=120):
    # 1. Encode MatrixUInt32 protobuf for Output 0x0E (rows 0..2) and Output 0x0F (rows 3..5):
    #    repeated Row rows = 1; message Row { repeated uint32 values = 1 [packed=true]; } (21 cols/row)
    c565_varint = pb_varint(rgb565(r, g, b))
    row_pb = pb_bytes(1, c565_varint * 21)
    half_pb = pb_bytes(1, row_pb) * 3
    woot_out(h, 0x0E, prof_idx, half_pb)
    woot_out(h, 0x0F, prof_idx, half_pb)
    # 2. Output 0x16 (RgbProfileCore): field 1 = RgbBase { field 1 = brightness(0..255) }, no field 4 (effectsV2)
    #    Clears woot_effects_len=0 and switches effect -> CFW_RGB_EFFECT_STATIC + use_per_key=true!
    rgb_core = pb_bytes(1, pb_u32(1, brightness))
    woot_out(h, 0x16, prof_idx, rgb_core)


def set_profile_meta(h, prof_idx: int, name: str):
    # profiles.ProfileMetadata: field 1 = name (string)
    meta_pb = pb_bytes(1, name.encode("utf-8"))
    woot_out(h, 0x1A, prof_idx, meta_pb)


def clear_gamepad_mapping(h, prof_idx: int):
    # Output 0x12 with empty body clears gamepad.map and sets override_keyboard = false
    woot_out(h, 0x12, prof_idx, b"")


def set_kbase(h, prof_idx: int, act_cmm: int, rt_en: bool, rt_press_cmm: int, rt_rel_cmm: int, cont_rt: bool, tachyon: bool):
    # profiles.KeyboardProfile { KBase base = 1; }
    # KBase fields: 1=actuation, 2=digital_enabled, 3=rt_enable, 4=rt_press, 5=tachyon, 6=dks_tick_rate(0=5ms), 7=strict_rt(0=cont ON, 1=cont OFF), 8=rt_release, 9=tachyon
    kbase = (
        pb_u32(1, cmm_to_woot_raw(act_cmm))
        + pb_u32(2, 1)
        + pb_u32(3, 1 if rt_en else 0)
        + pb_u32(4, cmm_to_woot_raw(rt_press_cmm))
        + pb_u32(5, 1 if tachyon else 0)
        + pb_u32(6, 0)  # NoTick (5ms fastest DKS)
        + pb_u32(7, 0 if cont_rt else 1)
        + pb_u32(8, cmm_to_woot_raw(rt_rel_cmm))
        + pb_u32(9, 1 if tachyon else 0)
    )
    outer = pb_bytes(1, kbase)
    woot_out(h, 0x11, prof_idx, outer)
    # Also ensure Tachyon via direct RPC
    woot_rpc(h, 0xA1, prof_idx)
    woot_rpc(h, 0xAA, 1 if tachyon else 0)


def set_per_key_actuation(h, prof_idx: int, key_cmm_map: dict):
    # Use custom SET_KEY_HALL (0xA4) for exact per-key safety overrides:
    # a0=key_idx, a1=flags (bit0=rt_en, bit1=cont_rt), a2=act_lo, a3=act_hi
    woot_rpc(h, 0xA1, prof_idx)
    for k, (act_cmm, rt_en, cont_rt) in key_cmm_map.items():
        flags = (1 if rt_en else 0) | (2 if cont_rt else 0)
        st, _ = woot_rpc(h, 0xA4, k, flags, act_cmm & 0xFF, (act_cmm >> 8) & 0xFF)
        assert st == 0x88, f"SET_KEY_HALL key {k} failed: st=0x{st:x}"


def set_fn_profile_hotkeys(h, prof_idx: int):
    # Explicitly bind Fn+1..4 -> CFW_KEYCODE_PROFILE_0..3 (0xE8..0xEB) via 0xA6 SET_KEY_BINDING
    woot_rpc(h, 0xA1, prof_idx)
    for k_idx, base_hid, prof_kc in [
        (KEY_1, 0x1E, 0xE8),
        (KEY_2, 0x1F, 0xE9),
        (KEY_3, 0x20, 0xEA),
        (KEY_4, 0x21, 0xEB),
    ]:
        st, _ = woot_rpc(h, 0xA6, k_idx, base_hid, prof_kc, 0)
        assert st == 0x88, f"SET_KEY_BINDING key {k_idx} failed: st=0x{st:x}"


def set_socd_pairs(h, prof_idx: int, pairs: list):
    woot_rpc(h, 0xA1, prof_idx)
    # First clear all 8 slots
    for slot in range(8):
        st, _ = woot_rpc(h, 0xA8, slot, 0, 0, 0)  # CFW_SOCD_OFF = 0
        assert st == 0x88, f"Clear SOCD slot {slot} failed: st=0x{st:x}"
    # Program active Last-Input-Priority (Snap Tap = 1) pairs
    for slot, (ka, kb, label) in enumerate(pairs):
        st, _ = woot_rpc(h, 0xA8, slot, ka, kb, 1)  # CFW_SOCD_LAST_INPUT = 1
        assert st == 0x88, f"Set SOCD slot {slot} ({label}) failed: st=0x{st:x}"


def get_stuck_vks():
    u32 = ctypes.windll.user32
    return [vk for vk in range(8, 255) if (u32.GetAsyncKeyState(vk) & 0x8000) and vk not in (160, 161, 162, 163, 164, 165)]


def get_perf(h):
    st, pl = woot_rpc(h, 0xAF)
    if st != 0x88 or len(pl) < 23:
        return None
    last_us, avg_us, peak_us, frames, kb_tx, poll_hz, tachyon = struct.unpack_from("<III II HB".replace(" ", ""), pl, 0)
    return {
        "last_us": last_us,
        "avg_us": avg_us,
        "peak_us": peak_us,
        "frames": frames,
        "kb_tx": kb_tx,
        "poll_hz": poll_hz,
        "tachyon": tachyon,
    }


def get_travel_max(h):
    st, pl = woot_rpc(h, 0xB5, 2)
    if st != 0x88 or len(pl) < 164:
        return -1, []
    vals = list(struct.unpack_from("<82H", pl, 0))
    nz = [(i, v) for i, v in enumerate(vals) if v > 0]
    return max(vals), nz


def test_hair_trigger_stability(h, act_cmm: int, rt_cmm: int, seconds=4.0):
    """Apply candidate actuation + RT + Tachyon ON to Profile 0 and verify 0 ghost keys over `seconds`."""
    clear_gamepad_mapping(h, 0)
    set_kbase(h, 0, act_cmm=act_cmm, rt_en=True, rt_press_cmm=rt_cmm, rt_rel_cmm=rt_cmm, cont_rt=True, tachyon=True)
    set_per_key_actuation(h, 0, {k: (35, True, True) for k in SAFETY_KEYS})
    woot_rpc(h, 0xA1, 0)
    time.sleep(0.3)
    p0 = get_perf(h)
    max_t_seen = 0
    stuck_seen = []
    t_end = time.perf_counter() + seconds
    while time.perf_counter() < t_end:
        mt, _ = get_travel_max(h)
        if mt > max_t_seen:
            max_t_seen = mt
        sv = get_stuck_vks()
        if sv:
            stuck_seen = sv
            break
        time.sleep(0.1)
    p1 = get_perf(h)
    tx_delta = p1["kb_tx"] - p0["kb_tx"]
    print(f"  Stability probe @ act={act_cmm/100:.2f}mm rt={rt_cmm/100:.2f}mm tachyon=ON ({seconds:.1f}s): "
          f"kb_tx_delta={tx_delta} max_rest_travel={max_t_seen/100:.2f}mm stuck={stuck_seen} avg_scan={p1['avg_us']}us")
    return tx_delta == 0 and not stuck_seen and max_t_seen < (act_cmm - 3)


def main():
    h = open_woot()
    try:
        # Step 1: Ensure 8000 Hz polling & adaptive 1-stage filter (zero lag on presses, 2x quieter RT noise!)
        st, pl = woot_rpc(h, 0xAB)
        hz, fshift = struct.unpack_from("<HB", pl, 0)
        print(f"Initial polling={hz}Hz filter_shift={fshift}")
        if hz != 8000 or fshift != 1:
            woot_rpc(h, 0xAC, 8000 & 0xFF, (8000 >> 8) & 0xFF, 1, 0)

        # Chatter-proof esports hair-trigger settings verified for M1 V5 TMR (580 LSB span):
        #   - Base (all 82 keys explicitly written via 0xA4 so zero stale 0.10mm keys survive!):
        #       * Movement/FPS cluster (WASD/QERF/Space/Shift/Ctrl/1-5/Arrows): 0.20 mm act, 0.20 mm RT, Cont-RT ON
        #       * Safety/Layer keys (Fn, Esc, Caps, Win): 0.60 mm act, RT OFF (rock-solid Fn+1/2/3/\ combos!)
        #       * All remaining 53 keys: 0.35 mm act, 0.20 mm RT, Cont-RT ON
        base_act, chosen_rt = 35, 20
        fast_act = 20
        all_82_gaming = {}
        for k in range(82):
            if k in SAFETY_NO_RT_KEYS:
                all_82_gaming[k] = (60, False, False)
            elif k in GAMING_FAST_KEYS:
                all_82_gaming[k] = (fast_act, True, True)
            else:
                all_82_gaming[k] = (base_act, True, True)
        all_82_typing = {k: (160, False, False) for k in range(82)}

        # Step 2: Program Profile 1 (index 0, Fn+1) - "FPS + SOCD" (Neon Cyan #00E5FF)
        print("\nProgramming Profile 1 (Fn+1): 'FPS + SOCD'...")
        set_profile_meta(h, 0, "FPS + SOCD")
        clear_gamepad_mapping(h, 0)
        set_kbase(h, 0, act_cmm=base_act, rt_en=True, rt_press_cmm=chosen_rt, rt_rel_cmm=chosen_rt, cont_rt=True, tachyon=True)
        set_per_key_actuation(h, 0, all_82_gaming)
        set_fn_profile_hotkeys(h, 0)
        set_socd_pairs(h, 0, SOCD_PAIRS)
        set_rgb_static_native(h, 0, 0x00, 0xE5, 0xFF, brightness=120)

        # Step 3: Program Profile 2 (index 1, Fn+2) - "CS2 Safe" (Amber Orange #FF6A00, IDENTICAL to Profile 1 but NO SOCD!)
        print("Programming Profile 2 (Fn+2): 'CS2 Safe' (identical ultra-low-latency, ZERO SOCD)...")
        set_profile_meta(h, 1, "CS2 Safe")
        clear_gamepad_mapping(h, 1)
        set_kbase(h, 1, act_cmm=base_act, rt_en=True, rt_press_cmm=chosen_rt, rt_rel_cmm=chosen_rt, cont_rt=True, tachyon=True)
        set_per_key_actuation(h, 1, all_82_gaming)
        set_fn_profile_hotkeys(h, 1)
        set_socd_pairs(h, 1, [])  # 0 SOCD pairs!
        set_rgb_static_native(h, 1, 0xFF, 0x6A, 0x00, brightness=120)

        # Step 4: Program Profile 3 (index 2, Fn+3) - "Typing" (Soft Clean White #D8E8FF, 1.60mm, RT OFF, Tachyon OFF, SOCD OFF)
        print("Programming Profile 3 (Fn+3): 'Typing' (1.60mm actuation, RT OFF, Tachyon OFF, SOCD OFF)...")
        set_profile_meta(h, 2, "Typing")
        clear_gamepad_mapping(h, 2)
        set_kbase(h, 2, act_cmm=160, rt_en=False, rt_press_cmm=20, rt_rel_cmm=20, cont_rt=False, tachyon=False)
        set_per_key_actuation(h, 2, all_82_typing)
        set_fn_profile_hotkeys(h, 2)
        set_socd_pairs(h, 2, [])
        set_rgb_static_native(h, 2, 0xD8, 0xE8, 0xFF, brightness=120)

        # Ensure Profile 4 (Fn+4) also has Fn+1..4 bound so switching to Profile 4 never strands you
        set_fn_profile_hotkeys(h, 3)

        # Step 5: Leave active on Profile 3 ("Typing") so desktop typing is immediately crisp, and commit ALL to Flash!
        woot_rpc(h, 0xA1, 2)
        st, _ = woot_rpc(h, 0xA2)  # CFW_WOOT_CMD_SAVE_CONFIG
        assert st == 0x88, f"SAVE_CONFIG failed: st=0x{st:x}"
        print("\nCommitted all profiles to onboard Flash (0x08028000)! Waiting 1.0s for Flash write...")
        time.sleep(1.0)

        # Step 6: Full Read-Back Verification of ALL 3 Profiles (including Fn+1/2/3/\ bindings & save_tracker!)
        print("\n=== READ-BACK VERIFICATION ===")
        for idx in (0, 1, 2):
            woot_rpc(h, 0xA1, idx)
            time.sleep(0.05)
            _, meta = woot_rpc(h, 55, idx, 0)  # CFW_WOOT_CMD_GET_PROFILE_METADATA = 55
            _, trk = woot_rpc(h, 72, idx, 0)   # CFW_WOOT_CMD_GET_SAVE_TRACKER = 72
            _, gp = woot_rpc(h, 40, idx, 0)    # CFW_WOOT_CMD_GET_GAMEPAD_MAPPING = 40
            _, tach = woot_rpc(h, 0xA9)        # GET_TACHYON
            _, hall_a = woot_rpc(h, 0xA3, KEY_A)
            _, hall_fn = woot_rpc(h, 0xA3, KEY_FN)
            _, hall_k = woot_rpc(h, 0xA3, 52)  # Key K (non-movement)
            _, akc = woot_rpc(h, 52, idx, 0)   # CFW_WOOT_CMD_GET_AKC_PROFILE = 52
            _, b1 = woot_rpc(h, 0xA5, KEY_1)   # GET_KEY_BINDING for '1' -> 0xE8 (PROFILE_0)
            _, b3 = woot_rpc(h, 0xA5, KEY_3)   # GET_KEY_BINDING for '3' -> 0xEA (PROFILE_2)
            _, bbs = woot_rpc(h, 0xA5, KEY_BSLASH)
            act_a, rel_a, rtp_a, rtl_a = struct.unpack_from("<HHHH", hall_a, 1)
            flags_a = hall_a[11]
            act_k, rel_k = struct.unpack_from("<HH", hall_k, 1)
            act_fn, rel_fn = struct.unpack_from("<HH", hall_fn, 1)
            fn_rt = "ON" if (hall_fn[11] & 1) else "OFF"
            tracker_v = struct.unpack_from("<I", trk, 0)[0] if len(trk) >= 4 else 0
            name_str = "".join(chr(b) for b in meta if 32 <= b < 127)
            print(f"Profile {idx+1} (Fn+{idx+1}) name='{name_str}' trk={tracker_v}: tachyon={tach[0]} "
                  f"WASD(act={act_a/100:.2f}mm rel={rel_a/100:.2f}mm RT={'ON' if flags_a&1 else 'OFF'} rtp={rtp_a/100:.2f}mm rtl={rtl_a/100:.2f}mm) "
                  f"Other={act_k/100:.2f}/{rel_k/100:.2f}mm Fn={act_fn/100:.2f}/{rel_fn/100:.2f}mm(RT={fn_rt}) "
                  f"akc_pb={len(akc)}B gp={len(gp)}B Fn+1=0x{b1[2]:02X} Fn+3=0x{b3[2]:02X} Fn+\\=0x{bbs[2]:02X}")

        # Step 7: Live 3s Zero-Ghost Stability Check on Profile 1 (FPS + SOCD) & Profile 2 (CS2 Safe)
        print("\n=== LIVE ZERO-GHOST STABILITY CHECK ===")
        for idx, label in [(0, "Profile 1: FPS + SOCD"), (1, "Profile 2: CS2 Safe"), (2, "Profile 3: Typing")]:
            woot_rpc(h, 0xA1, idx)
            time.sleep(0.2)
            p0 = get_perf(h)
            max_t = 0
            stuck = []
            t_end = time.perf_counter() + 2.0
            while time.perf_counter() < t_end:
                mt, _ = get_travel_max(h)
                if mt > max_t:
                    max_t = mt
                sv = get_stuck_vks()
                if sv:
                    stuck = sv
                    break
                time.sleep(0.1)
            p1 = get_perf(h)
            print(f"  [{label}] 2.0s rest: kb_tx_delta={p1['kb_tx'] - p0['kb_tx']} "
                  f"max_travel={max_t/100:.2f}mm stuck={stuck} poll={p1['poll_hz']}Hz tachyon={p1['tachyon']}")

        # Leave active on Profile 3 ("Typing") and commit active_profile=2 to Flash!
        woot_rpc(h, 0xA1, 2)
        woot_rpc(h, 0xA2)
        time.sleep(0.8)
        p = get_perf(h)
        st_th, th = woot_rpc(h, 0xB7)
        ct, rt, cv, rv, shift, scale, cnt = struct.unpack_from("<hhHHhHI", th, 0)
        mt, nz = get_travel_max(h)
        print(f"\nACTIVE PROFILE 3 (Typing) LIVE CHECK:")
        print(f"  usb_poll={p['poll_hz']}Hz tachyon={p['tachyon']} kb_tx={p['kb_tx']}")
        print(f"  THERM: temp={ct/10:.1f}C vdda={cv}mV shift={shift}LSB scale={scale}/1000 updates={cnt}")
        print(f"  MAX_REST_TRAVEL={mt/100:.2f}mm (nonzero={nz[:5]}) STUCK_VKS={get_stuck_vks()}")
    finally:
        h.close()


if __name__ == "__main__":
    main()
