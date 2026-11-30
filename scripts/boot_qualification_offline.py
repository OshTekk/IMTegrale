"""Launch the isolated ARM64 qualification support under local supervision."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from supervise_qualification import positive_timeout, supervise

CLOCK = rb"\[\s*\d+\.\d+\] "
CLOUD_INIT = re.compile(CLOCK + rb"cloud-init\[\d+\]: ")
GUEST_SEQUENCE = tuple(
    re.compile(marker)
    for marker in (
        rb"BOTNOTE_ISOLATION_OK",
        rb"BOTNOTE_RUNTIME_OK revision=0029",
        rb"BOTNOTE_RUNTIME_OK revision=0032",
        rb"BOTNOTE_MIGRATION_OK revision=0032 (?:utc=\S+ )?seconds=\d+(?:\.\d+)?",
        rb"BOTNOTE_RESTORE_OK revision=0029 (?:utc=\S+ )?seconds=\d+(?:\.\d+)?",
        rb"BOTNOTE_S01_S09_GUEST_OK",
        rb"BOTNOTE_APPLICATION_CLEANUP_OK",
        rb"BOTNOTE_DATABASE_CLEANUP_OK",
        CLOCK + rb"reboot: Power down",
    )
)
GUEST_FAILURE = re.compile(rb"BOTNOTE_(?:PREPARATION_FAILED|ASSERT_FAIL)(?: |$)")


def guest_completed(path):
    completed = 0
    with path.open("rb") as output:
        for line in output:
            if not line.endswith(b"\n"):
                break
            line = CLOUD_INIT.sub(b"", line.rstrip(b"\r\n"), count=1)
            if GUEST_FAILURE.match(line):
                return False
            if completed < len(GUEST_SEQUENCE) and GUEST_SEQUENCE[completed].fullmatch(line):
                completed += 1
    return completed == len(GUEST_SEQUENCE)


def boot(base, seed, bios, memory_mib="4096", disk_write_error="enospc"):
    overlay = Path.cwd() / "guest.qcow2"
    subprocess.run(
        ["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", base, overlay], check=True
    )
    subprocess.run(["qemu-img", "resize", "-q", overlay, "14G"], check=True)
    command = boot_command(overlay, seed, bios, memory_mib, disk_write_error)
    os.execvp(command[0], command)


def boot_command(overlay, seed, bios, memory_mib="4096", disk_write_error="enospc", *, allow_reboot=False):
    command = [
        "qemu-system-aarch64",
        "-machine",
        "virt,accel=hvf",
        "-cpu",
        "host",
        "-smp",
        "4",
        "-m",
        memory_mib,
        "-bios",
        bios,
        "-drive",
        f"if=virtio,format=qcow2,file={overlay},werror={disk_write_error}",
        "-device",
        "virtio-scsi-pci",
        "-drive",
        f"if=none,format=raw,media=cdrom,id=seed,file={seed}",
        "-device",
        "scsi-cd,drive=seed",
        "-nic",
        "none",
        "-display",
        "none",
        "-serial",
        "stdio",
        "-monitor",
        "none",
    ]
    if not allow_reboot:
        command.append("-no-reboot")
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=Path)
    parser.add_argument("--bios", required=True, type=Path)
    parser.add_argument("--timeout", required=True, type=positive_timeout)
    options = parser.parse_args()
    inputs = [str(path.resolve(strict=True)) for path in (options.base, options.seed, options.bios)]
    if "," in inputs[1] or "," in str(options.evidence.resolve()):
        parser.error("the seed and evidence paths must be free of commas for QEMU drive options")
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "--boot", *inputs]
    return supervise(options.evidence, command, options.timeout, guest_completed)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--boot"]:
        boot(*sys.argv[2:])
    else:
        raise SystemExit(main())
