# MonsGeek M1 V5 TMR — Wootility 80HE 8K Custom Firmware & Control Panel

Clean-room open-source firmware replacing the stock MonsGeek M1 V5 TMR (`dev_id = 2679`, Artery `AT32F405RCT7`) firmware with a full **Wooting 80HE (`31E3:1400 / 1401 / 1402`) 8,000 Hz USB 2.0 High-Speed** implementation, complete with native **Wootility** compatibility and a standalone **CFW Control Panel** for every hardware/firmware setting Wootility doesn't expose.

> Built upon the clean-room architecture of [`W-Nana/fun60pro_cfw`](https://github.com/W-Nana/fun60pro_cfw) (upstream PR [`W-Nana/fun60pro_cfw#1`](https://github.com/W-Nana/fun60pro_cfw/pull/1)).

---

## Highlights & Measured Hardware Performance

- **Native Wootility 80HE Support (`31E3:1402 / 1401 / 1400`):** Exact 82-key `6×17` ANSI visual matrix mapping (no phantom numpad), 4 onboard profiles + linked profiles, Rapid Trigger, Continuous Rapid Trigger, SOCD / Snap Tap, Rappy Snappy, 4-point DKS, Mod-Tap, Toggle, 4-layer Fn, and 60 FPS per-key WS2812 RGB (`PC5` LED power rail driven HIGH at boot, 82-LED serpentine mapping).
- **Locked True 8,000 Hz USB 2.0 High-Speed (`CFW_USB_FORCE_8K=1`):** Verified on Windows USB root hub IOCTL as `bcdUSB=0x0200`, `HighSpeed (480 Mbps)`, Keyboard NKRO `EP 0x82 bInterval = 1` (**`8,000 Hz / 125 µs`**). Cannot be accidentally downgraded by `ForceFS` or `setHs = 0`.
- **Dynamic Gamepad Mode & True NoGamepad PID (`0x1402`):** Turning Gamepad Mode OFF in Wootility or the CFW Control Panel flushes Flash and performs a single clean USB soft-reconnect to PID `0x1402`, switching IF0 to a Vendor `0xFF00` placeholder so Windows sees **0 HID Gamepad devices**.
- **True Zero-Filter Raw ADC in Tachyon Mode:** Measured 82-key TMR peak-to-peak resting noise is `<= 8 LSB` (`±0.02 mm`), allowing `eff_filter_shift = 0` (zero EMA smoothing delay) in Tachyon Mode with `0.00 mm` resting travel and zero ghost actuation at `0.10 mm`.
- **Crosstalk-Free Full-Matrix Scan:** `~513–523 µs` average full 82-key scan (`~1,912–1,949 Hz`), hardware `col=1296 cyc (6.0 µs)`, `mux=648 cyc (3.0 µs)`, `adc_sampletime=4 (41.5 cyc)`, thermal & `VDDA` drift compensation.
- **Factory Calibration & Bootloader Safety:** App slot strictly bounded to `0x08005200..0x08027FFF` (`80,484 B` packed, 56% of slot). Never touches the vendor RY5088 IAP bootloader (`0x08000000..0x08004FFF`) or factory TMR calibration (`0x08032000..0x080377FF`). Hold `Esc` while plugging in USB (or send `ENTER_UPDATE_MODE`) at any time to return to `3151:502A` bootloader and revert to stock.

---

## Quick Start (Windows)

### 1. Flash Ready-to-Use Firmware (`releases/m1v5_tmr_2679_cfw_8k.bin`)

Requires Python 3 + `hidapi` (`pip install hidapi`).

```powershell
# Dry run (validates image header, vectors, checksum, and live board):
python tools/m1v5/flash_2679.py releases/m1v5_tmr_2679_cfw_8k.bin

# Flash to keyboard (works from Stock 3151:5030, existing CFW 31E3:xxxx, or Bootloader 3151:502A):
python tools/m1v5/flash_2679.py releases/m1v5_tmr_2679_cfw_8k.bin --yes
```

Verify true USB 2.0 High-Speed 8,000 Hz polling:
```powershell
python tools/m1v5/check_usb_speed.py
```

### 2. Configure with Wootility + Companion CFW Control Panel

- Open **Wootility** (Desktop or Web) — your board appears immediately as **Wooting 80HE (M1 V5 TMR CFW)**.
- For **everything Wootility cannot configure**, launch the standalone dark Web UI / CLI companion (releases its HID handle between requests so it runs cleanly alongside Wootility):

```powershell
# Launch local Web Control Panel at http://127.0.0.1:8765
python tools/m1v5/m1v5_control.py

# Or use CLI directly:
python tools/m1v5/m1v5_control.py status
python tools/m1v5/m1v5_control.py gamepad off      # off | classic | xbox
python tools/m1v5/m1v5_control.py filter 0         # 0 (raw) .. 3 (EMA) for non-Tachyon
python tools/m1v5/m1v5_control.py profile 0        # 0..3
python tools/m1v5/m1v5_control.py tachyon on       # on | off
python tools/m1v5/m1v5_control.py save             # Commit to Flash
```

**What the CFW Control Panel exposes beyond Wootility:**
- Global non-Tachyon ADC filter shift (`0..3`) & live effective filter readout
- Dynamic USB Gamepad Mode (`Off 0x1402 / Classic 0x1401 / Xbox 0x1400`) & NKRO/6KRO toggle
- RAM-only Hardware Scan Timing Tuner (`0xB6`: `settle_col`, `settle_mux`, `adc_sampletime`, 4-stage µs breakdown + safe default reset)
- Live Scan Latency Benchmark (`min/avg/max µs`, `Hz`, 8-bucket histogram) & MCU Temp / `VDDA` Thermal Drift telemetry (`0xB4 / 0xB7`)
- Live 82-Key Raw TMR ADC / Baseline / Bottom / Travel heatmap & per-key Hall/RT inspector (`0xB5 / 0xB2 / 0xA3 / 0xA4`)
- 1-Click Profile Presets (`FPS + SOCD`, `CS2 (No SOCD)`, `Typing 1.60 mm`), 8-slot SOCD / Rappy Snappy editors, Quick RGB, Command Audit Log (`0xB3`), Save to Flash (`0xA2`), Soft Reconnect (`25`), and Bootloader entry (`0x02`).

---

## Building from Source (Linux / WSL2)

```bash
# 1. Host unit tests (CMake + CTest)
cmake --preset host && cmake --build build-host && ctest --test-dir build-host --output-on-failure

# 2. ARM Cortex-M4F firmware build for MonsGeek M1 V5 TMR (dev_id=2679)
cmake -B build-arm-m1v5 -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-arm-none-eabi.cmake \
  -DCFW_BOARD=boards/m1v5_tmr_2679.toml \
  -DCMAKE_BUILD_TYPE=Release
cmake --build build-arm-m1v5

# 3. Pack 512-byte RY5088 AT32F405 chip header + raw ARM binary
python3 -c '
from pathlib import Path
hdr = b"AT32F405 8KMKB  " + b"\x00" * (0x200 - 16)
app = Path("build-arm-m1v5/firmware/fun60pro_cfw_m1v5_tmr_2679.bin").read_bytes()
Path("releases/m1v5_tmr_2679_cfw_8k.bin").write_bytes(hdr + app)
'
```

---

## Repository Layout

| Path | Description |
|---|---|
| `boards/m1v5_tmr_2679.toml` | Board definition: 82-key matrix, Wooting 80HE `6×17` layout, serpentine LED map, `force_8k = true` |
| `firmware/` | Clean-room C11 core (`hall`, `keymap`, `rgb`, `storage`, `usb_desc`, `wootility`) & AT32F405 BSP |
| `releases/m1v5_tmr_2679_cfw_8k.bin` | Prebuilt Stage 2 v11 image ready for `flash_2679.py` |
| `tools/m1v5/m1v5_control.py` | Local Web UI + CLI Control Panel for all non-Wootility settings |
| `tools/m1v5/flash_2679.py` | Model-locked RY5088 USB HID flasher (`dev_id=2679`) |
| `tools/m1v5/check_usb_speed.py` | Windows USB 2.0 High-Speed & 8,000 Hz `bInterval` verifier |
| `tools/m1v5/bench_2679.py` | 82-key latency, noise floor, and crosstalk benchmark suite |
| `tools/m1v5/configure_profiles_2679.py` | Scriptable profile configurator (`P0 FPS+SOCD`, `P1 CS2`, `P2 Typing`) |
| `tools/m1v5/rescue_2679.py` | Safe recovery / bootloader rescue utility |

## License

MIT — see [LICENSE](LICENSE). Upstream firmware architecture originally by [W-Nana/fun60pro_cfw](https://github.com/W-Nana/fun60pro_cfw).
