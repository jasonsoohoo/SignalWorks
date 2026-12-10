
import serial
import struct
import numpy as np
import matplotlib.pyplot as plt

# Configuration
TEST_MODE = False #true for testing without STM32, False when using STM32 UART
PORT = "COM7" #mine is COM7
BAUD_RATE = 38400
ADC_BITS = 12
VREF = 3.3

EXPECTED_FREQ = 1000
EXPECTED_AMPLITUDE = 1000 * VREF / 4095
EXPECTED_OFFSET = 2048 * VREF / 4095

# Receive or simulate recording
if TEST_MODE:
    sample_rate = 8000
    sample_count = 24000

    test_samples = [2048, 2755, 3048, 2755,
                    2048, 1341, 1048, 1341]

    raw_data = np.tile(
        np.array(test_samples, dtype="<u2"), 3000
    ).tobytes()

else: #for when TEST_MoDe is false-----> using stm32 UART
    with serial.Serial(PORT, BAUD_RATE, timeout=30, write_timeout=2) as stm32:
        stm32.reset_input_buffer()
        if stm32.write(b'R') != 1:
            raise OSError("Could not send recording request")

        header = stm32.read(8)
        if len(header) != 8:
            raise ValueError("Incomplete recording header; check the port and firmware test mode")
        sample_rate, sample_count = struct.unpack("<II", header)
        print("Raw header:", header.hex())
        print("Received sample rate:", sample_rate)
        print("Received sample count:", sample_count)

        if sample_rate != 8000 or sample_count != 24000:
            raise ValueError("Invalid recording parameters")

        raw_data = stm32.read(sample_count * 2)

# Verify recording
if len(raw_data) != sample_count * 2:
    raise ValueError("Incomplete recording")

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
frequency = frequencies[np.argmax(fft[1:]) + 1]

# Calculate errors
freq_error = abs(frequency - EXPECTED_FREQ)
amp_error = abs(amplitude - EXPECTED_AMPLITUDE)

# Generate expected waveform
reference = EXPECTED_OFFSET + EXPECTED_AMPLITUDE * np.sin(
    2 * np.pi * EXPECTED_FREQ * time
)

# Display and save results
results = f"""
Simulation mode: {TEST_MODE}
Sampling rate: {sample_rate} Hz
Sample count: {sample_count}
Duration: {duration} seconds
Data size: {len(raw_data)} bytes
Amplitude: {amplitude:.3f} V
Peak-to-peak voltage: {2 * amplitude:.3f} V
DC offset: {offset:.3f} V
Frequency: {frequency:.3f} Hz
Expected amplitude: {EXPECTED_AMPLITUDE:.3f} V
Expected frequency: {EXPECTED_FREQ} Hz
Amplitude error: {amp_error:.3f} V
Frequency error: {freq_error:.3f} Hz
Amplitude error (%): {100 * amp_error / EXPECTED_AMPLITUDE:.3f}
Frequency error (%): {100 * freq_error / EXPECTED_FREQ:.3f}
"""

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
plt.plot(time[:n] * 1000, reference[:n], "--", label="Expected")
plt.xlabel("Time (ms)")
plt.ylabel("Voltage (V)")
plt.title("Waveform Comparison")
plt.legend()
plt.grid()
plt.savefig("waveform_comparison.png")

plt.show()
