#!/usr/bin/env python3
"""Read-only verification of all 3 profiles on live M1 V5 TMR Stage 2 CFW."""
import struct
import sys
import time

sys.path.append(__import__("site").getusersitepackages())
import hid

KEY_1, KEY_3, KEY_A, KEY_K, KEY_BSLASH, KEY_FN = 15, 17, 45, 52, 42, 77


def open_woot():
    devs = [d for d in hid.enumerate(0x31E3, 0x1221) if d["usage_page"] == 0xFF55]
    if not devs:
        raise RuntimeError("No Wootility CFW 0xFF55 HID device found")
    h = hid.device()
    h.open_path(devs[0]["path"])
    h.set_nonblocking(0)
    return h


def woot_rpc(h, cmd, a0=0, a1=0, a2=0, a3=0, timeout_ms=500):
    h.send_feature_report([0x01, 0xD1, 0xDA, cmd, a0, a1, a2, a3])
    t0 = time.perf_counter()
    buf = bytearray()
    expected_len = None
    while (time.perf_counter() - t0) * 1000.0 < timeout_ms:
        chunk = h.read(1024, 50)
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


def main():
    h = open_woot()
    try:
        if "--reload-from-flash" in sys.argv:
            st_r, _ = woot_rpc(h, 38)  # CFW_WOOT_CMD_RELOAD_PROFILE
            time.sleep(0.2)
            print(f"RELOAD_FROM_FLASH(cmd=38): st=0x{st_r:x}", flush=True)
        st, prof = woot_rpc(h, 0x0B)
        cur_idx = prof[0] if prof else -1
        print(f"CURRENT_ACTIVE_PROFILE_IDX: {cur_idx} (Profile {cur_idx + 1}) st={st}", flush=True)

        st, sc = woot_rpc(h, 0xB6, 0, 0, 0, 0)
        if st == 0x88 and len(sc) >= 16:
            col_c, mux_c, stime, div, t_col, t_cb, t_mux, t_adc = struct.unpack_from("<HHBBHHHH", sc, 0)
            print(f"TIMING(0xB6): col_cyc={col_c} mux_cyc={mux_c} adc_stime={stime} div={div} | "
                  f"col={t_col}us cb={t_cb}us mux={t_mux}us adc={t_adc}us", flush=True)

        for idx in (0, 1, 2):
            woot_rpc(h, 0xA1, idx)
            time.sleep(0.03)
            _, meta = woot_rpc(h, 55, idx, 0)
            _, gp = woot_rpc(h, 40, idx, 0)
            _, tach = woot_rpc(h, 0xA9)
            _, hall_a = woot_rpc(h, 0xA3, KEY_A)
            _, hall_k = woot_rpc(h, 0xA3, KEY_K)
            _, hall_fn = woot_rpc(h, 0xA3, KEY_FN)
            _, akc = woot_rpc(h, 52, idx, 0)
            _, b1 = woot_rpc(h, 0xA5, KEY_1)
            _, b3 = woot_rpc(h, 0xA5, KEY_3)
            _, bbs = woot_rpc(h, 0xA5, KEY_BSLASH)
            act_a, rel_a, rtp_a, rtl_a = struct.unpack_from("<HHHH", hall_a, 1)
            flags_a = hall_a[11]
            act_k = struct.unpack_from("<H", hall_k, 1)[0]
            act_fn = struct.unpack_from("<H", hall_fn, 1)[0]
            fn_rt = "ON" if (hall_fn[11] & 1) else "OFF"
            name_str = "".join(chr(b) for b in meta if 32 <= b < 127)
            print(f"Profile {idx+1} (Fn+{idx+1}) name='{name_str}': tachyon={tach[0]} "
                  f"WASD(act={act_a/100:.2f}mm RT={'ON' if flags_a&1 else 'OFF'} rtp={rtp_a/100:.2f}mm rtl={rtl_a/100:.2f}mm) "
                  f"Other={act_k/100:.2f}mm Fn={act_fn/100:.2f}mm(RT={fn_rt}) "
                  f"akc_pb={len(akc)}B gp={len(gp)}B Fn+1=0x{b1[2]:02X} Fn+3=0x{b3[2]:02X} Fn+\\=0x{bbs[2]:02X}", flush=True)

        if "--switch-typing" in sys.argv:
            woot_rpc(h, 0xA1, 2)
            woot_rpc(h, 0xA2)
            time.sleep(0.5)
            _, p2 = woot_rpc(h, 0x0B)
            print(f"SWITCHED_ACTIVE_PROFILE_IDX: {p2[0]} (Profile {p2[0]+1}: Typing)", flush=True)
        else:
            woot_rpc(h, 0xA1, cur_idx)
    finally:
        h.close()


if __name__ == "__main__":
    main()
