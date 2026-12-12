"""Drive the recorder state machine and analyze its normal UART export frame."""

import csv
from hashlib import sha256
from math import cos, pi, sin
import struct
from time import monotonic, sleep


SAMPLE_RATE = 8000
SAMPLE_COUNT = 24000
ADC_MAX = 4095
STATUS_REPLIES = {b"SWB1" + bytes([code]) + b"\n" for code in b"IPYGFCXE"}


class Recorder:
    def __init__(self, serial_port):
        self.port = serial_port
        self.port.reset_input_buffer()
        self.states = []

    def send(self, command):
        if self.port.write(command) != len(command):
            raise IOError(f"Incomplete recorder command: {command!r}")

    def wait_for(self, expected, timeout):
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            self.send(b"?")
            reply = self.port.read_until(b"\n", 32)
            if reply:
                if reply not in STATUS_REPLIES:
                    raise ValueError(f"Unexpected recorder status: {reply!r}")
                state = reply[4:5].decode("ascii")
                if not self.states or self.states[-1] != state:
                    self.states.append(state)
                if state == "E":
                    raise RuntimeError("Recorder entered ERROR; check the board and SPI flash")
                if state in expected:
                    return
            sleep(0.1)
        raise TimeoutError(f"No recorder state {expected!r}; last observed: {self.states[-1:]}. "
                           "Check COM port and that bench UART firmware is running.")

    def arm(self):
        self.wait_for("IC", 3)
        self.send(b"A")
        self.wait_for("Y", 20)

    def start(self):
        if self.states[-1:] != ["Y"]:
            raise RuntimeError("Recorder is not READY")
        self.send(b"G")

    def export(self, path):
        self.wait_for("C", 10)
        self.send(b"R")
        # Keep partial evidence if the board resets or the transfer times out.
        with path.open("wb") as frame:
            header = self.read_into(frame, 8, 3)
            if struct.unpack("<II", header) != (SAMPLE_RATE, SAMPLE_COUNT):
                raise ValueError(f"Unexpected recorder frame header: {header.hex()}")
            self.read_into(frame, SAMPLE_COUNT * 2, 25)

    def read_into(self, file, size, timeout):
        data = bytearray()
        deadline = monotonic() + timeout
        while len(data) < size and monotonic() < deadline:
            chunk = self.port.read(size - len(data))
            data.extend(chunk)
            file.write(chunk)
        if len(data) != size:
            raise TimeoutError(f"Recorder UART: got {len(data)} of {size} bytes")
        return data


def frequency_from_crossings(volts, rate, low, high):
    midpoint = (low + high) / 2
    rearm = low + 0.25 * (high - low)
    crossings = []
    armed = False
    for index, (previous, current) in enumerate(zip(volts, volts[1:])):
        if previous < rearm:
            armed = True
        if armed and previous <= midpoint < current:
            crossings.append(index + (midpoint - previous) / (current - previous))
            armed = False
    if len(crossings) < 2:
        return 0.0
    # Fit crossing time versus cycle index instead of relying on a single period.
    center = (len(crossings) - 1) / 2
    slope = sum((index - center) * crossing for index, crossing in enumerate(crossings))
    return rate * sum((index - center) ** 2 for index in range(len(crossings))) / slope


def sine_fit_r_squared(volts, average, frequency, rate):
    if frequency == 0:
        return 0.0
    radians_per_sample = 2 * pi * frequency / rate
    sine = [sin(index * radians_per_sample) for index in range(len(volts))]
    cosine = [cos(index * radians_per_sample) for index in range(len(volts))]
    sine_mean, cosine_mean = sum(sine) / len(sine), sum(cosine) / len(cosine)
    ss = cc = sc = ys = yc = yy = 0.0
    # Center the two basis columns to fit a DC intercept as well.
    for voltage, s, c in zip(volts, sine, cosine):
        s -= sine_mean
        c -= cosine_mean
        y = voltage - average
        ss += s * s
        cc += c * c
        sc += s * c
        ys += y * s
        yc += y * c
        yy += y * y
    determinant = ss * cc - sc * sc
    if determinant <= 0 or yy == 0:
        return 0.0
    return (cc * ys * ys - 2 * sc * ys * yc + ss * yc * yc) / (determinant * yy)


def analyze(path, waveform, reference_v):
    frame = path.read_bytes()
    if len(frame) != 8 + 2 * SAMPLE_COUNT:
        raise ValueError("Invalid SignalWorks frame length")
    rate, count = struct.unpack_from("<II", frame)
    if (rate, count) != (SAMPLE_RATE, SAMPLE_COUNT):
        raise ValueError("Invalid SignalWorks frame header")
    codes = [code for (code,) in struct.iter_unpack("<H", frame[8:])]
    if max(codes) > ADC_MAX:
        raise ValueError("UART frame contains codes outside the 12-bit ADC range")
    volts = [code * reference_v / ADC_MAX for code in codes]
    ordered = sorted(volts)
    low, high = ordered[count // 10], ordered[9 * count // 10]
    frequency = frequency_from_crossings(volts, rate, low, high)
    average = sum(volts) / count

    result = {
        "sample_rate_hz": rate, "sample_count": count, "duration_s": count / rate,
        "sha256": sha256(frame).hexdigest(), "adc_reference_v": reference_v,
        "frequency_hz": frequency, "peak_to_peak_v": ordered[-1] - ordered[0],
        "minimum_v": ordered[0], "maximum_v": ordered[-1], "average_v": average,
        "rail_samples": codes.count(0) + codes.count(ADC_MAX),
    }
    if waveform == "sine":
        result["sine_fit_r_squared"] = sine_fit_r_squared(volts, average, frequency, rate)
    else:
        result["duty_fraction"] = sum(value > (low + high) / 2 for value in volts) / count
        margin = 0.2 * (high - low)
        result["middle_fraction"] = sum(low + margin < value < high - margin for value in volts) / count
    with path.with_name("adc.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("time_s", "adc_code", "voltage_v"))
        writer.writerows((index / rate, code, voltage)
                         for index, (code, voltage) in enumerate(zip(codes, volts)))
    return result
