"""Serial and USB VISA adapters for the bench instruments."""

import csv
import math
import re
from struct import iter_unpack
from time import monotonic, sleep


def read_ieee_block(raw):
    if not re.match(rb"#[1-9]", raw):
        raise ValueError("Missing Rigol IEEE 488.2 block header")
    header_end = 2 + int(raw[1:2])
    length = raw[2:header_end]
    if len(raw) < header_end or not length.isdigit():
        raise ValueError("Invalid Rigol block length")
    end = header_end + int(length)
    if len(raw) < end or raw[end:] not in (b"", b"\n", b"\r\n"):
        raise ValueError("Truncated Rigol block or unexpected trailing bytes")
    return raw[header_end:end]


class Rigol:
    MEASUREMENTS = {
        "frequency_hz": "FREQ", "peak_to_peak_v": "VPP", "average_v": "VAVG",
        "minimum_v": "VMIN", "maximum_v": "VMAX",
    }

    def __init__(self, instrument):
        self.io = instrument
        self.io.timeout = 10000
        self.io.write_termination = "\n"
        self.io.read_termination = "\n"
        self.identity = self.query("*IDN?")
        if "DHO802" not in self.identity.upper().split(","):
            raise RuntimeError(f"Expected a Rigol DHO802, found {self.identity}")

    def query(self, command):
        return self.io.query(command).strip()

    def binary(self, command):
        # A linefeed can be present anywhere in the binary payload.
        self.io.read_termination = None
        try:
            self.io.write(command)
            return read_ieee_block(self.io.read_raw())
        finally:
            self.io.read_termination = "\n"

    def screenshot(self, path):
        png = self.binary(":DISP:DATA? PNG")
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or not png.endswith(b"IEND\xaeB\x60\x82"):
            raise ValueError("Rigol did not return a complete PNG")
        path.write_bytes(png)

    def configure(self, case, probe_factor=1):
        for command in (
            ":STOP", ":CHAN1:DISP ON", ":CHAN2:DISP OFF", ":CHAN1:COUP DC",
            f":CHAN1:PROB {probe_factor}", ":CHAN1:SCAL 0.5", f":CHAN1:OFFS {-case.offset_v}",
            ":TIM:MODE MAIN", f":TIM:MAIN:SCAL {0.5 / case.frequency_hz:.9g}",
            ":TIM:MAIN:OFFS 0", ":ACQ:TYPE NORM", ":TRIG:MODE EDGE",
            ":TRIG:EDGE:SOUR CHAN1", ":TRIG:EDGE:SLOP POS",
            f":TRIG:EDGE:LEV {case.offset_v}", ":MEAS:CLE",
            ":MEAS:ITEM FREQ,CHAN1", ":MEAS:ITEM VPP,CHAN1", ":MEAS:ITEM VAVG,CHAN1",
            ":MEAS:ITEM VMIN,CHAN1", ":MEAS:ITEM VMAX,CHAN1",
        ):
            self.io.write(command)
        actual_factor = float(self.query(":CHAN1:PROB?"))
        if actual_factor != probe_factor:
            raise RuntimeError(f"Rigol CH1 attenuation: expected {probe_factor}×, got {actual_factor:g}×")

    def capture(self):
        self.io.write(":SING")
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if self.query(":TRIG:STAT?") == "STOP":
                return
            sleep(0.1)
        self.io.write(":STOP")
        raise TimeoutError("Rigol did not trigger on CH1")

    def save_capture(self, directory):
        self.screenshot(directory / "scope.png")
        measurements = {}
        for metric, name in self.MEASUREMENTS.items():
            value = float(self.query(f":MEAS:ITEM? {name},CHAN1"))
            measurements[metric] = value if math.isfinite(value) and abs(value) < 1e10 else None

        settings = {command: self.query(command) for command in (
            ":CHAN1:COUP?", ":CHAN1:SCAL?", ":CHAN1:OFFS?", ":CHAN1:PROB?",
            ":TIM:MAIN:SCAL?", ":TRIG:STAT?", ":TRIG:EDGE:LEV?", ":ACQ:SRAT?",
        )}
        for command in (":WAV:SOUR CHAN1", ":WAV:MODE NORM", ":WAV:FORM WORD",
                        ":WAV:STAR 1", ":WAV:STOP 1000"):
            self.io.write(command)
        preamble = self.query(":WAV:PRE?")
        waveform = self.binary(":WAV:DATA?")
        (directory / "scope-ch1-word.bin").write_bytes(waveform)
        fields = preamble.split(",")
        if (len(fields) != 10 or fields[:2] != ["1", "0"]
                or len(waveform) != 2 * int(fields[2]) or not waveform):
            raise ValueError(f"Scope WORD data does not match preamble: {preamble}")
        xinc, xorigin, xref, yinc, yorigin, yref = map(float, fields[4:])
        if not all(map(math.isfinite, (xinc, xorigin, xref, yinc, yorigin, yref))) or min(xinc, yinc) <= 0:
            raise ValueError(f"Invalid scope calibration in preamble: {preamble}")
        with (directory / "scope-ch1.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(("time_s", "word_code", "voltage_v"))
            for index, (code,) in enumerate(iter_unpack("<H", waveform)):
                writer.writerow((xorigin + (index - xref) * xinc, code, (code - yorigin - yref) * yinc))
        clipped = any(code in (0, 65535) for (code,) in iter_unpack("<H", waveform))
        return {"measurements": measurements, "settings": settings, "preamble": preamble,
                "waveform_clipped": clipped}


class JDS6600:
    WAVEFORMS = {"sine": 0, "square": 1}

    def __init__(self, serial_port):
        self.port = serial_port
        self.port.reset_input_buffer()

    def exchange(self, command):
        message = f":{command}.\r\n".encode("ascii")
        if self.port.write(message) != len(message):
            raise IOError(f"Incomplete JDS6600 command: {command}")
        response = self.port.read_until(b"\n", 128)
        if not response.endswith(b"\n"):
            raise TimeoutError(f"No complete JDS6600 reply to {command}: {response!r}")
        return response.decode("ascii").strip()

    def read(self, register):
        response = self.exchange(f"r{register:02}=0")
        match = re.fullmatch(rf":r{register:02}=(-?\d+(?:,-?\d+)*)\.", response)
        if not match:
            raise ValueError(f"Unexpected JDS6600 response: {response!r}")
        return tuple(int(value) for value in match[1].split(","))

    def write(self, register, values):
        payload = ",".join(map(str, values))
        reply = self.exchange(f"w{register:02}={payload}")
        if reply.lower().strip(":.") != "ok":
            raise ValueError(f"JDS6600 rejected register {register}: {reply!r}")
        actual = self.read(register)
        if actual != values:
            raise ValueError(f"JDS6600 register {register}: expected {values}, got {actual}")

    def output(self, enabled):
        self.write(20, (int(enabled), 0))

    def channel_status(self):
        outputs = self.read(20)
        if len(outputs) != 2 or any(value not in (0, 1) for value in outputs):
            raise ValueError(f"Unexpected JDS6600 output state: {outputs}")
        waveforms = {
            0: "Sine", 1: "Square", 2: "Pulse", 3: "Triangle", 4: "Partial sine",
            5: "CMOS", 6: "DC", 7: "Half wave", 8: "Full wave",
        }
        units = ("Hz", "kHz", "MHz", "mHz", "µHz")
        channels = []
        for index, enabled in enumerate(outputs):
            waveform, = self.read(21 + index)
            frequency, unit = self.read(23 + index)
            amplitude, = self.read(25 + index)
            offset, = self.read(27 + index)
            channels.append({
                "output": "On" if enabled else "Off",
                "waveform": waveforms.get(waveform, f"Waveform {waveform}"),
                "frequency": (f"{frequency / 100:,.2f} {units[unit]}"
                              if 0 <= unit < len(units) else f"Raw: {frequency}, unit {unit}"),
                "amplitude": f"{amplitude / 1000:.3f} Vpp",
                "offset": f"{(offset - 1000) / 100:+.2f} V",
            })
        return channels

    def configure(self, case):
        self.output(False)
        settings = {
            21: (self.WAVEFORMS[case.waveform],),
            23: (round(case.frequency_hz * 100), 0),
            25: (round(case.vpp * 1000),),
            27: (round(case.offset_v * 100) + 1000,),
        }
        if case.waveform == "square":
            settings[29] = (500,)  # 50% duty cycle
        for register, values in settings.items():
            self.write(register, values)
        return settings
