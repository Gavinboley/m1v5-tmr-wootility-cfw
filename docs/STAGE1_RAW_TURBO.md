# Stage 1 Raw Turbo (`firmware_2679_v402_RAW_TURBO.bin`)

**Stage 1 Raw Turbo** is a surgical binary patch of the official MonsGeek M1 V5 TMR v402 firmware (`dev_id = 2679`, `ry5088_m1v5heb_soc_8k_dfn4`, Artery `AT32F405RCT7`) that eliminates the stock firmware's multi-frame ADC smoothing lag while preserving **100% of stock features**:

- Full **2.4 GHz wireless** (`Fn+Y`), **Bluetooth 1/2/3** (`Fn+E/R/T`), and **Wired USB** (`Fn+U`) support
- Stock under-Caps-Lock wireless mode switch, battery indicator (`Fn+Space`), sleep timers, and rotary knob
- Full compatibility with the community [**`monsgeek-app`**](https://github.com/ItsTatsuya/monsgeek-app) (+ [PR #1](../software/monsgeek-app-pr/README.md)) and official MonsGeek Driver
- Identical binary size (`120,960 bytes`) and safe RY5088 IAP app-slot bounds (`0x08005000..0x0802287F`) — never touches the vendor bootloader (`0x08000000..0x08004FFF`) or factory TMR calibration (`0x08032000..0x080377FF`)

---

## Why Stock v402 Feels Sluggish

Reverse-engineering `firmware_2679_v402.bin` (Cortex-M4F Thumb-2) uncovered two major latency bottlenecks baked into MonsGeek's stock firmware:

1. **Slow ADC sample window (`0x0801356E`):** Stock initializes the AT32F405 ADC channel sample time to `ADC_SAMPLETIME_28_5` (`#3`, `~1.52 µs` per conversion) despite the M1 V5 TMR's low-impedance Hall/TMR mux output settling cleanly at `ADC_SAMPLETIME_7_5` (`#1`, `~0.74 µs`, `2.05×` faster, `< 1 LSB` RMS noise).
2. **Heavy 8-frame boxcar + 50% recursive IIR filter on both scan loops (`0x08005B7C` & `0x0800640C`):** Every key's ADC sample is averaged over an 8-frame ring buffer (`sum(ring) >> 3`) and then fed into a 50% recursive IIR (`(avg8 + prev) >> 1`). On a crisp key press or Rapid Trigger reversal, this introduces **~4.5–6+ scan frames of phase lag** before the filtered travel reaches 90% of the physical switch movement.

---

## The Three Binary Patches

All three patches are assembled cleanly from Cortex-M4F Thumb-2 source with fail-closed pre-patch byte verification and Capstone disassembly audit by [`tools/m1v5/build_2679_raw_turbo.py`](../tools/m1v5/build_2679_raw_turbo.py):

| # | Flash Address | Stock v402 Behavior | Stage 1 Raw Turbo Patch | Impact |
|---|---|---|---|---|
| 1 | `0x0801356E` (2 B) | `movs r3, #3` (`ADC_SAMPLETIME_28_5`, `1.52 µs`) | `movs r3, #1` (`ADC_SAMPLETIME_7_5`, `0.74 µs`) | `2.05×` faster ADC conversion |
| 2 | `0x08005B7C..0x08005D07` (396 B slot) | 8-frame ring boxcar + 50% recursive IIR on full 82-key matrix | **Adaptive Zero-Phase-Lag Raw Engine** (`>= 4` ADC counts -> instant 0-frame raw passthrough; `< 4` counts stationary noise -> `(raw + prev + 1) >> 1`) | **0-frame step & RT reversal lag** (down from 6+ frames) while keeping stationary jitter `<= ±1 LSB` |
| 3 | `0x0800640C..0x08006467` (92 B slot) | Same 8-frame boxcar + IIR on priority 6-key fast-poll loop | Same **Adaptive Zero-Phase-Lag Raw Engine** | Instant priority-key actuation & reversal |

### Adaptive Raw Threshold (`RAW_THRESHOLD = 4` ADC counts)
On the M1 V5 TMR's 12-bit ADC (~591 median counts over `3.40 mm`, i.e. `~174 counts/mm`), `4` ADC counts corresponds to **`~0.023 mm`**:
- Any real keystroke or Rapid Trigger reversal (`0.10 mm` = `~17–20` counts) crosses the threshold immediately -> **100% raw, 0-frame lag**.
- Stationary thermal noise (`±1–2` counts at rest) stays below the threshold -> damped smoothly to `<= ±1 LSB` (`±0.006 mm`), preventing idle flicker or false actuation.

---

## Rebuilding from Stock v402

Requires Python 3, `capstone` (`pip install capstone`), and `arm-none-eabi-as` / `ld` / `objcopy`:

```bash
python3 tools/m1v5/build_2679_raw_turbo.py
```

The builder runs built-in simulation unit tests (step response, Rapid Trigger 0.10 mm reversal, stationary noise damping, cold-boot lock), verifies exact original stock bytes (refusing to patch mismatched images), disassembles all 3 patches, and reproduces `releases/firmware_2679_v402_RAW_TURBO.bin` byte-for-byte (`SHA-256: 0f80cc11783d0c63be2ecaaa8808e30b3e1fc49ad75d0dc6659aecc3fab74896`).

## Flashing & Reverting

```powershell
# Flash Stage 1 Raw Turbo (from Stock, Stage 2 Wootility CFW, or Bootloader):
python tools/m1v5/flash_2679.py --stage1 --yes

# Revert to untouched Stock v402 at any time:
python tools/m1v5/flash_2679.py --revert-stock --yes
```
