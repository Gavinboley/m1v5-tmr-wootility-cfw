# MonsGeek M1 V5 TMR — Complete Firmware & Software Suite

All-in-one open-source firmware, low-latency binary patcher, model-locked flasher, companion Control Panel, and upstream software PR archive for the **MonsGeek M1 V5 TMR** (`dev_id = 2679`, `ry5088_m1v5heb_soc_8k_dfn4`, Artery `AT32F405RCT7`, 82-key analog TMR matrix + rotary encoder + 82-LED RGB).

Switch freely in **one command** between **three fully reversible firmware tracks** — from untouched **Stock v402**, to **Stage 1 Raw Turbo** (0-lag raw ADC while keeping 2.4 GHz & Bluetooth wireless), to **Stage 2 Wootility 80HE 8K CFW** (full open-source Wooting 80HE firmware with native Wootility support, true USB 2.0 High-Speed 8,000 Hz / 1,000 Hz polling, stock Akko AstroLink 3.40 mm switch tuning, and our local Control Panel).

> **Upstream Contributions:**
> - **Firmware PR:** [`W-Nana/fun60pro_cfw#1`](https://github.com/W-Nana/fun60pro_cfw/pull/1) (`Gavinboley/fun60pro_cfw@feat/m1v5-tmr-2679`) — Stage 2 clean-room M1 V5 TMR Wooting 80HE target & Control Panel
> - **Software PR:** [`ItsTatsuya/monsgeek-app#1`](https://github.com/ItsTatsuya/monsgeek-app/pull/1) (`Gavinboley/monsgeek-app@feat/m1v5-turbo`, patches archived in [`software/monsgeek-app-pr/`](software/monsgeek-app-pr/README.md)) — Dual-VID, wireless sleep timers, auto-OS toggle, rotary knob remap, Raw Input latency/jitter telemetry, and bootloader/CFW detection

---

## Firmware Comparison: Stock v402 vs. Stage 1 Raw Turbo vs. Stage 2 Wootility 8K CFW

| Feature / Metric | Stock v402 (`firmware_2679_v402.bin`) | Stage 1 Raw Turbo (`firmware_2679_v402_RAW_TURBO.bin`) | Stage 2 Wootility 80HE 8K CFW (`m1v5_tmr_2679_cfw_8k.bin`) |
|---|---|---|---|
| **Codebase** | Closed vendor binary | Stock v402 + 3 surgical Cortex-M4F Thumb-2 patches ([details](docs/STAGE1_RAW_TURBO.md)) | Clean-room open-source C11 firmware (built on `fun60pro_cfw`) |
| **USB VID:PID** | `3151:5030` (MonsGeek) | `3151:5030` (MonsGeek) | `31E3:1402` (NoGamepad) / `1401` (Classic) / `1400` (Xbox) — Wooting 80HE |
| **Wired USB Polling** | Up to 8,000 Hz | Up to 8,000 Hz | **Verified USB 2.0 High-Speed (480 Mbps): live `8,000 Hz (125 µs)` ↔ `1,000 Hz (1,000 µs)`** in Wootility Settings & Control Panel |
| **ADC Filter / Input Lag** | Heavy 8-frame boxcar + 50% IIR (**~4.5–6+ frames phase lag**) | **Adaptive Zero-Phase-Lag Raw Engine**: **0-frame lag** on `>= 4` ADC counts (`~0.02 mm`), `<= ±1 LSB` stationary damping | **0-frame Raw ADC in Tachyon Mode** (`eff_filter_shift = 0`, measured `<= 8 LSB` / `±0.02 mm` rest noise); configurable `0..3` non-Tachyon |
| **ADC Sample Time / Matrix Scan** | `ADC_SAMPLETIME_28_5` (`1.52 µs`) | `ADC_SAMPLETIME_7_5` (`0.74 µs`, **2.05× faster**) | `~513–523 µs` crosstalk-free full 82-key scan (`~1,912–1,949 Hz`), RAM-only Hardware Scan Timing Tuner (`0xB6`) |
| **2.4 GHz & Bluetooth Wireless** | **Full support** (2.4G 1 kHz, BT 1/2/3, battery mgmt) | **Full support** (identical wireless & battery stack) | **Wired USB only** (wireless radio/power stack not implemented) |
| **Stock Wireless Keybinds & Under-Caps Switch** | **Full support** (`Fn+E/R/T/Y/U`, `Fn+Space`, switch under Caps Lock) | **Full support** | Not applicable (wired only) |
| **Stock Switch Tuning (`Akko AstroLink 3.40 mm`)** | Uses factory Flash calibration (`0x08032000..0x080377FF`) | Uses factory Flash calibration | Reads genuine per-key factory spans (`530–664` counts) + thermal/`VDDA` drift + **native Wootility `Akko Astrolink` (`ID 28`, `3.40 mm`) default** |
| **Analog Features** | MonsGeek RT, Snap Tap, DKS, Mod-Tap | Same stock features, fed by 0-lag raw ADC | Full **Wooting 80HE** engine: RT, Continuous RT, SOCD / Snap Tap, **Rappy Snappy**, 4-point DKS, Mod-Tap, Toggle, 4-layer Fn, 4 onboard profiles |
| **RGB Lighting** | Stock MonsGeek effects | Stock MonsGeek effects | 60 FPS per-key Wootility WS2812 RGB (`PC5` rail driven HIGH, 82-LED serpentine) |
| **Gamepad HID Mode** | None | None | Dynamic **Off (`0x1402`, 0 gamepad HIDs)** / Classic (`0x1401`) / Xbox (`0x1400`) with clean single USB soft-reconnect |
| **Companion Software** | Official MonsGeek Driver or [**`monsgeek-app` + PR #1**](software/monsgeek-app-pr/README.md) | [**`monsgeek-app` + PR #1**](software/monsgeek-app-pr/README.md) (recommended) or MonsGeek Driver | **Wootility** (Desktop / Web) + [**M1 V5 CFW Control Panel**](tools/m1v5/m1v5_control.py) |
| **Binary Size & Safety** | `120,960 B` (`0x08005000..0x0802287F`) | `120,960 B` (`0x08005000..0x0802287F`) | `80,532 B` (`0x08005000..0x08018A93`, 56% of app slot) |
| **Bootloader & Factory Cal Protection** | App slot only | App slot only | App slot only — never touches RY5088 bootloader (`0x08000000..0x08004FFF`) or factory calibration (`0x08032000..0x080377FF`) |

### Which Track Should You Pick?
- **Want absolute lowest wired latency, Wootility UI, Rappy Snappy, true 8 kHz HS USB, and full open-source control?** → Flash **Stage 2 Wootility 80HE 8K CFW** (`--stage2`).
- **Need 2.4 GHz / Bluetooth wireless, battery mode, and original stock keybinds, but hate stock's sluggish 6-frame ADC filter lag?** → Flash **Stage 1 Raw Turbo** (`--stage1`) and pair it with **`monsgeek-app` + PR #1**.
- **Want untouched factory firmware for comparison, RMA, or troubleshooting?** → Flash **Stock v402** (`--revert-stock`).

---

## Companion Software Comparison

| Software | Compatible Firmware | Highlights | Tradeoffs |
|---|---|---|---|
| **Wootility (Desktop/Web) + [M1 V5 CFW Control Panel](tools/m1v5/m1v5_control.py)** | Stage 2 Wootility 8K CFW | Best-in-class analog UI (per-key RT, SOCD, Rappy Snappy, Akko AstroLink 3.40 mm switch selector, 8 kHz/1 kHz polling toggle, RGB, linked profiles) + local Web UI/CLI exposing every hardware knob Wootility hides (ADC filter `0..3`, RAM scan timing tuner `0xB6`, latency histogram, thermal/`VDDA`, 82-key raw ADC heatmap, 1-click presets). | Wired-only firmware; Wootility shows a non-blocking counterfeit banner (hardware is not Wooting-manufactured). |
| **[`monsgeek-app`](https://github.com/ItsTatsuya/monsgeek-app) + [Our PR #1](software/monsgeek-app-pr/README.md)** | Stock v402 & Stage 1 Raw Turbo | Native lightweight Rust/GPUI Windows app, direct USB HID (no `iot_manager_rs.exe` or browser bridge). Our PR adds dual VID (`0x3151`+`0x38EE`), wireless sleep timers (`0x11/0x91`), OS auto-detect (`0x17/0x97`), rotary knob remapping, Raw Input latency/jitter percentiles (`min/med/p95/p99/max` + RMS jitter), and bootloader/CFW detection. | Only talks to MonsGeek protocol (`3151:5030` / `38EE:xxxx`); does not configure Stage 2 Wootility CFW. |
| **Official MonsGeek Driver / Web Driver** | Stock v402 & Stage 1 Raw Turbo | Official vendor tool. | Heavy Electron/bridge stack, buggy/unintuitive UI, no jitter telemetry or hardware diagnostics. |

---

## 1-Command Firmware Switching (Windows)

Requires Python 3 + `hidapi` (`pip install hidapi`). Omit `--yes` on any command for a **read-only dry run** (validates chip header, vectors, size bounds, checksum, and live board identity before touching Flash).

`tools/m1v5/flash_2679.py` works seamlessly from **Stock (`3151:5030`)**, **Stage 1 (`3151:5030`)**, **Stage 2 Wootility CFW (`31E3:xxxx`)**, or **RY5088 Bootloader (`3151:502A`)** — and enforces `dev_id == 2679` with 3-attempt bootloader checksum verification (`0x55` accept / `0xAA` reject).

### Shortcut Flags (from repo root)

```powershell
# 1. Revert to Stock v402 (full 2.4G + BT + original stock keybinds):
python tools/m1v5/flash_2679.py --revert-stock --yes

# 2. Flash Stage 1 Raw Turbo (keeps full 2.4G + BT + stock keybinds, with zero-lag raw ADC patch):
python tools/m1v5/flash_2679.py --stage1 --yes

# 3. Flash Stage 2 Wootility 80HE 8K CFW (wired USB 2.0 HS 8kHz/1kHz + Wootility + Control Panel):
python tools/m1v5/flash_2679.py --stage2 --yes
```

### Explicit Image Paths

```powershell
# Stock v402:
python tools/m1v5/flash_2679.py releases/firmware_2679_v402.bin --yes

# Stage 1 Raw Turbo:
python tools/m1v5/flash_2679.py releases/firmware_2679_v402_RAW_TURBO.bin --yes

# Stage 2 Wootility 80HE 8K CFW:
python tools/m1v5/flash_2679.py releases/m1v5_tmr_2679_cfw_8k.bin --yes
```

### Hardware Recovery & Verification

- **Force Bootloader at any time:** Unplug USB, hold **`Esc`**, and plug USB back in -> keyboard enumerates in vendor RY5088 IAP bootloader (`3151:502A`), then run any flash command above.
- **Verify true USB 2.0 High-Speed & 8,000 Hz `bInterval`:**
  ```powershell
  python tools/m1v5/check_usb_speed.py
  ```
- **Stock / Stage 1 Wireless Keybinds Quick Reference** (remove Caps Lock keycap for physical mode switch: **Top = Mac/Wireless**, **Middle = USB Wired / Power Off**, **Bottom = Windows/Wireless**):
  - `Fn + E` / `Fn + R` / `Fn + T` — Bluetooth channels 1 / 2 / 3 (hold 3 s to pair)
  - `Fn + Y` — 2.4 GHz USB dongle (hold 3 s to pair)
  - `Fn + U` — Wired USB mode
  - `Fn + Space` — Battery level indicator

---

## Stage 2 Companion CFW Control Panel

Open **Wootility** (Desktop or Web) — your board appears immediately as **Wooting 80HE (M1 V5 TMR CFW)** with **Akko Astrolink (3.40 mm)** selected and live **8,000 Hz / 1,000 Hz** polling control in Settings.

For **every hardware/firmware setting Wootility doesn't expose**, launch the standalone dark Web UI / CLI companion (releases its HID handle between requests so it runs cleanly alongside Wootility):

```powershell
# Launch local Web Control Panel at http://127.0.0.1:8765 (or double-click tools/m1v5/M1 V5 CFW Control.bat):
python tools/m1v5/m1v5_control.py

# Or use CLI directly:
python tools/m1v5/m1v5_control.py status
python tools/m1v5/m1v5_control.py polling 8000     # 8000 | 1000 (synced with Wootility)
python tools/m1v5/m1v5_control.py gamepad off      # off (0x1402) | classic (0x1401) | xbox (0x1400)
python tools/m1v5/m1v5_control.py filter 0         # 0 (raw) .. 3 (EMA) for non-Tachyon
python tools/m1v5/m1v5_control.py profile 0        # 0..3
python tools/m1v5/m1v5_control.py tachyon on       # on | off
python tools/m1v5/m1v5_control.py save             # Commit to Flash
```

**What the CFW Control Panel exposes beyond Wootility:**
- Live `Akko Astrolink (3.40 mm)` switch status & Wootility-synced `8000 Hz / 1000 Hz` polling toggle
- Global non-Tachyon ADC filter shift (`0..3`) & live effective filter readout
- Dynamic USB Gamepad Mode (`Off 0x1402 / Classic 0x1401 / Xbox 0x1400`) & NKRO/6KRO toggle
- RAM-only Hardware Scan Timing Tuner (`0xB6`: `settle_col`, `settle_mux`, `adc_sampletime`, 4-stage µs breakdown + safe default reset)
- Live Scan Latency Benchmark (`min/avg/max µs`, `Hz`, 8-bucket histogram) & MCU Temp / `VDDA` Thermal Drift telemetry (`0xB4 / 0xB7`)
- Live 82-Key Raw TMR ADC / Baseline / Bottom / Travel heatmap & per-key Hall/RT inspector (`0xB5 / 0xB2 / 0xA3 / 0xA4`)
- 1-Click Profile Presets (`FPS + SOCD`, `CS2 (No SOCD)`, `Typing 1.60 mm`), 8-slot SOCD / Rappy Snappy editors, Quick RGB, Command Audit Log (`0xB3`), Save to Flash (`0xA2`), Soft Reconnect (`25`), and Bootloader entry (`0x02`).

---

## Building from Source

### Stage 2 Wootility 80HE 8K CFW (Linux / WSL2)

```bash
# 1. Host unit tests (CMake + CTest) and Python tool tests
cmake --preset host && cmake --build build-host && ctest --test-dir build-host --output-on-failure
pytest tools/tests/test_tools.py

# 2. ARM Cortex-M4F firmware build for MonsGeek M1 V5 TMR (dev_id=2679)
cmake -B build-arm-m1v5 -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=cmake/toolchains/arm-none-eabi.cmake \
  -DCFW_BOARD=boards/m1v5_tmr_2679.toml \
  -DCMAKE_BUILD_TYPE=Release
cmake --build build-arm-m1v5

# 3. Pack 512-byte RY5088 AT32F405 chip header (copied from stock v402) + raw ARM binary
python3 -c '
from pathlib import Path
hdr = Path("releases/firmware_2679_v402.bin").read_bytes()[:0x200]
app = Path("build-arm-m1v5/firmware/fun60pro_cfw_m1v5_tmr_2679.bin").read_bytes()
Path("releases/m1v5_tmr_2679_cfw_8k.bin").write_bytes(hdr + app)
'
```

### Stage 1 Raw Turbo Patch (Linux / WSL2)

```bash
# Runs simulation unit tests, verifies stock bytes, assembles & disassembles all 3 Cortex-M4F patches:
python3 tools/m1v5/build_2679_raw_turbo.py
```

### Companion `monsgeek-app` + Original PR #1 (Windows MSVC + Rust)

See [`software/monsgeek-app-pr/README.md`](software/monsgeek-app-pr/README.md) for direct clone (`Gavinboley/monsgeek-app@feat/m1v5-turbo`) and `git am` instructions using the archived patches in `software/monsgeek-app-pr/`.

---

## Repository Layout

| Path | Description |
|---|---|
| `releases/firmware_2679_v402.bin` | Official Stock v402 (`120,960 B`, full 2.4G + BT, `--revert-stock` target) |
| `releases/firmware_2679_v402_RAW_TURBO.bin` | Stage 1 Raw Turbo (`120,960 B`, 0-frame raw ADC + 2.05× ADC sample speed, keeps 2.4G + BT) |
| `releases/m1v5_tmr_2679_cfw_8k.bin` | Stage 2 Wootility 80HE 8K CFW (`80,532 B`, USB 2.0 HS 8 kHz/1 kHz, Akko AstroLink 3.40 mm) |
| `releases/SHA256SUMS.txt` | SHA-256 verification checksums for all three firmware images |
| `boards/m1v5_tmr_2679.toml` | Board definition: 82-key matrix, Wooting 80HE `6×17` layout, `full_travel_cmm = 340`, `default_switch_type = 28` (`Akko Astrolink`), serpentine LED map |
| `firmware/` | Clean-room C11 core (`hall`, `keymap`, `rgb`, `storage`, `usb_desc`, `wootility`) & AT32F405 BSP |
| `docs/STAGE1_RAW_TURBO.md` | Full technical breakdown of the 3 Stage 1 Cortex-M4F binary patches |
| `software/monsgeek-app-pr/` | Archived `git format-patch` series & build guide for [`ItsTatsuya/monsgeek-app#1`](https://github.com/ItsTatsuya/monsgeek-app/pull/1) |
| `tools/m1v5/flash_2679.py` | Model-locked RY5088 USB HID flasher (`dev_id=2679`) with `--revert-stock`, `--stage1`, `--stage2` |
| `tools/m1v5/build_2679_raw_turbo.py` | Reproducible Stage 1 Cortex-M4F assembler/patcher with unit tests & Capstone audit |
| `tools/m1v5/m1v5_control.py` | Local Web UI + CLI Control Panel for all non-Wootility Stage 2 settings |
| `tools/m1v5/M1 V5 CFW Control.bat` | Portable 1-click Windows launcher for the Control Panel |
| `tools/m1v5/check_usb_speed.py` | Windows USB 2.0 High-Speed & 8,000 Hz / 1,000 Hz `bInterval` verifier |
| `tools/m1v5/bench_2679.py` | 82-key latency, noise floor, and crosstalk benchmark suite |
| `tools/m1v5/configure_profiles_2679.py` | Scriptable profile configurator (`P0 FPS+SOCD`, `P1 CS2`, `P2 Typing`) |
| `tools/m1v5/rescue_2679.py` | Safe recovery / bootloader rescue utility |

## License

MIT — see [LICENSE](LICENSE). Upstream Stage 2 firmware architecture originally by [W-Nana/fun60pro_cfw](https://github.com/W-Nana/fun60pro_cfw).
