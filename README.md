# SignalWorks

SignalWorks records 24,000 samples at 8,000 samples per second on the NUCLEO-F303K8, stores them in SPI flash, and exports them over USB serial.

## Record a waveform

1. Press and release **ARM/START (D2)**. READY blinks while flash is prepared, then stays on.
2. Press and release **ARM/START** again. RECORDING stays on through the three-second capture and finalization.
3. When COMPLETE stays on, run the reader below. COMPLETE blinks during export. Pressing **ARM/START** from COMPLETE prepares a new recording and erases the previous one.

**RESET (D3)** cancels active work and returns to idle (all LEDs off), unless a hardware fault remains (ERROR on). Reset does not erase a completed recording, so the reader can export it even from idle.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PREPARING: ARM/START
    COMPLETE --> PREPARING: ARM/START
    PREPARING --> READY: slot erased
    READY --> RECORDING: ARM/START
    RECORDING --> FINALIZING: sampling stopped
    FINALIZING --> COMPLETE: all data and validity saved
    IDLE --> EXPORTING: R with valid recording
    COMPLETE --> EXPORTING: R with valid recording
    EXPORTING --> COMPLETE: transfer finished
    ERROR --> IDLE: RESET if fault cleared
```

A fault in any state enters ERROR. RESET from any other state returns to IDLE if hardware is healthy. ARM/START and export requests received while work is in progress are ignored.

## Export a completed recording

1. Import [firmware/SignalWorks](firmware/SignalWorks) into STM32CubeIDE. Build and flash it with `RECORDING_TEST_MODE` set to `0`.
2. Install the Python dependencies: `python -m pip install pyserial numpy matplotlib`.
3. Once a recording is saved in flash, run `python recording_reader.py --port COM3` from the repository root. Replace `COM3` with the board's ST-Link serial port. Export takes about 13 seconds at 38,400 baud, 8N1, and saves a CSV, two plots, and a results summary in the current directory. Export also works after a reset; requests while recording are ignored.

To compare against a known sine input, supply its settings, for example `--expected-frequency 1000 --expected-amplitude 1 --expected-offset 1.65` (Hz and volts; amplitude is half the peak-to-peak voltage).

For offline plotting, run `python recording_reader.py --offline`. To test UART without a stored recording, set `RECORDING_TEST_MODE` to `1` in [main.c](firmware/SignalWorks/Core/Src/main.c), then build, flash, and run the reader with `--port`.

## Run the hardware bench suite

See [the bench guide](bench_tests/README.md) to build and flash a bench-enabled recorder,
run the sine and square test cases with the JDS6600 and Rigol DHO802, and save
scope screenshots, raw captures, and test results for the report.
