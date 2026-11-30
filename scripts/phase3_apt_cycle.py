"""Orchestrate the disks and serial proofs of the offline maintenance cycle."""

import hashlib
import json
import math
import os
import re
import subprocess

from boot_qualification_offline import CLOUD_INIT, GUEST_FAILURE, boot_command
from phase3_reboot_proof import APT_PREFIX, KERNEL_REBOOT, POWEROFF, SHA256, reboot_completed

DISK_SIZE = "14G"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def poweroff_proof(path, stage, transaction):
    """Return the encrypted dump digest after exactly one clean shutdown."""
    expected = re.compile(APT_PREFIX + stage + b" transaction=" + transaction + rb" dump=(" + SHA256 + rb")")
    records = []
    with path.open("rb") as serial:
        for raw in serial:
            line = CLOUD_INIT.sub(b"", raw.rstrip(b"\r\n"), count=1)
            if GUEST_FAILURE.match(line) or line.startswith((b"qemu-system-aarch64:", b"BOTNOTE_PHASE3_REBOOT_")):
                break
            if line.startswith(APT_PREFIX) or KERNEL_REBOOT.match(line):
                if not raw.endswith(b"\n") or len(records) == 2:
                    break
                records.append(line)
        else:
            if len(records) == 2 and POWEROFF.fullmatch(records[1]):
                match = expected.fullmatch(records[0])
                if match:
                    return match[1]
    raise ValueError(f"{stage.decode()} proof invalid")


def boot_stage(work, evidence, name, backing, media, bios, *, allow_reboot, timeout):
    disk = work / f"{name}.qcow2"
    serial = evidence / f"{name}.serial.log"
    subprocess.run(
        ["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", backing, disk, DISK_SIZE],
        check=True,
    )
    command = boot_command(disk, media, bios, allow_reboot=allow_reboot)
    with serial.open("xb") as output:
        try:
            subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                timeout=timeout, check=True,
            )
        finally:
            os.fsync(output.fileno())
    return disk, serial


def run_cycle(work, evidence, base, bios, media, transaction, *, stage_timeout):
    """Run the stages after separate admission of the reference and guest media."""
    if re.fullmatch(SHA256, transaction) is None:
        raise ValueError("invalid transaction digest")
    if not math.isfinite(stage_timeout) or stage_timeout <= 0:
        raise ValueError("stage timeout must be finite and positive")
    work, evidence, base, bios = (path.resolve(strict=True) for path in (work, evidence, base, bios))
    if not work.is_dir() or any(work.iterdir()):
        raise ValueError("cycle requires a fresh work directory")
    if work == evidence or not evidence.is_dir() or any(evidence.iterdir()):
        raise ValueError("cycle requires a separate, fresh evidence directory")
    seed, apply_media, return_media = (path.resolve(strict=True) for path in media)
    paths = (base, bios, seed, apply_media, return_media)
    if len(set(paths)) != len(paths) or any(not path.is_file() for path in paths):
        raise ValueError("cycle inputs must be distinct files")
    if any("," in str(path) for path in (work, *paths)):
        raise ValueError("cycle paths cannot contain commas")

    info = subprocess.check_output(["qemu-img", "info", "--backing-chain", "--output=json", base])
    chain = json.loads(info)
    if len(chain) != 1 or chain[0]["format"] != "qcow2":
        raise ValueError("reference must be a standalone QCOW2")
    reference = {path: digest(path) for path in paths}
    checkpoint, serial = boot_stage(
        work, evidence, "checkpoint", base, seed, bios, allow_reboot=False, timeout=stage_timeout,
    )
    dump = poweroff_proof(serial, b"CHECKPOINT", transaction)
    subprocess.run(["qemu-img", "check", "-q", checkpoint], check=True)
    checkpoint.chmod(0o400)
    reference[checkpoint] = digest(checkpoint)
    with (evidence / "checkpoint.sha256").open("x", encoding="utf-8") as manifest:
        for path, sha256 in reference.items():
            manifest.write(f"{sha256}  {path}\n")

    def verify_checkpoint():
        if any(digest(path) != expected for path, expected in reference.items()):
            raise ValueError("checkpoint, backing disk or firmware changed, or guest media changed")

    verify_checkpoint()
    try:
        _, serial = boot_stage(
            work, evidence, "apply", checkpoint, apply_media, bios, allow_reboot=True, timeout=stage_timeout,
        )
        if not reboot_completed(serial, transaction, require_apt=True):
            raise ValueError("two-boot proof invalid")
    finally:
        verify_checkpoint()
        _, serial = boot_stage(
            work, evidence, "return", checkpoint, return_media, bios, allow_reboot=False, timeout=stage_timeout,
        )
        if poweroff_proof(serial, b"RETURN", transaction) != dump:
            raise ValueError("return proof does not match the encrypted checkpoint dump")
        verify_checkpoint()
