# SignalWorks bench suite

The suite runs the 1 kHz sine (T3) and 250 Hz square (T4) cases consecutively. It programs
the SeeSii JDS6600-60M, verifies each stimulus with the Rigol DHO802, then records and exports
three seconds of actual ADC data from the NUCLEO-F303K8. The second run checks that its UART frame
is not identical to the first. Acceptance limits are in [cases.py](cases.py).

## Setup and commissioning

From the repository root, with Python and your working USB VISA backend installed:

```powershell
python -m pip install -r bench_tests/requirements.txt
python -m bench_tests probe
```

## Desktop panel

Run `python -m bench_tests.gui` with a Python installation that includes Tcl/Tk
(`python -m tkinter` opens a test window). The panel checks both instruments at startup.
Startup and **Check connections & turn outputs off** disable both generator outputs and
refresh their readback, the USB identities, scope trigger state, and ST-LINK COM detection.
This switches the analog outputs off, not the generator's mains power or stored presets.
If auto-discovery finds multiple devices,
pass `--scope` and/or `--generator-port` when opening the panel.

Start in **Scope only** with the ADC disconnected. Follow the wiring shown in the
panel, match **CH1 probe** to the physical probe switch (default **10×**), acknowledge
the setup, and run the selected cases. After scope-only passes,
choose **Full recorder test** and follow the updated instructions for connecting the
ADC. Select the ST-LINK COM port (or enter it if the panel cannot identify it).
The panel shows the current test step and opens the saved evidence folder.
For an integrated firmware build and flash, launch the panel with
`--gcc <path> --programmer <path>`; without these options the full test expects
bench UART firmware already on the board.

## Command-line instrument checks

Use the Rigol USB VISA resource and the JDS6600 and ST-LINK COM ports shown on your PC. The
JDS6600 may need the [WCH CH340/CH341 driver](https://www.wch-ic.com/downloads/CH341SER_EXE.html).
Use the generator's normal waveform mode (not sweep or burst) and close applications that
already own the serial ports. The commands below use example ports:

```powershell
$scope = 'USB0::0x1AB1::0x044D::<SERIAL_NUMBER>::INSTR'
$generator = 'COM7'
$recorder = 'COM3'
python -m bench_tests probe --scope $scope --generator-port $generator --screenshot scope-check.png
```

The probe reads identities/settings and can save the current scope screen without
configuring either instrument or changing the generator outputs.

Connect generator **CH1** to scope **CH1** using high-impedance termination.
For a 10× probe, add `--probe-factor 10` to each `run` command; the CLI defaults to
1× for a direct BNC cable or a probe switched to 1×.
Use a common ground. For the first run, leave the recorder ADC disconnected and confirm both
stimuli on the actual generator and scope before adding the ADC to the same signal node:

```powershell
python -m bench_tests run --scope $scope --generator-port $generator --scope-only
```

The target is **2.0 Vpp centered at 1.65 V** (nominal range 0.65–2.65 V).
The suite verifies the voltage range on the scope before starting an ADC capture.
The suite sets the generator waveform, frequency, amplitude, DC offset, and square-wave
duty cycle over USB. It starts with both outputs off, enables only CH1 during a case,
and verifies both outputs are off again at the end. Leave generator CH2 unused.

The suite also sets the Rigol's CH1 coupling, probe attenuation, vertical scale and offset,
edge trigger, and horizontal timebase before each case. No front-panel changes are
needed between cases: the 1 kHz sine uses **500 µs/div** and the 250 Hz square uses
**2 ms/div**. The scope leaves the last acquisition frozen for review.

## Build, deploy, and run

Point the two variables to the executables supplied by STM32CubeIDE / STM32CubeProgrammer,
or use the bare executable names if both are on PATH. Connect only the intended ST-LINK, or
pass `--stlink-serial` to select it explicitly.

```powershell
$gcc = 'C:\path\to\arm-none-eabi-gcc.exe'
$programmer = 'C:\path\to\STM32_Programmer_CLI.exe'
python -m bench_tests run --scope $scope --generator-port $generator --recorder-port $recorder `
  --gcc $gcc --programmer $programmer
```

This builds the project with `SIGNALWORKS_BENCH_UART=1`, flashes and verifies the ELF over
SWD, then resets the board. To flash a bench ELF built elsewhere, use `--elf <path>` instead of
`--gcc`. To use already flashed bench firmware, omit both build and flash options.
To build without instruments, use `python -m bench_tests build --gcc $gcc --output bench_tests/runs/build`.

The bench firmware still uses the normal recorder, flash, and ADC paths. The extra UART commands
are opt-in at compile time: `?` reports the current state, `A` prepares flash, and `G` starts
from READY. The normal `R` export is unchanged. A typical release build does not enable the new
commands. Use `--case t3-sine-1khz` or `--case t4-square-250hz` to run just one case, and
`--adc-reference <volts>` if VREF has been independently measured.

## Report evidence

Each run creates a fresh UTC-stamped directory under `bench_tests/runs` (or `--output`).
The suite exits nonzero for a failed check, a hardware error, or an incomplete run.

| File | What it contains |
| --- | --- |
| `summary.json` | Run mode, Git revision/dirty flag, instrument identities, firmware hash when deployed, per-case results |
| `SignalWorks.elf`, `build.log`, `deploy.log` | Firmware and tool logs, when built or deployed by the suite |
| `scope.png` | PNG captured directly from the Rigol after the CH1 acquisition |
| `scope.json`, `scope-ch1.csv`, `scope-ch1-word.bin` | SCPI measurements/settings, calibrated **display** waveform, and raw WORD data |
| `generator.json` | Verified CH1 register settings (protocol units) |
| `uart-frame.bin`, `adc.csv` | Original UART frame and decoded ADC samples, when recording is enabled |
| `result.json` | Measured results, acceptance checks, and any errors or skipped capture |

Scope and ADC acquisitions observe the same continuous input but aren't sample-synchronized.
Use them for frequency and voltage comparisons, not point-by-point phase comparisons.

Instrument references: [Rigol DHO800/DHO900 programming guide](https://www.rigolna.com/support/downloads/)
and the [JDS6600 serial protocol](https://joy-it.net/en/products/JT-JDS6600).
