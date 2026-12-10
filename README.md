# SignalWorks

SignalWorks is a CPE 185 waveform acquisition and data logging project for the NUCLEO-F303K8. The UART test streams a synthetic waveform of 24,000 samples at a declared 8,000 samples per second; it does not use the ADC or SPI flash.

## Build and test over UART

1. In STM32CubeIDE, import the existing project from [firmware/SignalWorks](firmware/SignalWorks).
2. For a synthetic UART test, set `RECORDING_TEST_MODE` to `1` in [main.c](firmware/SignalWorks/Core/Src/main.c). Build and flash the project. Keep the setting at `0` for normal builds.
3. Install the Python dependencies: `python -m pip install pyserial numpy matplotlib`.
4. In [recording_reader.py](recording_reader.py), set `PORT` to the board's ST-Link virtual serial port and leave `TEST_MODE` set to `False`. The UART uses 38,400 baud, 8 data bits, no parity, and 1 stop bit.
5. Run `python recording_reader.py` from the repository root. The reader requests the waveform and saves plots, a sample CSV, and a results summary in the current directory.

For offline plotting without a board, set Python's `TEST_MODE` to `True` and run the same command.
