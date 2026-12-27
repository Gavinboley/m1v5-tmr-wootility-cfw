# Original Companion Software PR — `ItsTatsuya/monsgeek-app#1`

- **Upstream PR:** [`ItsTatsuya/monsgeek-app#1`](https://github.com/ItsTatsuya/monsgeek-app/pull/1) (`OPEN`)
- **Fork Branch:** [`Gavinboley/monsgeek-app@feat/m1v5-turbo`](https://github.com/Gavinboley/monsgeek-app/tree/feat/m1v5-turbo) (base: `ItsTatsuya/monsgeek-app@f3f1590`, `v0.3.0+`)
- **Use with:** **Stock v402** (`firmware_2679_v402.bin`) and **Stage 1 Raw Turbo** (`firmware_2679_v402_RAW_TURBO.bin`)

If you run **Stock v402** or **Stage 1 Raw Turbo** (to keep 2.4 GHz / Bluetooth wireless), this native Rust/GPUI desktop app replaces MonsGeek's Electron/web driver completely — talking directly to the keyboard over USB HID with zero background `iot_manager_rs.exe` bridge.

---

## Included Patches (`10 files, +560 / -35 lines`)

1. `0001-feat-add-dual-VID-wireless-sleep-timers-auto-OS-rota.patch` (`b7617f3`):
   - **Dual USB VID support (`0x3151` + `0x38EE`):** Extends HID enumeration (`src/protocol/mod.rs`, `src/protocol/hid.rs`) and Windows Raw Input filtering (`src/win.rs`, `src/app/tools.rs`) across both RongYuan/MonsGeek VIDs.
   - **Wireless sleep timers (`0x11` / `0x91`):** Independent 2.4 GHz and Bluetooth idle & deep sleep timers (`Never`, `1m`..`60m`) in Settings with graceful fallback when unsupported.
   - **OS auto-detect toggle (`0x17` / `0x97`):** Exposes firmware OS auto-detection in Keyboard Settings.
   - **Rotary knob & extra controls remapping:** Surfaces active non-layout matrix slots (rotary encoder CW/CCW, knob press, brightness turn, etc.) as clickable remap/macro/Fn targets across all 52 models in `assets/monsgeek.json`.
   - **Raw Input latency & jitter telemetry:** Adds `min / median / p95 / p99 / max` interval stats (µs), RMS timing jitter, and same-report batching percentage to the Polling Rate Tester.
2. `0002-feat-hid-detect-bootloader-and-Wootility-protocol-CF.patch` (`f56c9d3`):
   - **Bootloader & Stage 2 CFW detection:** When no stock `3151:5030` keyboard is present, detects RY5088 bootloader (`3151:502A`) or Wootility-protocol CFW (`31E3:xxxx`) and displays an actionable diagnostic instead of a generic "not found" error.

`monsgeek-app-pr1.patch` contains the combined diff of both commits.

---

## Building from Source (Windows MSVC + Rust)

### Option A — Clone fork branch directly (easiest)
```powershell
git clone -b feat/m1v5-turbo https://github.com/Gavinboley/monsgeek-app.git
cd monsgeek-app
cargo test --locked
cargo build --release --locked
# Output: target\release\monsgeek-app.exe
```

### Option B — Apply exported patches onto upstream `ItsTatsuya/monsgeek-app`
```powershell
git clone https://github.com/ItsTatsuya/monsgeek-app.git
cd monsgeek-app
git checkout f3f1590
git am ..\m1v5-tmr-wootility-cfw\software\monsgeek-app-pr\0001-*.patch ..\m1v5-tmr-wootility-cfw\software\monsgeek-app-pr\0002-*.patch
cargo test --locked
cargo build --release --locked
```

> Upstream `ItsTatsuya/monsgeek-app` does not currently include a license file, so only our own authored PR patches are stored in this MIT-licensed repository.
