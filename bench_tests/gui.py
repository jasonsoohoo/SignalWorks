"""Desktop control panel for the SignalWorks bench suite."""

import argparse
from contextlib import ExitStack
from datetime import datetime
import os
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk

from .__main__ import open_scope, open_serial, run
from .cases import CASES
from .instruments import JDS6600


SCOPE_SETUP = (
    "Keep the recorder ADC disconnected. With the generator outputs off, connect generator "
    "CH1 to Rigol CH1 (high impedance). Leave generator CH2 unused. "
    "Put the generator in normal waveform mode, not sweep or burst."
)
RECORDER_SETUP = (
    "After a passing scope-only check, turn both outputs off before wiring. Leave the Rigol "
    "connected and add the recorder ADC input and shared ground to that same signal node. "
    "Connect the NUCLEO over USB and leave ARM/START and RESET untouched during the test."
)


def select_device(candidates, override, label):
    if override:
        return override
    if len(candidates) != 1:
        detail = "not detected" if not candidates else f"multiple matches: {', '.join(candidates)}"
        raise RuntimeError(f"{label} {detail}; reconnect USB or specify the device when launching.")
    return candidates[0]


def check_connections(args):
    result = {}
    try:
        from serial.tools.list_ports import comports

        ports = sorted(comports())
        result["recorder_ports"] = [port.device for port in ports if port.vid == 0x0483]
        matches = [port.device for port in ports if port.vid == 0x1A86
                   and port.pid in (0x7523, 0x5523)]
        port = select_device(matches, args.generator_port, "JDS6600 serial port")
        with ExitStack() as stack:
            generator = JDS6600(open_serial(stack, port, 115200))
            model, = generator.read(0)
            generator.output(False)
            channels = generator.channel_status()
        result["generator"] = (port, model, channels)
    except Exception as error:
        result["generator_error"] = str(error)
    try:
        import pyvisa

        with ExitStack() as stack:
            resource = args.scope
            if not resource:
                manager = pyvisa.ResourceManager(args.visa_backend)
                stack.callback(manager.close)
                matches = []
                for name in manager.list_resources("USB?*::INSTR"):
                    _, vendor, product, *_ = name.split("::")
                    if int(vendor, 0) == 0x1AB1 and int(product, 0) == 0x044D:
                        matches.append(name)
                resource = select_device(matches, None, "Rigol DHO802")
                # Close discovery before opening a separate VISA resource manager.
            scope_args = argparse.Namespace(scope=resource, visa_backend=args.visa_backend)
        with ExitStack() as stack:
            scope = open_scope(stack, scope_args)
            result["scope"] = (resource, scope.identity, scope.query(":TRIG:STAT?"))
    except Exception as error:
        result["scope_error"] = str(error)
    return result


