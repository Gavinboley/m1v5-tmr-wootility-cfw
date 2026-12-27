#!/usr/bin/env python3
"""Live hardware telemetry & latency probe for MonsGeek M1 V5 TMR (2679).
Supports both Stock / Stage 1 (3151:5030) and Stage 2 Wootility CFW (31E3:1221).
"""
import ctypes
import statistics
import struct
import sys
import time

sys.path.append(__import__("site").getusersitepackages())
import hid


def bit7(cmd, *params):
    m = [cmd] + list(params)
    m += [0] * (7 - len(m))
    m.append(255 - (sum(m[:7]) & 255))
    return m + [0] * (64 - len(m))


def fmt_stats(vals, unit="ms"):
    if not vals:
        return "n/a"
    s = sorted(vals)
    p95 = s[min(len(s) - 1, int(0.95 * len(s)))]
    p99 = s[min(len(s) - 1, int(0.99 * len(s)))]
    return (
        f"min={s[0]:.3f}{unit} med={statistics.median(s):.3f}{unit} "
        f"p95={p95:.3f}{unit} p99={p99:.3f}{unit} max={s[-1]:.3f}{unit} "
        f"(n={len(s)})"
    )


def stuck_keys():
    # Skip mouse buttons (1..7) and toggle/lock keys; check keyboard VKs 8..254
    u32 = ctypes.windll.user32
    return [vk for vk in range(8, 255) if (u32.GetAsyncKeyState(vk) & 0x8000)]


def probe_monsgeek():
    devs = [
        d for d in hid.enumerate(0x3151, 0x5030)
        if d["usage_page"] == 0xFFFF and d["usage"] == 0x02
    ]
    if not devs:
        return False
    h = hid.device()
    h.open_path(devs[0]["path"])
    try:
        h.send_feature_report([0] + bit7(0x8F))
        time.sleep(0.03)
        r = bytes(h.get_feature_report(0, 65))[1:]
        dev_id = struct.unpack_from("<I", r, 1)[0]
        fw = r[7] | (r[8] << 8)
        print(f"MODE      : MonsGeek HID (3151:5030) dev_id={dev_id} fw=v{fw:x}")

        h.send_feature_report([0] + bit7(0x83))
        time.sleep(0.02)
        pr = bytes(h.get_feature_report(0, 65))[1:]
        print(f"POLL_CODE : raw={pr[:8].hex(' ')} (0=8000Hz)")

        h.send_feature_report([0] + bit7(0x91))
        time.sleep(0.02)
        sl = bytes(h.get_feature_report(0, 65))[1:]
        bt_i, rf_i, bt_d, rf_d = struct.unpack_from("<HHHH", sl, 8)
        h.send_feature_report([0] + bit7(0x97))
        time.sleep(0.02)
        ao = bytes(h.get_feature_report(0, 65))[1:]
        print(f"SLEEP_S   : rf_idle={rf_i}s rf_deep={rf_d}s bt_idle={bt_i}s bt_deep={bt_d}s | auto_os={ao[1]}")

        rtts = []
        for _ in range(50):
            t0 = time.perf_counter()
            h.send_feature_report([0] + bit7(0x8F))
            resp = bytes(h.get_feature_report(0, 65))[1:]
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if resp[0] == 0x8F:
                rtts.append(dt_ms)
        print(f"HID_RTT   : {fmt_stats(rtts, 'ms')}")

        in_devs = [
            d for d in hid.enumerate(0x3151, 0x5030)
            if d["usage_page"] == 0xFFFF and d["usage"] == 0x01
        ]
        if in_devs:
            hi = hid.device()
            hi.open_path(in_devs[0]["path"])
            hi.set_nonblocking(True)
            while hi.read(64):
                pass
            h.send_feature_report([0] + bit7(0x65, 0x01))
            t_end = time.perf_counter() + 1.5
            pkts = []
            while time.perf_counter() < t_end:
                p = hi.read(64)
                if p:
                    pkts.append(bytes(p))
            h.send_feature_report([0] + bit7(0x65, 0x00))
            hi.close()
            print(f"REST_NOISE: {len(pkts)} travel packets at rest in 1.5s")

        print(f"STUCK_VKS : {stuck_keys()}")
        all_if = hid.enumerate(0x3151, 0x5030)
        print(f"INTERFACES: {len(all_if)} HID collections")
    finally:
        h.close()
    return True


