"""Run the SignalWorks hardware-in-the-loop bench suite."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

from .cases import CASES, recorder_checks, scope_checks
from .firmware import ROOT, build, deploy
from .instruments import JDS6600, Rigol
from .recorder import Recorder, analyze


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def now():
    return datetime.now(timezone.utc)


def git(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, check=True,
                            capture_output=True, text=True, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.strip()


def open_scope(stack, args):
    import pyvisa

    manager = pyvisa.ResourceManager(args.visa_backend)
    stack.callback(manager.close)
    resource = manager.open_resource(args.scope)
    stack.callback(resource.close)
    return Rigol(resource)


def open_serial(stack, port, baud):
    import serial

    return stack.enter_context(serial.Serial(port, baud, timeout=0.4, write_timeout=2))


def probe(args):
    with ExitStack() as stack:
        if not args.scope and not args.generator_port:
            import pyvisa
            from serial.tools.list_ports import comports

            for port in sorted(comports()):
                print(f"{port.device}: {port.description} ({port.hwid})")
            manager = pyvisa.ResourceManager(args.visa_backend)
            stack.callback(manager.close)
            print("VISA:", *manager.list_resources())
        if args.scope:
            scope = open_scope(stack, args)
            print(scope.identity)
            if args.screenshot:
                if args.screenshot.exists():
                    raise FileExistsError(args.screenshot)
                scope.screenshot(args.screenshot)
                print(f"Saved {args.screenshot}")
        if args.generator_port:
            generator = JDS6600(open_serial(stack, args.generator_port, 115200))
            print("JDS6600 registers:", {reg: generator.read(reg) for reg in (0, 20, 21, 23, 25, 27)})
    return 0


def run_case(case, directory, scope, generator, recorder, adc_reference, previous_hash,
             progress=print, *, probe_factor=1):
    directory.mkdir()
    result = {"case": asdict(case), "started_utc": now().isoformat(), "checks": {}}
    if recorder:
        recorder.states.clear()
    try:
        progress("Configuring generator and scope")
        generator_settings = generator.configure(case)
        save_json(directory / "generator.json", generator_settings)
        scope.configure(case, probe_factor)
        generator.output(True)
        sleep(0.25)
        progress("Capturing Rigol CH1 trace and screenshot")
        scope.capture()
        result["scope_captured_utc"] = now().isoformat()
        scope_data = scope.save_capture(directory)
        save_json(directory / "scope.json", scope_data)
        measurements = scope_data["measurements"]
        result["scope"] = measurements
        result["checks"].update(scope_checks(case, measurements))
        result["checks"]["scope_waveform_not_clipped"] = not scope_data["waveform_clipped"]
        if scope_data["waveform_clipped"]:
            result["scope_note"] = ("Rigol trace clipped. Check CH1 probe attenuation: "
                                    "match the physical probe switch, or select 1× for direct BNC.")
            progress(result["scope_note"])
        if recorder and all(result["checks"].values()):
            progress("Preparing recorder flash — no button press needed")
            recorder.arm()
            result["adc_start_command_utc"] = now().isoformat()
            recorder.start()
            progress("Recording, finalizing and exporting over UART")
            frame = directory / "uart-frame.bin"
            recorder.export(frame)
            recording = analyze(frame, case.waveform, adc_reference)
            result["recording"] = recording
            result["checks"].update(recorder_checks(case, recording, measurements))
            if previous_hash is not None:
                result["checks"]["fresh_capture_not_identical_to_previous"] = (
                    recording["sha256"] != previous_hash)
        elif recorder:
            result["recording_skipped"] = "Scope stimulus did not meet acceptance limits"
    except (Exception, KeyboardInterrupt) as error:
        result["error"] = str(error) or type(error).__name__
    finally:
        try:
            progress("Turning off generator outputs")
            generator.output(False)
        except Exception as error:
            result["cleanup_error"] = f"Could not verify generator outputs OFF: {error}"
        if recorder:
            result["recorder_states"] = recorder.states.copy()
        result["finished_utc"] = now().isoformat()
        result["passed"] = (
            "error" not in result and "cleanup_error" not in result
            and bool(result["checks"]) and all(result["checks"].values())
        )
        save_json(directory / "result.json", result)
    return result


def run(args, progress=print, log_error=None):
    if log_error is None:
        def log_error(message):
            print(message, file=sys.stderr)

    start = now()
    directory = (args.output / start.strftime("%Y%m%dT%H%M%S.%fZ")).resolve()
    directory.mkdir(parents=True)
    progress(f"Run evidence: {directory}")
    selected = [case for case in CASES if not args.case or case.name in args.case]
    summary = {"started_utc": start.isoformat(), "mode": "scope-only" if args.scope_only else "recorder",
               "cases": [], "planned_cases": [case.name for case in selected],
               "scope_probe_factor": args.probe_factor,
               "rigol_resource": args.scope, "generator_port": args.generator_port,
               "recorder_port": args.recorder_port}
    try:
        try:
            summary["git_commit"] = git("rev-parse", "HEAD")
            summary["git_tracked_changes"] = bool(git("status", "--porcelain", "--untracked-files=no"))
        except (OSError, subprocess.SubprocessError) as error:
            summary["git_metadata_warning"] = str(error)
            progress(f"Git metadata unavailable: {error}")
        with ExitStack() as stack:
            progress("Checking the generator and turning both outputs off")
            generator = JDS6600(open_serial(stack, args.generator_port, 115200))
            summary["generator_model_register"] = generator.read(0)
            generator.output(False)
            progress("Checking scope communication")
            scope = open_scope(stack, args)
            summary["rigol_identity"] = scope.identity
            recorder = None
            if not args.scope_only:
                if args.programmer:
                    progress("Building or loading firmware, then flashing and verifying over ST-LINK")
                    summary["deployment"] = deploy(directory, args.programmer, args.gcc,
                                                   args.elf, args.stlink_serial)
                else:
                    summary["deployment"] = "preflashed (image not verified)"
                recorder = Recorder(open_serial(stack, args.recorder_port, 38400))
                recorder.wait_for("IC", 5)
            previous_hash = None
            for case in selected:
                progress(f"Running {case.name}")
                result = run_case(case, directory / case.name, scope, generator,
                                  recorder, args.adc_reference, previous_hash, progress,
                                  probe_factor=args.probe_factor)
                summary["cases"].append(result)
                previous_hash = result.get("recording", {}).get("sha256", previous_hash)
                progress(f"{case.name}: {'PASS' if result['passed'] else 'FAIL'}")
                for name, passed in result["checks"].items():
                    if not passed:
                        progress(f"  Failed: {name}")
                if "error" in result or "cleanup_error" in result:
                    for key in ("error", "cleanup_error"):
                        if key in result:
                            log_error(result[key])
                    break
    except (Exception, KeyboardInterrupt) as error:
        summary["error"] = str(error) or type(error).__name__
        log_error(summary["error"])
    finally:
        summary["finished_utc"] = now().isoformat()
        summary["passed"] = ("error" not in summary and len(summary["cases"]) == len(selected)
                             and all(result["passed"] for result in summary["cases"]))
        save_json(directory / "summary.json", summary)
    return (0 if summary["passed"] else 1), directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    probe_parser = commands.add_parser("probe", help="list devices, read identity or save current screen")
    run_parser = commands.add_parser("run", help="run bench cases and save evidence")
    for command in (probe_parser, run_parser):
        command.add_argument("--scope", required=command is run_parser, help="Rigol USB VISA resource")
        command.add_argument("--generator-port", required=command is run_parser)
        command.add_argument("--visa-backend", default="", help="PyVISA backend; default is installed VISA")
    probe_parser.add_argument("--screenshot", type=Path)
    run_parser.add_argument("--recorder-port")
    run_parser.add_argument("--scope-only", action="store_true", help="commission generator and scope without ADC")
    run_parser.add_argument("--case", action="append", choices=[case.name for case in CASES])
    run_parser.add_argument("--output", type=Path, default=Path(__file__).parent / "runs")
    run_parser.add_argument("--adc-reference", type=float, default=3.3)
    run_parser.add_argument("--probe-factor", type=int, choices=(1, 10), default=1,
                            help="match the CH1 probe switch (default: 1 for direct BNC)")
    run_parser.add_argument("--programmer", help="STM32_Programmer_CLI executable")
    run_parser.add_argument("--gcc", help="arm-none-eabi-gcc executable")
    run_parser.add_argument("--elf", type=Path, help="flash an existing bench UART ELF instead of building")
    run_parser.add_argument("--stlink-serial", help="select a specific probe if multiple are connected")

    build_parser = commands.add_parser("build", help="build the bench UART ELF without hardware")
    build_parser.add_argument("--gcc", required=True)
    build_parser.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    try:
        if args.command == "build":
            output = args.output.resolve()
            output.mkdir(parents=True)
            build(args.gcc, output / "SignalWorks.elf")
            print(output / "SignalWorks.elf")
            return 0
        if args.command == "probe":
            if args.screenshot and not args.scope:
                parser.error("--screenshot requires --scope")
            return probe(args)
        if args.scope_only:
            if any((args.recorder_port, args.programmer, args.elf, args.gcc, args.stlink_serial)):
                parser.error("--scope-only cannot be combined with recorder or deployment options")
        elif not args.recorder_port or args.recorder_port.upper() == args.generator_port.upper():
            parser.error("Provide a --recorder-port different from --generator-port")
        if args.programmer:
            if bool(args.gcc) == bool(args.elf):
                parser.error("--programmer requires exactly one of --gcc and --elf")
        elif any((args.elf, args.gcc, args.stlink_serial)):
            parser.error("Deployment options require --programmer")
        if not 0 < args.adc_reference <= 3.6:
            parser.error("--adc-reference must be a positive voltage no greater than 3.6 V")
        exit_code, _ = run(args, progress=lambda message: print(message, flush=True))
        return exit_code
    except Exception as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
