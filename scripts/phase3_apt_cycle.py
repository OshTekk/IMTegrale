"""Orchestrate the disks and serial proofs of the offline maintenance cycle."""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from boot_qualification_offline import GUEST_FAILURE, boot_command
from boot_release_0033 import MIN_FREE_BYTES
from phase3_reboot_proof import APT_PREFIX, KERNEL_REBOOT, POWEROFF, SHA256, reboot_completed, serial_line

DISK_SIZE = "14G"
BASE_DIGEST = "97a181ea6e74f7621cea6fa8db4fc5062e21ae4ea163e3ca978f3ea378a3cc0d"
FIRMWARE_DIGEST = "47765fe344818cbc464b1c14ae658fb4b854f5c2ceffa982411731eb4865594d"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def poweroff_proof(path, stage, transaction):
    """Return the encrypted dump digest after exactly one clean shutdown."""
    expected = re.compile(APT_PREFIX + stage + b" transaction=" + transaction + rb" dump=(" + SHA256 + rb")")
    records = []
    with path.open("rb") as serial:
        for raw in serial:
            line = serial_line(raw)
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


def boot_stage(work, evidence, name, backing, media, bios, *, allow_reboot, timeout, rtc=None):
    disk = work / f"{name}.qcow2"
    serial = evidence / f"{name}.serial.log"
    subprocess.run(
        ["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", backing, disk, DISK_SIZE],
        check=True,
    )
    command = boot_command(disk, media, bios, allow_reboot=allow_reboot)
    if rtc is not None:
        command.extend(["-rtc", f"base={rtc},clock=host"])
    with serial.open("xb") as output:
        try:
            subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                timeout=timeout, check=True,
            )
        finally:
            os.fsync(output.fileno())
    return disk, serial


def run_cycle(work, evidence, base, bios, media, transaction, *, stage_timeout, apply_rtc=None):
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
            rtc=apply_rtc,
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


def rehearsal_clock(now, valid_until, lead_seconds):
    paris = ZoneInfo("Europe/Paris")
    local = now.astimezone(paris)
    slot = datetime.combine(local.date(), time(4), paris)
    lead = timedelta(seconds=lead_seconds)
    if slot - lead <= local:
        slot += timedelta(days=1)
    if slot >= valid_until:
        raise ValueError("the next eligible guest slot exceeds the signed mirror validity")
    return (slot.astimezone(timezone.utc) - lead).strftime("%Y-%m-%dT%H:%M:%S")


def admit_mirror(mirror, manifest_sha256, transaction):
    if digest(mirror / "preuves-transaction.sha256") != manifest_sha256:
        raise ValueError("unexpected mirror manifest digest")
    if digest(mirror / "transaction.tsv") != transaction:
        raise ValueError("unexpected transaction digest")
    subprocess.run(["shasum", "-a", "256", "--status", "-c", "preuves-transaction.sha256"], cwd=mirror, check=True)
    subprocess.run([sys.executable, "-B", mirror / "verify-metadata.py"], check=True)
    for stem in ("transaction-candidates", "bootstrap"):
        verified = subprocess.check_output([
            sys.executable, "-B", mirror / "verify-archives.py", mirror / f"{stem}-uris.txt", "--offline",
        ])
        if verified != (mirror / f"{stem}-archives.tsv").read_bytes():
            raise ValueError("archive verification disagrees with the seal")
    expires, = [
        parsedate_to_datetime(line.removeprefix("Valid-Until: "))
        for line in (mirror / "bookworm-security.release").read_text().splitlines()
        if line.startswith("Valid-Until: ")
    ]
    return expires


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "bios", "mirror", "media", "evidence"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--mirror-manifest-sha256", required=True)
    parser.add_argument("--transaction-sha256", required=True)
    parser.add_argument("--media-manifest-sha256", required=True)
    parser.add_argument("--timeout", type=int, required=True)
    parser.add_argument("--rehearsal-lead-seconds", type=int, help="start the application boot this far ahead of 04:00 guest time")
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    if evidence.exists():
        parser.error("evidence directory must be new")
    if args.timeout <= 0 or (
        args.rehearsal_lead_seconds is not None
        and not 60 <= args.rehearsal_lead_seconds < args.timeout - 180
    ):
        parser.error("invalid stage timeout or 04:00 rehearsal lead")
    base, bios, mirror, media = (path.resolve(strict=True) for path in (args.base, args.bios, args.mirror, args.media))
    available = shutil.disk_usage(evidence.parent).free
    if available < MIN_FREE_BYTES:
        parser.error(f"insufficient host storage for QEMU overlays: {available} bytes free, need {MIN_FREE_BYTES}")
    if (digest(base), digest(bios)) != (BASE_DIGEST, FIRMWARE_DIGEST):
        parser.error("unexpected Debian reference or firmware digest")
    images = tuple(media / f"{name}.iso" for name in ("checkpoint", "apply", "return"))
    manifest = media / "media.sha256"
    expected_media = "".join(f"{digest(path)}  {path.name}\n" for path in images)
    if digest(manifest) != args.media_manifest_sha256 or manifest.read_text() != expected_media:
        parser.error("unexpected guest media manifest")
    expires = admit_mirror(mirror, args.mirror_manifest_sha256, args.transaction_sha256)
    rtc = None
    if args.rehearsal_lead_seconds is not None:
        rtc = rehearsal_clock(datetime.now(timezone.utc), expires, args.rehearsal_lead_seconds)
    evidence.mkdir(mode=0o700)
    try:
        with tempfile.TemporaryDirectory(prefix="apt-overlays.", dir=evidence.parent) as work:
            run_cycle(
                Path(work), evidence, base, bios, images, args.transaction_sha256.encode("ascii"),
                stage_timeout=args.timeout, apply_rtc=rtc,
            )
    finally:
        with (evidence / "cycle.sha256").open("x", encoding="ascii") as seal:
            for entry in sorted(evidence.iterdir()):
                if entry != evidence / "cycle.sha256":
                    seal.write(f"{digest(entry)}  {entry.name}\n")


if __name__ == "__main__":
    main()
