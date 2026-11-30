"""Validate the Phase 3 reboot evidence in one supervised serial stream."""

import argparse
import re
from pathlib import Path

from boot_qualification_offline import CLOCK, CLOUD_INIT, GUEST_FAILURE

PREFIX = b"BOTNOTE_PHASE3_REBOOT_"
BOOT_ID = rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
ZERO_ID = b"00000000-0000-0000-0000-000000000000"
SHA256 = rb"[0-9a-f]{64}"
KERNEL_REBOOT = re.compile(CLOCK + rb"reboot: ")
RESTART = re.compile(CLOCK + rb"reboot: Restarting system")
POWEROFF = re.compile(CLOCK + rb"reboot: Power down")
BOOT = re.compile(PREFIX + rb"BOOT id=(" + BOOT_ID + rb")")
RESUME = re.compile(
    PREFIX + rb"RESUME id=(" + BOOT_ID + rb") previous=(" + BOOT_ID + rb") transaction=(" + SHA256 + rb")"
)


def reboot_completed(path, transaction):
    """Require a single transaction-bound reboot before cleanup and final poweroff."""
    if not re.fullmatch(SHA256, transaction):
        return False

    records = []
    with path.open("rb") as serial:
        for raw in serial:
            line = CLOUD_INIT.sub(b"", raw.rstrip(b"\r\n"), count=1)
            if GUEST_FAILURE.match(line) or (
                line.startswith(b"qemu-system-aarch64:") and b"No space left on device" in line
            ):
                return False
            if line.startswith(PREFIX) or KERNEL_REBOOT.match(line):
                if not raw.endswith(b"\n") or len(records) == 6:
                    return False
                records.append(line)

    if len(records) != 6:
        return False
    boot, request, restart, resume, cleanup, poweroff = records
    first = BOOT.fullmatch(boot)
    resumed = RESUME.fullmatch(resume)
    if first is None or resumed is None:
        return False
    first_id = first[1]
    second_id, previous_id, resumed_transaction = resumed.groups()
    return (
        ZERO_ID not in (first_id, second_id)
        and first_id != second_id
        and first_id == previous_id
        and resumed_transaction == transaction
        and request == PREFIX + b"REQUEST id=" + first_id + b" transaction=" + transaction
        and RESTART.fullmatch(restart) is not None
        and cleanup == PREFIX + b"CLEANUP id=" + second_id
        and POWEROFF.fullmatch(poweroff) is not None
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("serial", type=Path)
    parser.add_argument("--transaction-sha256", required=True)
    args = parser.parse_args()
    raise SystemExit(0 if reboot_completed(args.serial, args.transaction_sha256.encode()) else 1)
