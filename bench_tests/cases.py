"""Recorder bench cases and their acceptance limits."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    name: str
    waveform: str
    frequency_hz: float
    vpp: float = 2.0
    offset_v: float = 1.65


CASES = (
    Case("t3-sine-1khz", "sine", 1000),
    Case("t4-square-250hz", "square", 250),
)


def scope_checks(case, measurements):
    def near(metric, expected, tolerance):
        value = measurements[metric]
        return value is not None and abs(value - expected) <= tolerance

    return {
        "scope_frequency_within_1_percent": near(
            "frequency_hz", case.frequency_hz, 0.01 * case.frequency_hz),
        "scope_vpp_within_0_25_v": near("peak_to_peak_v", case.vpp, 0.25),
        "scope_average_within_0_15_v": near("average_v", case.offset_v, 0.15),
        "scope_minimum_above_0_2_v": (
            measurements["minimum_v"] is not None and measurements["minimum_v"] >= 0.2),
        "scope_maximum_below_3_1_v": (
            measurements["maximum_v"] is not None and measurements["maximum_v"] <= 3.1),
    }


def recorder_checks(case, recording, scope):
    checks = {
        "no_adc_rail_codes": recording["rail_samples"] == 0,
        "adc_frequency_within_1_percent_of_scope": (
            abs(recording["frequency_hz"] - scope["frequency_hz"])
            <= 0.01 * scope["frequency_hz"]),
        "adc_vpp_within_0_25_v_of_scope": (
            abs(recording["peak_to_peak_v"] - scope["peak_to_peak_v"]) <= 0.25),
        "adc_average_within_0_15_v_of_scope": (
            abs(recording["average_v"] - scope["average_v"]) <= 0.15),
    }
    if case.waveform == "sine":
        checks["sine_fit_r_squared_at_least_0_95"] = recording["sine_fit_r_squared"] >= 0.95
    else:
        checks["square_duty_within_5_percentage_points"] = (
            abs(recording["duty_fraction"] - 0.5) <= 0.05)
        checks["square_middle_band_at_most_10_percent"] = recording["middle_fraction"] <= 0.10
    return checks