class BenchWindow:
    def __init__(self, root, args):
        self.root = root
        self.args = args
        self.events = Queue()
        self.busy = False
        self.connections = {}
        self.evidence = None
        self.mode = tk.StringVar(value="Scope only")
        self.case = tk.StringVar(value="Both test cases")
        self.probe = tk.StringVar(value=f"{args.probe_factor}×")
        self.recorder_port = tk.StringVar(value=args.recorder_port or "")
        self.wired = tk.BooleanVar(value=False)
        self.instructions = tk.StringVar()
        self.phase = tk.StringVar(value="Waiting for instrument check")
        self.generator_state = tk.StringVar(value="Not checked")
        self.scope_state = tk.StringVar(value="Not checked")
        self.read_at = tk.StringVar()
        self.output_notice = tk.StringVar()

        root.title("SignalWorks · Bench")
        root.minsize(710, 650)
        root.geometry("780x700")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.make_layout()
        for variable in (self.mode, self.probe, self.recorder_port, self.wired):
            variable.trace_add("write", self.update_controls)
        self.update_controls()
        root.after(100, self.handle_events)
        root.after_idle(self.refresh)

    def make_layout(self):
        style = ttk.Style()
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Phase.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Notice.TLabel", foreground="#965000")
        style.configure("Treeview", rowheight=25)
        panel = ttk.Frame(self.root, padding=(18, 14))
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(4, weight=1)

        header = ttk.Frame(panel)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(header, text="SignalWorks bench", style="Title.TLabel").pack(side="left")
        self.refresh_button = ttk.Button(header, text="Check connections & turn outputs off",
                                         command=self.refresh)
        self.refresh_button.pack(side="right")

        hardware = ttk.LabelFrame(panel, text="USB instruments", padding=10)
        hardware.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        for name, value in (("Generator", self.generator_state), ("Oscilloscope", self.scope_state)):
            line = ttk.Frame(hardware)
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=name, width=14).pack(side="left", anchor="n")
            ttk.Label(line, textvariable=value, wraplength=540).pack(side="left", fill="x", expand=True)
        self.channels = ttk.Treeview(
            hardware, columns=("output", "waveform", "frequency", "amplitude", "offset"),
            height=2, selectmode="none",
        )
        self.channels.heading("#0", text="Channel")
        self.channels.column("#0", width=74, stretch=False)
        for column, width in zip(self.channels["columns"], (56, 105, 122, 100, 85)):
            self.channels.heading(column, text=column.title())
            self.channels.column(column, width=width, anchor="w")
        for name in ("CH1", "CH2"):
            self.channels.insert("", "end", iid=name, text=name, values=("—",) * 5)
        self.channels.pack(fill="x", pady=(7, 2))
        ttk.Label(hardware, textvariable=self.read_at).pack(anchor="w")
        ttk.Label(hardware, textvariable=self.output_notice, style="Notice.TLabel",
                  wraplength=650).pack(anchor="w")

        workflow = ttk.LabelFrame(panel, text="Test setup", padding=10)
        workflow.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        options = ttk.Frame(workflow)
        options.pack(fill="x")
        self.mode_box = ttk.Combobox(options, textvariable=self.mode, state="readonly", width=16,
                                     values=("Scope only", "Full recorder test"))
        self.mode_box.pack(side="left")
        self.mode_box.bind("<<ComboboxSelected>>", self.change_mode)
        self.case_box = ttk.Combobox(options, textvariable=self.case, state="readonly", width=20,
                                     values=("Both test cases", *(case.name for case in CASES)))
        self.case_box.pack(side="left", padx=6)
        ttk.Label(options, text="CH1 probe").pack(side="left", padx=(7, 4))
        self.probe_box = ttk.Combobox(options, textvariable=self.probe, state="readonly",
                                      width=4, values=("1×", "10×"))
        self.probe_box.pack(side="left")
        self.probe_box.bind("<<ComboboxSelected>>", self.change_mode)
        ttk.Label(options, text="ST-LINK COM port").pack(side="left", padx=(7, 4))
        self.port_box = ttk.Combobox(options, textvariable=self.recorder_port, width=10)
        self.port_box.pack(side="left")
        ttk.Label(workflow, textvariable=self.instructions, wraplength=650,
                  justify="left").pack(anchor="w", pady=(9, 5))
        self.confirm = ttk.Checkbutton(workflow, text="Wiring and front-panel setup are ready",
                                       variable=self.wired)
        self.confirm.pack(anchor="w")

        actions = ttk.Frame(panel)
        actions.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.run_button = ttk.Button(actions, text="Run selected tests", command=self.start_run)
        self.run_button.pack(side="left")
        self.open_button = ttk.Button(actions, text="Open evidence folder", command=self.open_evidence)
        self.open_button.pack(side="right")
        ttk.Label(actions, textvariable=self.phase, style="Phase.TLabel",
                  wraplength=320).pack(side="left", padx=10)

        journal = ttk.Frame(panel)
        journal.grid(row=4, column=0, sticky="nsew")
        journal.rowconfigure(0, weight=1)
        journal.columnconfigure(0, weight=1)
        self.log = tk.Text(journal, height=6, wrap="word", state="disabled",
                           font=("Consolas", 10), padx=8, pady=5)
        self.log.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(journal, command=self.log.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=scroll.set)

    def change_mode(self, _event):
        self.wired.set(False)

    def update_controls(self, *_):
        scope_only = self.mode.get() == "Scope only"
        setup = SCOPE_SETUP if scope_only else RECORDER_SETUP
        setup += f" Match the physical CH1 probe switch to {self.probe.get()}."
        if not scope_only and not self.args.programmer:
            setup += " This run expects bench UART firmware to be flashed already."
        self.instructions.set(setup)
        generator, scope = self.connections.get("generator"), self.connections.get("scope")
        recorder_port = self.recorder_port.get().strip().upper()
        valid_port = scope_only or (recorder_port and generator and recorder_port != generator[0].upper())
        ready = generator and scope and valid_port and self.wired.get()
        self.run_button.state(["!disabled"] if ready and not self.busy else ["disabled"])
        self.refresh_button.state(["disabled"] if self.busy else ["!disabled"])
        self.open_button.state(["!disabled"] if self.evidence else ["disabled"])
        state = "disabled" if self.busy else "readonly"
        self.mode_box.configure(state=state)
        self.case_box.configure(state=state)
        self.probe_box.configure(state=state)
        self.port_box.configure(state="disabled" if scope_only or self.busy else "normal")
        self.confirm.state(["disabled"] if self.busy else ["!disabled"])

    def append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def work(self, event, action):
        self.busy = True
        self.update_controls()

        def execute():
            try:
                self.events.put((event, action()))
            except Exception as error:
                self.events.put(("error", str(error)))

        Thread(target=execute, daemon=True).start()

    def refresh(self):
        self.phase.set("Checking USB and disabling outputs")
        self.work("connections", lambda: check_connections(self.args))

    def display_connections(self, result):
        self.connections = result
        for name in ("CH1", "CH2"):
            self.channels.item(name, values=("—",) * 5)
        if "generator" in result:
            port, model, channels = result["generator"]
            self.generator_state.set(f"Connected · JDS6600-{model}M · {port}")
            for index, channel in enumerate(channels, 1):
                values = tuple(channel[key] for key in self.channels["columns"])
                self.channels.item(f"CH{index}", values=values)
            active = [f"CH{index}" for index, channel in enumerate(channels, 1)
                      if channel["output"] == "On"]
            self.output_notice.set(f"{' and '.join(active)} on. Turn both outputs off before changing wiring."
                                   if active else "")
        else:
            self.generator_state.set(f"Not ready · {result['generator_error']}")
            self.output_notice.set("")
        if "scope" in result:
            _, identity, trigger = result["scope"]
            model, serial, version = identity.split(",")[1:4]
            self.scope_state.set(f"Connected · {model} · {serial} · FW {version} · {trigger}")
        else:
            self.scope_state.set(f"Not ready · {result['scope_error']}")
        ports = result.get("recorder_ports", [])
        self.port_box.configure(values=ports)
        if len(ports) == 1 and not self.recorder_port.get():
            self.recorder_port.set(ports[0])
        self.read_at.set(f"Last read: {datetime.now():%H:%M:%S}   •   ST-LINK COM: {', '.join(ports) or 'not detected'}")
        self.phase.set("Ready for wiring check" if "scope" in result and "generator" in result
                       else "Check the USB connections")

    def start_run(self):
        scope_only = self.mode.get() == "Scope only"
        case = self.case.get()
        options = argparse.Namespace(**vars(self.args))
        options.scope = self.connections["scope"][0]
        options.generator_port = self.connections["generator"][0]
        options.recorder_port = None if scope_only else self.recorder_port.get().strip()
        options.scope_only = scope_only
        options.probe_factor = int(self.probe.get()[:-1])
        options.case = None if case == "Both test cases" else [case]
        if scope_only:
            options.programmer = None
        self.wired.set(False)
        self.evidence = None
        self.read_at.set("Live readback paused during test")
        self.output_notice.set("")
        for name in ("CH1", "CH2"):
            self.channels.item(name, values=("—",) * 5)
        self.phase.set("Starting test run")

        def progress(message):
            self.events.put(("progress", message))

        def execute_run():
            code, evidence = run(options, progress=progress, log_error=progress)
            progress("Verifying idle output states")
            return code, evidence, check_connections(options)

        self.work("finished", execute_run)

    def handle_events(self):
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "progress":
                    self.phase.set(value if len(value) <= 72 else "Running tests — see log")
                    self.append(value)
                    continue
                self.busy = False
                if event == "connections":
                    self.display_connections(value)
                elif event == "finished":
                    code, self.evidence, connections = value
                    self.display_connections(connections)
                    self.phase.set("Test run passed" if code == 0 else "Test run failed")
                    self.append(f"{self.phase.get()} — {self.evidence}")
                else:
                    self.phase.set("Operation failed")
                    self.append(value)
                self.update_controls()
        except Empty:
            pass
        self.root.after(100, self.handle_events)

    def open_evidence(self):
        try:
            os.startfile(str(self.evidence))
        except (AttributeError, OSError):
            self.append(str(self.evidence))

    def close(self):
        if self.busy:
            self.append("Wait for the active operation to finish before closing.")
        else:
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", help="override automatic Rigol VISA discovery")
    parser.add_argument("--generator-port", help="override automatic JDS6600 COM discovery")
    parser.add_argument("--recorder-port", help="initial ST-LINK COM port")
    parser.add_argument("--visa-backend", default="")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "runs")
    parser.add_argument("--adc-reference", type=float, default=3.3)
    parser.add_argument("--probe-factor", type=int, choices=(1, 10), default=10,
                        help="initial CH1 probe selection (default: 10)")
    parser.add_argument("--programmer")
    parser.add_argument("--gcc")
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--stlink-serial")
    args = parser.parse_args()
    if args.programmer:
        if bool(args.gcc) == bool(args.elf):
            parser.error("--programmer requires exactly one of --gcc and --elf")
    elif any((args.gcc, args.elf, args.stlink_serial)):
        parser.error("Deployment options require --programmer")
    if not 0 < args.adc_reference <= 3.6:
        parser.error("--adc-reference must be a positive voltage no greater than 3.6 V")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        parser.exit(1, f"Could not start the GUI. Use a Python installation with working Tcl/Tk.\n{error}\n")
    BenchWindow(root, args)
    root.mainloop()


if __name__ == "__main__":
    main()
