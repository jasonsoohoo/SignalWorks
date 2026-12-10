# SignalWorks

SignalWorks records 24,000 samples at 8,000 samples per second on the NUCLEO-F303K8, stores them in SPI flash, and exports them over USB serial.

## Export a completed recording

1. Import [firmware/SignalWorks](firmware/SignalWorks) into STM32CubeIDE. Build and flash it with `RECORDING_TEST_MODE` set to `0`.
2. Install the Python dependencies: `python -m pip install pyserial numpy matplotlib`.
3. Once a recording is saved in flash, run `python recording_reader.py --port COM3` from the repository root. Replace `COM3` with the board's ST-Link serial port. Export takes about 13 seconds at 38,400 baud, 8N1, and saves a CSV, two plots, and a results summary in the current directory. Export also works after a reset; requests while recording are ignored.

To compare against a known sine input, supply its settings, for example `--expected-frequency 1000 --expected-amplitude 1 --expected-offset 1.65` (Hz and volts; amplitude is half the peak-to-peak voltage).

For offline plotting, run `python recording_reader.py --offline`. To test UART without a stored recording, set `RECORDING_TEST_MODE` to `1` in [main.c](firmware/SignalWorks/Core/Src/main.c), then build, flash, and run the reader with `--port`.
