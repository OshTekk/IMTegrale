"""Verify the sealed APT plan against the guest's current resolver."""

import argparse
import csv
import fcntl
import re
import subprocess
from pathlib import Path


INSTALL = re.compile(r"Inst (\S+)(?: \[([^\]]+)\])? \((\S+) [^\[]+\[(arm64|all)\]\)")
CONFIGURE = re.compile(r"Conf (\S+) \((\S+) [^\[]+\[(arm64|all)\]\)")


def check_simulation(transaction, simulation):
    installs = {}
    configs = {}
    for row in transaction:
        package = row["package"]
        installed = row["installed_version"] or None
        target = row["target_version"]
        arch = row["architecture"]
        if (
            package in installs or arch not in {"arm64", "all"} or not target
            or row["action"] != ("upgrade" if installed else "install")
        ):
            raise ValueError("invalid action in sealed plan")
        installs[package] = (installed, target, arch)
        configs[package] = (target, arch)
    if not installs:
        raise ValueError("sealed plan is empty")
    for line in simulation.splitlines():
        if line.startswith("Inst "):
            match, expected = INSTALL.match(line), installs
        elif line.startswith("Conf "):
            match, expected = CONFIGURE.match(line), configs
        elif line.startswith(("Remv ", "Purg ")):
            raise ValueError("unexpected APT removal")
        else:
            continue
        if match is None:
            raise ValueError("unrecognized APT action")
        package, *fields = match.groups()
        if expected.pop(package.removesuffix(":arm64"), None) != tuple(fields):
            raise ValueError("APT action disagrees with sealed plan")
    if installs or configs:
        raise ValueError("APT simulation omitted a sealed action")


def check_inventory(path):
    with path.open(newline="") as stream:
        reader = csv.reader(stream, delimiter="\t")
        *columns, marks_column = next(reader)
        if columns != ["package", "architecture", "version", "selection", "hold"] or marks_column not in {
            "install_state", "installation",
        }:
            raise ValueError("unrecognized sealed inventory columns")
        expected = [tuple(row) for row in reader]
    query = subprocess.check_output(
        ["dpkg-query", "-W", "-f",
         "${Package}\t${Architecture}\t${Version}\t${db:Status-Want}\t${db:Status-Status}\n"],
        text=True,
    )
    automatic = {
        package.removesuffix(":arm64") for package in subprocess.check_output(
            ["apt-mark", "showauto"], text=True,
        ).splitlines()
    }
    actual = []
    for line in query.splitlines():
        package, arch, version, selection, status = line.split("\t")
        if status != "installed":
            raise ValueError("dpkg has an incomplete package state")
        actual.append((
            package, arch, version, selection, "yes" if selection == "hold" else "no",
            "auto" if package in automatic else "manual",
        ))
    if sorted(actual) != expected:
        raise ValueError("dpkg inventory disagrees with sealed inventory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("simulation", "inventory", "locks"))
    parser.add_argument("seal", type=Path, nargs="?")
    parser.add_argument("simulation", type=Path, nargs="?")
    args = parser.parse_args()
    if args.kind == "locks":
        for path in (
            "/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock", "/var/lib/apt/lists/lock",
            "/var/cache/apt/archives/lock",
        ):
            try:
                with open(path, "r+b") as lock:
                    fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except FileNotFoundError:
                continue
        return
    if args.seal is None:
        parser.error("seal is required")
    if args.kind == "simulation":
        if args.simulation is None:
            parser.error("simulation output is required")
        with args.seal.open(newline="") as stream:
            check_simulation(csv.DictReader(stream, delimiter="\t"), args.simulation.read_text())
    else:
        check_inventory(args.seal)


if __name__ == "__main__":
    main()
