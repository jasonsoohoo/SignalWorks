"""Build and deploy the actual recorder firmware with bench UART enabled."""

from hashlib import sha256
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "firmware" / "SignalWorks"


def run_tool(command, log_path, *, cwd=ROOT):
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"{subprocess.list2cmdline(command)}\n")
        log.flush()
        try:
            subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError(f"{command[0]} failed; see {log_path}: {error}") from error


def build(gcc, elf, *, bench_uart=True):
    hal = Path("Drivers/STM32F3xx_HAL_Driver")
    cmsis = Path("Drivers/CMSIS")
    includes = [
        Path("Core/Inc"), hal / "Inc", hal / "Inc/Legacy",
        cmsis / "Include", cmsis / "Device/ST/STM32F3xx/Include",
    ]
    sources = sorted((PROJECT / "Core/Src").glob("*.c"))
    sources += sorted((PROJECT / hal / "Src").glob("*.c"))
    sources.append(PROJECT / "Core/Startup/startup_stm32f303k8tx.s")
    flags = ["-DSIGNALWORKS_BENCH_UART=1"] if bench_uart else []
    run_tool([
        gcc, "-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard",
        "-std=gnu11", "-Og", "-g3", "-Wall", "-ffunction-sections", "-fdata-sections",
        "-DUSE_HAL_DRIVER", "-DSTM32F303x8", *flags,
        *(f"-I{path.as_posix()}" for path in includes),
        *(source.relative_to(PROJECT).as_posix() for source in sources),
        "-TSTM32F303K8TX_FLASH.ld", "--specs=nano.specs", "--specs=nosys.specs",
        "-Wl,--gc-sections", "-o", str(elf),
    ], elf.parent / "build.log", cwd=PROJECT)


def deploy(output, programmer, gcc, existing_elf, stlink_serial):
    elf = output / "SignalWorks.elf"
    if existing_elf:
        shutil.copyfile(existing_elf, elf)
    else:
        build(gcc, elf)

    connection = ["port=SWD"]
    if stlink_serial:
        connection.append(f"sn={stlink_serial}")
    run_tool([programmer, "-c", *connection, "-w", str(elf), "-v", "-rst"],
             output / "deploy.log")
    return {"elf": elf.name, "sha256": sha256(elf.read_bytes()).hexdigest(),
            "built_from_checkout": existing_elf is None, "stlink_serial": stlink_serial}
