
import argparse
import serial
import struct
import time as clock
import numpy as np
import matplotlib.pyplot as plt

# Configuration
TEST_MODE = False #true for testing without STM32, False when using STM32 UART
PORT = "COM7" #mine is COM7
BAUD_RATE = 38400
ADC_BITS = 12
VREF = 3.3

parser = argparse.ArgumentParser(description="Read a SignalWorks recording or plot synthetic samples.")
parser.add_argument("--port", default=PORT, help="ST-Link serial port")
parser.add_argument("--offline", action="store_true", default=TEST_MODE)
parser.add_argument("--expected-frequency", type=float, metavar="HZ")
parser.add_argument("--expected-amplitude", type=float, metavar="VOLTS")
parser.add_argument("--expected-offset", type=float, metavar="VOLTS")
args = parser.parse_args()

expected = (args.expected_frequency, args.expected_amplitude, args.expected_offset)
if args.offline and all(value is None for value in expected):
    expected = (1000, 1000 * VREF / 4095, 2048 * VREF / 4095)
compare_input = any(value is not None for value in expected)
if compare_input and (any(value is None for value in expected) or
                      not all(np.isfinite(value) for value in expected) or
                      not 0 < expected[0] < 4000 or expected[1] <= 0):
    parser.error("Set all three expected input values; frequency must be between 0 and 4000 Hz and amplitude positive.")


def read_recording_bytes(port, size, timeout):
    data = bytearray()
    deadline = clock.monotonic() + timeout
    while len(data) < size and clock.monotonic() < deadline:
        data.extend(port.read(size - len(data)))
    return bytes(data)


# Receive or simulate recording
if args.offline:
    sample_rate = 8000
    sample_count = 24000

    test_samples = [2048, 2755, 3048, 2755,
                    2048, 1341, 1048, 1341]

    raw_data = np.tile(
        np.array(test_samples, dtype="<u2"), 3000
    ).tobytes()

else: #for when TEST_MoDe is false-----> using stm32 UART
    try:
        with serial.Serial(args.port, BAUD_RATE, timeout=0.5, write_timeout=2) as stm32:
            stm32.reset_input_buffer()
            if stm32.write(b'R') != 1:
                raise SystemExit("Could not send recording request.")

            header = read_recording_bytes(stm32, 8, 3)
            if not header:
                raise SystemExit("No recording received. Check the port and make sure a valid recording is ready.")
            if len(header) != 8:
                raise SystemExit(f"Incomplete recording header: received {len(header)} of 8 bytes.")
            sample_rate, sample_count = struct.unpack("<II", header)
            if sample_rate != 8000 or sample_count != 24000:
                raise SystemExit(f"Unsupported recording parameters: {sample_rate} Hz, {sample_count} samples.")

            raw_data = read_recording_bytes(stm32, sample_count * 2, 25)
    except serial.SerialException as error:
        raise SystemExit(f"Serial transfer failed on {args.port}: {error}") from None

# Verify recording
if len(raw_data) != sample_count * 2:
    raise SystemExit(f"Incomplete recording: received {len(raw_data)} of {sample_count * 2} sample bytes.")

# Decode samples and calculate voltage and time
samples = np.frombuffer(raw_data, dtype="<u2")
voltage = samples.astype(float) * VREF / (2**ADC_BITS - 1)
time = np.arange(sample_count) / sample_rate
duration = sample_count / sample_rate

# Calculate waveform properties
amplitude = (np.max(voltage) - np.min(voltage)) / 2
offset = np.mean(voltage)

# Calculate frequency using FFT
fft = np.abs(np.fft.rfft(voltage - offset))
frequencies = np.fft.rfftfreq(sample_count, 1 / sample_rate)
frequency = frequencies[np.argmax(fft[1:]) + 1] if np.ptp(samples) else None

frequency_result = f"{frequency:.3f} Hz" if frequency is not None else "n/a (constant samples)"

# Calculate errors
if compare_input:
    expected_freq, expected_amplitude, expected_offset = expected
    amp_error = abs(amplitude - expected_amplitude)
    freq_error = abs(frequency - expected_freq) if frequency is not None else None

# Generate expected waveform
if compare_input:
    reference = expected_offset + expected_amplitude * np.sin(2 * np.pi * expected_freq * time)

# Display and save results
results = f"""
Source: {"offline synthetic samples" if args.offline else "UART"}
Sampling rate: {sample_rate} Hz
Sample count: {sample_count}
Duration: {duration} seconds
Data size: {len(raw_data)} bytes
Amplitude: {amplitude:.3f} V
Peak-to-peak voltage: {2 * amplitude:.3f} V
DC offset: {offset:.3f} V
Dominant frequency (FFT): {frequency_result}
"""
if compare_input:
    results += f"""Expected input amplitude: {expected_amplitude:.3f} V
Expected input frequency: {expected_freq:.3f} Hz
Expected input offset: {expected_offset:.3f} V
Amplitude error: {amp_error:.3f} V ({100 * amp_error / expected_amplitude:.3f}%)
"""
    if freq_error is not None:
        results += f"Frequency error: {freq_error:.3f} Hz ({100 * freq_error / expected_freq:.3f}%)\n"

print(results)

with open("recording_results.txt", "w") as file:
    file.write(results)

# Save samples
np.savetxt(
    "recorded_samples.csv",
    np.column_stack((time, samples, voltage)),
    delimiter=",",
    header="Time,ADC_Value,Voltage",
    comments=""
)

# Plot full recording
plt.figure()
plt.plot(time, voltage)
plt.xlabel("Time (s)")
plt.ylabel("Voltage (V)")
plt.title("Full Recording")
plt.grid()
plt.savefig("full_recording.png")

# Compare first 5 milliseconds
n = int(sample_rate * 0.005)

plt.figure()
plt.plot(time[:n] * 1000, voltage[:n], label="Recorded")
if compare_input:
    plt.plot(time[:n] * 1000, reference[:n], "--", label="Expected input")
    plt.legend()
plt.xlabel("Time (ms)")
plt.ylabel("Voltage (V)")
plt.title("Waveform Comparison" if compare_input else "Recording Detail")
plt.grid()
plt.savefig("waveform_comparison.png")

if plt.get_backend().lower() != "agg":
    plt.show()