def woot_rpc(h, cmd, a0=0, a1=0, a2=0, a3=0, timeout_ms=500):
    pkt = [0x01, 0xD1, 0xDA, cmd, a0, a1, a2, a3]
    t0 = time.perf_counter()
    h.send_feature_report(pkt)
    raw = bytes(h.read(1024, timeout_ms=timeout_ms))
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if len(raw) < 7 or raw[1:3] != b"\xD1\xDA":
        return None, None, dt_ms, raw
    status = raw[4]
    plen = raw[5] | (raw[6] << 8)
    payload = raw[7 : 7 + plen]
    return status, payload, dt_ms, raw


def probe_wooting():
    all_if = hid.enumerate(0x31E3, 0x1221)
    if not all_if:
        return False
    print(f"MODE      : Stage 2 Wootility CFW (31E3:1221) — {len(all_if)} HID collections")
    print("INTERFACES: " + ", ".join(
        f"if{d['interface_number']}(up={d['usage_page']:#x},u={d['usage']:#x})"
        for d in all_if
    ))
    print(f"STUCK_VKS : {stuck_keys()}")

    cfg = [d for d in all_if if d["usage_page"] == 0xFF55]
    if not cfg:
        print("ERROR     : No Usage Page 0xFF55 interface found!")
        return True

    h = hid.device()
    h.open_path(cfg[0]["path"])
    try:
        h.set_nonblocking(True)
        while h.read(1024):
            pass
        h.set_nonblocking(False)

        st, pl, dt, _ = woot_rpc(h, 0x00, 0x5A)
        print(f"PING(0x00): st={st:#x} reply={pl.hex() if pl else None} (expect a5) {dt:.3f}ms")

        st, pl, dt, _ = woot_rpc(h, 0x01)
        ver = f"v{pl[0]}.{pl[1]}.{pl[2]}" if pl and len(pl) >= 3 else str(pl)
        print(f"VER (0x01): st={st:#x} {ver} {dt:.3f}ms")

        st, pl, dt, _ = woot_rpc(h, 0x03)
        print(f"SER (0x03): st={st:#x} len={len(pl) if pl else 0} hex={pl.hex(' ') if pl else None}")

        st, pl, dt, _ = woot_rpc(h, 0x0B)
        print(f"PROF(0x0B): st={st:#x} idx={pl[0] if pl else None} ns={pl[1] if pl and len(pl)>1 else None}")

        st, pl, dt, _ = woot_rpc(h, 0x4A)
        print(f"RGB (0x4A): st={st:#x} len={len(pl) if pl else 0} (expect 252B for 6x21 RGB565)")

        # DWT Cycle-Counter Performance Stats (0xAF)
        st, pl, dt, _ = woot_rpc(h, 0xAF)
        if pl and len(pl) >= 23:
            last_us, peak_us, avg_us, frames, tx_cnt = struct.unpack_from("<IIIII", pl, 0)
            poll_hz = struct.unpack_from("<H", pl, 20)[0]
            tachyon = pl[22]
            scan_hz = (1_000_000.0 / avg_us) if avg_us > 0 else 0.0
            print(
                f"PERF(0xAF): last={last_us}us avg={avg_us}us peak={peak_us}us (~{scan_hz:.0f} Hz internal scan) "
                f"frames={frames} kb_tx={tx_cnt} usb_poll={poll_hz}Hz tachyon={tachyon}"
            )

        # Bench stats (0xB4) — reset window, sleep 1.0s, read!
        woot_rpc(h, 0xB4, 1)
        time.sleep(1.0)
        st, pl, dt, _ = woot_rpc(h, 0xB4, 0)
        if pl and len(pl) >= 56:
            mn, mx, avg, hw_avg, sw_avg, wframes = struct.unpack_from("<IIIIII", pl, 0)
            hist = struct.unpack_from("<8I", pl, 24)
            print(
                f"BENCH(1s) : frames/s={wframes} (~{wframes} Hz real!) min={mn}us avg={avg}us max={mx}us "
                f"| hw={hw_avg}us sw={sw_avg}us | hist={list(hist)}"
            )

        # Hardware Scan Timing breakdown (0xB6)
        st, pl, dt, _ = woot_rpc(h, 0xB6, 0)
        if pl and len(pl) >= 24:
            col_cyc, mux_cyc, stime, div = struct.unpack_from("<HHBB", pl, 0)
            col_us, cb_us, mux_us, adc_us = struct.unpack_from("<IIII", pl, 8)
            print(
                f"SCAN(0xB6): col_cyc={col_cyc} mux_cyc={mux_cyc} adc_stime={stime} div={div} "
                f"| col_settle={col_us}us cb={cb_us}us mux_settle={mux_us}us adc_conv={adc_us}us"
            )

        # Thermal & VDDA telemetry (0xB7)
        st, pl, dt, _ = woot_rpc(h, 0xB7)
        if pl and len(pl) >= 16:
            ct, rt, cv, rv, shift, scale, cnt = struct.unpack_from("<hhHHhHI", pl, 0)
            print(
                f"THERM(0xB7): temp={ct/10:.1f}C (ref {rt/10:.1f}C) vdda={cv}mV (ref {rv}mV) "
                f"shift={shift}LSB scale={scale}/1000 updates={cnt}"
            )

        # ALL 82 KEYS RAW ADC + BASELINE + TRAVEL + BOTTOM (0xB5)
        for mode, label in [(0, "RAW_ADC"), (1, "BASE_ADC"), (3, "BOT_ADC"), (2, "TRAVEL_CMM")]:
            st, pl, dt, _ = woot_rpc(h, 0xB5, mode)
            if pl and len(pl) >= 2:
                vals = list(struct.unpack_from(f"<{len(pl)//2}H", pl, 0))
                zeros = sum(1 for v in vals if v == 0)
                railed = sum(1 for v in vals if v >= 4090)
                nonzero = [v for v in vals if v > 0]
                print(
                    f"{label:10s}: n={len(vals)} min={min(vals)} med={statistics.median(vals):.0f} "
                    f"max={max(vals)} zeros={zeros} railed={railed} first8={vals[:8]}"
                )
                if mode == 2 and nonzero:
                    active = [(i, v) for i, v in enumerate(vals) if v > 0]
                    print(f"  ACTIVE_TRAVEL_KEYS: {active[:15]} (total {len(active)})")

        # 100x PING RTT benchmark
        rtts = []
        for i in range(100):
            st, pl, dt, _ = woot_rpc(h, 0x00, i & 0xFF, timeout_ms=200)
            if st == 0x88:
                rtts.append(dt)
        print(f"WOOT_RTT  : {fmt_stats(rtts, 'ms')}")

        # Analog interface rest check (0xFF54)
        analog = [d for d in all_if if d["usage_page"] == 0xFF54]
        if analog:
            ha = hid.device()
            ha.open_path(analog[0]["path"])
            ha.set_nonblocking(True)
            active_keys = {}
            pkts = 0
            t_end = time.perf_counter() + 1.0
            while time.perf_counter() < t_end:
                p = ha.read(64)
                if p:
                    pkts += 1
                    for i in range(0, len(p) - 2, 3):
                        sc = (p[i] << 8) | p[i + 1]
                        val = p[i + 2]
                        if sc == 0 and val == 0:
                            break
                        active_keys[sc] = max(active_keys.get(sc, 0), val)
            ha.close()
            print(f"ANALOG_IF : {pkts} pkts in 1s | rest_active_keys={active_keys}")
    finally:
        h.close()
    return True


def main():
    if probe_monsgeek():
        return
    if probe_wooting():
        return
    boot = [d for d in hid.enumerate(0x3151, 0x502A)]
    if boot:
        print(f"MODE      : RY5088 Bootloader (3151:502A), {len(boot)} interfaces")
        return
    print("ERROR     : No MonsGeek / Wootility / Bootloader keyboard found on USB")
    sys.exit(1)


if __name__ == "__main__":
    main()
