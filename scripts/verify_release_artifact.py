#!/usr/bin/env python3
"""Fail closed unless a downloaded release artifact matches its audited manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from check_content_boundary import ScanResult, scan_directory, scan_wheel
from check_secrets import MAX_SCAN_BYTES, scan_paths, scan_text

RELEASE_MANIFEST = "release-manifest.json"
VITE_MANIFEST = "frontend/.vite/manifest.json"
HIDDEN_FILE_ALLOWLIST = frozenset({VITE_MANIFEST})
MAX_RELEASE_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_VITE_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_FILES = 20_000
MAX_ARTIFACT_FILE_BYTES = 512 * 1024 * 1024
MAX_ARTIFACT_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SOURCE_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
ARTIFACT_PATH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]+$")
VITE_REFERENCE_PATTERN = re.compile(r"^[A-Za-z0-9._@+~/-]+$")
VITE_ENTRY_KEYS = frozenset(
    {
        "assets",
        "css",
        "dynamicImports",
        "file",
        "imports",
        "isDynamicEntry",
        "isEntry",
        "name",
        "src",
    }
)
OPENAPI_PATH = "openapi/imtegrale.openapi.json"
MIGRATION_PATH = "migrations/0030_taf_preferences.py"
OPERATOR_MEMBER = "app/operational_sequence_tool.py"
HELPER_MEMBER = "app/operational_sequence_reconciliation_v1.py"
OPERATOR_MODES = ["check", "apply"]


class ReleaseArtifactError(ValueError):
    """Path-free verification failure suitable for CI output."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _DuplicateJsonKey(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DigestRecord:
    path: str
    sha256: str
    size: int


@dataclass(frozen=True, slots=True)
class VerificationResult:
    wheel: Path
    frontend: Path
    files: int
    frontend_files: int
    manifest: ReleaseManifest


@dataclass(frozen=True, slots=True)
class Compatibility:
    runtime: list[DigestRecord]
    schemas: dict[str, list[str]]


@dataclass(frozen=True, slots=True)
class ReleaseManifest:
    source_sha: str
    wheel: DigestRecord
    sbom: DigestRecord
    openapi: DigestRecord
    migration: DigestRecord
    operator_tool: DigestRecord
    reconciliation_helper: DigestRecord
    frontend: list[DigestRecord]
    artifact_files: int
    frontend_files: int
    wheel_members: int
    wheel_python_members: list[str]
    compatibility: Compatibility | None


def _fail(code: str) -> None:
    raise ReleaseArtifactError(code)


def _safe_relative_path(value: object, *, allow_subdirectories: bool = True) -> str:
    if not isinstance(value, str) or not value or len(value) > 1_024:
        _fail("MANIFEST_PATH_INVALID")
    if not ARTIFACT_PATH_PATTERN.fullmatch(value) or "\\" in value or "\x00" in value or "//" in value:
        _fail("MANIFEST_PATH_INVALID")
    parsed = PurePosixPath(value)
    if parsed.is_absolute() or any(part in {"", ".", ".."} for part in parsed.parts):
        _fail("MANIFEST_PATH_INVALID")
    if not allow_subdirectories and len(parsed.parts) != 1:
        _fail("MANIFEST_PATH_INVALID")
    return parsed.as_posix()


def _safe_vite_reference(value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > 4_096:
        _fail("VITE_MANIFEST_REFERENCE_INVALID")
    if (
        not VITE_REFERENCE_PATTERN.fullmatch(value)
        or "\\" in value
        or "\x00" in value
        or "//" in value
        or "://" in value
        or value.startswith("//")
    ):
        _fail("VITE_MANIFEST_REFERENCE_INVALID")
    parsed = PurePosixPath(value)
    if parsed.is_absolute() or any(part in {"", ".", ".."} for part in parsed.parts):
        _fail("VITE_MANIFEST_REFERENCE_INVALID")
    return parsed.as_posix()


def _validate_mode(mode: int, *, directory: bool, executable: bool = False) -> None:
    unsafe_bits = stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX | stat.S_IWGRP | stat.S_IWOTH
    if mode & unsafe_bits:
        _fail("ARTIFACT_PERMISSIONS_INVALID")
    if directory:
        if mode & stat.S_IRUSR == 0 or mode & stat.S_IXUSR == 0:
            _fail("ARTIFACT_PERMISSIONS_INVALID")
        return
    if mode & stat.S_IRUSR == 0 or (not executable and mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)):
        _fail("ARTIFACT_PERMISSIONS_INVALID")


def _hidden_directory_allowed(relative: str) -> bool:
    prefix = f"{relative.rstrip('/')}/"
    return any(allowed.startswith(prefix) for allowed in HIDDEN_FILE_ALLOWLIST)


def _contains_hidden_segment(relative: str) -> bool:
    return any(part.startswith(".") for part in PurePosixPath(relative).parts)


def _inventory(root: Path, *, runtime: bool = False) -> dict[str, Path]:
    try:
        root_stat = root.lstat()
    except OSError:
        _fail("ARTIFACT_ROOT_UNAVAILABLE")
    if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
        _fail("ARTIFACT_ROOT_INVALID")
    _validate_mode(root_stat.st_mode, directory=True)

    files: dict[str, Path] = {}
    file_identities: set[tuple[int, int]] = set()
    total_size = 0
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError:
            _fail("ARTIFACT_TREE_UNAVAILABLE")
        for entry in entries:
            path = Path(entry.path)
            try:
                entry_stat = path.lstat()
                relative = path.relative_to(root).as_posix()
            except (OSError, ValueError):
                _fail("ARTIFACT_TREE_UNAVAILABLE")
            _safe_relative_path(relative)
            if stat.S_ISLNK(entry_stat.st_mode):
                _fail("ARTIFACT_SYMLINK")
            if stat.S_ISDIR(entry_stat.st_mode):
                _validate_mode(entry_stat.st_mode, directory=True)
                if _contains_hidden_segment(relative) and not _hidden_directory_allowed(relative):
                    _fail("HIDDEN_FILE_NOT_ALLOWLISTED")
                stack.append(path)
                continue
            if not stat.S_ISREG(entry_stat.st_mode):
                _fail("ARTIFACT_FILE_TYPE_INVALID")
            _validate_mode(entry_stat.st_mode, directory=False, executable=runtime)
            if entry_stat.st_nlink != 1:
                _fail("ARTIFACT_HARDLINK")
            identity = (entry_stat.st_dev, entry_stat.st_ino)
            if identity in file_identities:
                _fail("ARTIFACT_HARDLINK")
            file_identities.add(identity)
            if _contains_hidden_segment(relative) and relative not in HIDDEN_FILE_ALLOWLIST:
                _fail("HIDDEN_FILE_NOT_ALLOWLISTED")
            if entry_stat.st_size > MAX_ARTIFACT_FILE_BYTES:
                _fail("ARTIFACT_FILE_TOO_LARGE")
            total_size += entry_stat.st_size
            if total_size > MAX_ARTIFACT_TOTAL_BYTES:
                _fail("ARTIFACT_TOTAL_TOO_LARGE")
            files[relative] = path
            if len(files) > MAX_ARTIFACT_FILES:
                _fail("ARTIFACT_FILE_COUNT_LIMIT")
    return files


def _read_json(path: Path, *, limit: int, code: str) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise _DuplicateJsonKey
            result[key] = value
        return result

    try:
        if path.stat().st_size > limit:
            _fail(code)
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicates,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, _DuplicateJsonKey):
        _fail(code)


def _digest_record(value: object, *, allow_subdirectories: bool) -> DigestRecord:
    if not isinstance(value, dict) or set(value) != {"path", "sha256", "size"}:
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    path = _safe_relative_path(value["path"], allow_subdirectories=allow_subdirectories)
    sha256 = value["sha256"]
    size = value["size"]
    if not isinstance(sha256, str) or not SHA256_PATTERN.fullmatch(sha256):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_ARTIFACT_FILE_BYTES:
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    return DigestRecord(path=path, sha256=sha256, size=size)


def _parse_compatibility(value: object) -> Compatibility:
    if not isinstance(value, dict) or set(value) != {"runtime", "schemas"}:
        _fail("COMPATIBILITY_INVALID")
    runtime = value["runtime"]
    if not isinstance(runtime, list) or not 2 <= len(runtime) <= MAX_ARTIFACT_FILES:
        _fail("COMPATIBILITY_INVALID")
    records = [_digest_record(record, allow_subdirectories=True) for record in runtime]
    paths = [record.path for record in records]
    if (
        len(set(paths)) != len(paths)
        or any(record.path != raw["path"] for record, raw in zip(records, runtime, strict=True))
        or not {"bin/python", "requirements.lock"}.issubset(paths)
        or any(record.size == 0 for record in records if record.path in {"bin/python", "requirements.lock"})
    ):
        _fail("COMPATIBILITY_INVALID")
    schemas = value["schemas"]
    if not isinstance(schemas, dict) or set(schemas) != {"compatible", "upgrade_required", "incompatible"}:
        _fail("COMPATIBILITY_INVALID")
    revisions: set[str] = set()
    for items in schemas.values():
        if (
            not isinstance(items, list)
            or len(items) > 1_024
            or any(
                not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", item)
                for item in items
            )
            or len(set(items)) != len(items)
            or revisions.intersection(items)
        ):
            _fail("COMPATIBILITY_INVALID")
        revisions.update(items)
    if not schemas["compatible"]:
        _fail("COMPATIBILITY_INVALID")
    return Compatibility(runtime=records, schemas=schemas)


def _parse_release_manifest(path: Path) -> ReleaseManifest:
    value = _read_json(path, limit=MAX_RELEASE_MANIFEST_BYTES, code="RELEASE_MANIFEST_INVALID")
    expected_keys = {
        "frontend",
        "inventory",
        "migration",
        "openapi",
        "operator_tool",
        "reconciliation_helper",
        "sbom",
        "schema_version",
        "source",
        "wheel",
    }
    if isinstance(value, dict) and type(value.get("schema_version")) is int and value["schema_version"] == 4:
        expected_keys.add("compatibility")
    if (
        not isinstance(value, dict)
        or set(value) != expected_keys
        or type(value["schema_version"]) is not int
        or value["schema_version"] not in {3, 4}
    ):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    source = value["source"]
    if (
        not isinstance(source, dict)
        or set(source) != {"sha"}
        or not isinstance(source["sha"], str)
        or not SOURCE_SHA_PATTERN.fullmatch(source["sha"])
    ):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    wheel = _digest_record(value["wheel"], allow_subdirectories=False)
    sbom = _digest_record(value["sbom"], allow_subdirectories=False)
    openapi = _digest_record(value["openapi"], allow_subdirectories=True)
    migration = _digest_record(value["migration"], allow_subdirectories=True)
    operator_tool = _digest_record(value["operator_tool"], allow_subdirectories=True)
    reconciliation_helper = _digest_record(
        value["reconciliation_helper"],
        allow_subdirectories=True,
    )
    frontend_value = value["frontend"]
    if not isinstance(frontend_value, list) or not frontend_value or len(frontend_value) > MAX_ARTIFACT_FILES:
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    frontend = [_digest_record(record, allow_subdirectories=True) for record in frontend_value]
    frontend_paths = [record.path for record in frontend]
    if len(set(frontend_paths)) != len(frontend_paths):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    if wheel.path != PurePosixPath(wheel.path).name or not wheel.path.endswith(".whl"):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    if sbom.path != "imtegrale.cdx.json":
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    if (
        openapi.path != OPENAPI_PATH
        or migration.path != MIGRATION_PATH
        or operator_tool.path != OPERATOR_MEMBER
        or reconciliation_helper.path != HELPER_MEMBER
    ):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    if ".vite/manifest.json" not in frontend_paths or "index.html" not in frontend_paths:
        _fail("RELEASE_MANIFEST_INCOMPLETE")
    inventory = value["inventory"]
    if (
        not isinstance(inventory, dict)
        or set(inventory)
        != {
            "artifact_files",
            "frontend_files",
            "operator_modes",
            "wheel_members",
            "wheel_python_members",
        }
        or inventory["operator_modes"] != OPERATOR_MODES
        or type(inventory["artifact_files"]) is not int
        or type(inventory["frontend_files"]) is not int
        or type(inventory["wheel_members"]) is not int
        or inventory["artifact_files"] != len(frontend) + 5
        or inventory["frontend_files"] != len(frontend)
        or not 1 <= inventory["wheel_members"] <= MAX_ARTIFACT_FILES
    ):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    wheel_python_value = inventory["wheel_python_members"]
    if not isinstance(wheel_python_value, list) or not wheel_python_value:
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    wheel_python_members = [
        _safe_relative_path(member) for member in wheel_python_value
    ]
    if (
        len(wheel_python_members) > MAX_ARTIFACT_FILES
        or wheel_python_members != sorted(set(wheel_python_members))
        or any(
            not member.startswith("app/") or not member.endswith(".py")
            for member in wheel_python_members
        )
        or "app/__init__.py" not in wheel_python_members
    ):
        _fail("RELEASE_MANIFEST_SCHEMA_INVALID")
    return ReleaseManifest(
        source_sha=source["sha"],
        wheel=wheel,
        sbom=sbom,
        openapi=openapi,
        migration=migration,
        operator_tool=operator_tool,
        reconciliation_helper=reconciliation_helper,
        frontend=frontend,
        artifact_files=inventory["artifact_files"],
        frontend_files=inventory["frontend_files"],
        wheel_members=inventory["wheel_members"],
        wheel_python_members=wheel_python_members,
        compatibility=_parse_compatibility(value["compatibility"]) if value["schema_version"] == 4 else None,
    )


def _sha256(path: Path) -> str:
    value = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                value.update(chunk)
    except OSError:
        _fail("ARTIFACT_FILE_UNAVAILABLE")
    return value.hexdigest()


def _verify_digest(path: Path, record: DigestRecord) -> None:
    try:
        size = path.stat().st_size
    except OSError:
        _fail("ARTIFACT_FILE_UNAVAILABLE")
    if size != record.size:
        _fail("ARTIFACT_SIZE_MISMATCH")
    if _sha256(path) != record.sha256:
        _fail("ARTIFACT_DIGEST_MISMATCH")


def _verify_wheel_members(
    wheel: Path,
    *,
    operator_tool: DigestRecord,
    reconciliation_helper: DigestRecord,
    expected_members: int,
    expected_python_members: list[str],
) -> None:
    try:
        with zipfile.ZipFile(wheel) as archive:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            if sum(not entry.is_dir() for entry in entries) != expected_members:
                _fail("WHEEL_INVENTORY_MISMATCH")
            python_members = sorted(
                entry.filename
                for entry in entries
                if not entry.is_dir()
                and entry.filename.startswith("app/")
                and entry.filename.endswith(".py")
            )
            if python_members != expected_python_members:
                _fail("WHEEL_INVENTORY_MISMATCH")
            for record in (operator_tool, reconciliation_helper):
                if names.count(record.path) != 1:
                    _fail("WHEEL_INVENTORY_MISMATCH")
                payload = archive.read(record.path)
                if len(payload) != record.size or hashlib.sha256(payload).hexdigest() != record.sha256:
                    _fail("ARTIFACT_DIGEST_MISMATCH")
    except (OSError, RuntimeError, zipfile.BadZipFile):
        _fail("WHEEL_INVALID")


def _vite_list(entry: dict[str, object], key: str) -> list[str]:
    value = entry.get(key, [])
    if not isinstance(value, list) or len(value) > MAX_ARTIFACT_FILES:
        _fail("VITE_MANIFEST_SCHEMA_INVALID")
    return [_safe_vite_reference(item) for item in value]


def _validate_vite_manifest(path: Path, frontend_paths: set[str]) -> None:
    value = _read_json(path, limit=MAX_VITE_MANIFEST_BYTES, code="VITE_MANIFEST_INVALID")
    if not isinstance(value, dict) or not value or len(value) > MAX_ARTIFACT_FILES:
        _fail("VITE_MANIFEST_SCHEMA_INVALID")
    entry_keys = {_safe_vite_reference(key) for key in value}
    if len(entry_keys) != len(value):
        _fail("VITE_MANIFEST_SCHEMA_INVALID")

    entry_found = False
    for raw_entry in value.values():
        if not isinstance(raw_entry, dict) or not set(raw_entry).issubset(VITE_ENTRY_KEYS):
            _fail("VITE_MANIFEST_SCHEMA_INVALID")
        file_reference = _safe_vite_reference(raw_entry.get("file"))
        if not file_reference.startswith("assets/") or file_reference not in frontend_paths:
            _fail("VITE_MANIFEST_TARGET_INVALID")
        for key in ("css", "assets"):
            for reference in _vite_list(raw_entry, key):
                if not reference.startswith("assets/") or reference not in frontend_paths:
                    _fail("VITE_MANIFEST_TARGET_INVALID")
        for key in ("imports", "dynamicImports"):
            if any(reference not in entry_keys for reference in _vite_list(raw_entry, key)):
                _fail("VITE_MANIFEST_TARGET_INVALID")
        for key in ("isEntry", "isDynamicEntry"):
            if key in raw_entry and not isinstance(raw_entry[key], bool):
                _fail("VITE_MANIFEST_SCHEMA_INVALID")
        if "src" in raw_entry:
            _safe_vite_reference(raw_entry["src"])
        if "name" in raw_entry and (
            not isinstance(raw_entry["name"], str) or not raw_entry["name"] or len(raw_entry["name"]) > 1_024
        ):
            _fail("VITE_MANIFEST_SCHEMA_INVALID")
        entry_found = entry_found or raw_entry.get("isEntry") is True
    if not entry_found:
        _fail("VITE_MANIFEST_ENTRY_MISSING")


def _scan_wheel_secrets(wheel: Path) -> None:
    try:
        with zipfile.ZipFile(wheel) as archive:
            for entry in archive.infolist():
                if entry.is_dir() or entry.file_size > MAX_SCAN_BYTES:
                    continue
                try:
                    content = archive.read(entry).decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if scan_text(Path(entry.filename), content):
                    _fail("SECRET_SCAN_FAILED")
    except (OSError, RuntimeError, zipfile.BadZipFile):
        _fail("WHEEL_INVALID")


def _run_scans(root: Path, files: dict[str, Path], wheel: Path, frontend: Path) -> None:
    boundary = ScanResult()
    boundary.merge(scan_wheel(wheel))
    boundary.merge(scan_directory(frontend, require_pdfjs_worker=True))
    if not boundary.ok:
        _fail("CONTENT_BOUNDARY_FAILED")
    if scan_paths(list(files.values()), root=root):
        _fail("SECRET_SCAN_FAILED")
    _scan_wheel_secrets(wheel)


def verify(root: Path) -> VerificationResult:
    """Verify one extracted artifact without modifying it."""

    root = root.absolute()
    files = _inventory(root)
    manifest_path = files.get(RELEASE_MANIFEST)
    if manifest_path is None:
        _fail("RELEASE_MANIFEST_MISSING")
    manifest = _parse_release_manifest(manifest_path)

    wheel_relative = f"wheel/{manifest.wheel.path}"
    sbom_relative = manifest.sbom.path
    frontend_by_path = {record.path: record for record in manifest.frontend}
    expected_files = {
        RELEASE_MANIFEST,
        wheel_relative,
        sbom_relative,
        manifest.openapi.path,
        manifest.migration.path,
        *(f"frontend/{path}" for path in frontend_by_path),
    }
    if set(files) != expected_files or len(expected_files) != manifest.artifact_files:
        _fail("ARTIFACT_INVENTORY_MISMATCH")

    wheel = files[wheel_relative]
    frontend = root / "frontend"
    _verify_digest(wheel, manifest.wheel)
    _verify_digest(files[sbom_relative], manifest.sbom)
    _verify_digest(files[manifest.openapi.path], manifest.openapi)
    _verify_digest(files[manifest.migration.path], manifest.migration)
    for relative, record in frontend_by_path.items():
        _verify_digest(files[f"frontend/{relative}"], record)
    _verify_wheel_members(
        wheel,
        operator_tool=manifest.operator_tool,
        reconciliation_helper=manifest.reconciliation_helper,
        expected_members=manifest.wheel_members,
        expected_python_members=manifest.wheel_python_members,
    )

    _validate_vite_manifest(files[VITE_MANIFEST], set(frontend_by_path))
    _run_scans(root, files, wheel, frontend)
    return VerificationResult(
        wheel=wheel,
        frontend=frontend,
        files=len(files),
        frontend_files=len(manifest.frontend),
        manifest=manifest,
    )


def _verify_runtime(result: VerificationResult, runtime_root: Path | None) -> Compatibility:
    contract = result.manifest.compatibility
    if contract is None:
        _fail("COMPATIBILITY_REQUIRED")
    if runtime_root is None:
        _fail("RUNTIME_EVIDENCE_REQUIRED")
    files = _inventory(runtime_root.absolute(), runtime=True)
    if set(files) != {record.path for record in contract.runtime}:
        _fail("RUNTIME_INVENTORY_MISMATCH")
    for record in contract.runtime:
        _verify_digest(files[record.path], record)
    if not files["bin/python"].stat().st_mode & stat.S_IXUSR:
        _fail("RUNTIME_EXECUTABLE_REQUIRED")
    return contract


def schema_status(contract: Compatibility, revision: str | None) -> str:
    """Classify an explicitly stated revision; never infer ordering or migration safety."""
    if isinstance(revision, str):
        for status, revisions in contract.schemas.items():
            if revision in revisions:
                return status
    return "unknown"


def verify_compatibility(
    root: Path, *, runtime_root: Path | None, schema_revision: str | None,
) -> VerificationResult:
    """Offline compatibility only; does not authenticate provenance or authorize deployment."""
    result = verify(root)
    _check_compatibility(result, runtime_root=runtime_root, schema_revision=schema_revision)
    return result


def _check_compatibility(
    result: VerificationResult, *, runtime_root: Path | None, schema_revision: str | None,
) -> None:
    contract = _verify_runtime(result, runtime_root)
    status = schema_status(contract, schema_revision)
    if status != "compatible":
        _fail(f"SCHEMA_{status.upper()}")


def qualification_report(
    root: Path, *, runtime_root: Path | None, schema_revision: str | None,
) -> dict[str, object]:
    """Read-only preparation result, never permission to activate a release."""
    classification = "INTEGRITY_INVALID"
    try:
        result = verify(root)
    except ReleaseArtifactError as exc:
        reason = exc.code
    else:
        try:
            _check_compatibility(result, runtime_root=runtime_root, schema_revision=schema_revision)
        except ReleaseArtifactError as exc:
            reason = exc.code
            classification = (
                "INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN"
                if reason in {"COMPATIBILITY_REQUIRED", "RUNTIME_EVIDENCE_REQUIRED", "SCHEMA_UNKNOWN"}
                else "COMPATIBILITY_REJECTED"
            )
        else:
            classification = "OFFLINE_COMPATIBILITY_VERIFIED"
            reason = "OFFLINE_CHECKS_PASSED"
    return {
        "classification": classification,
        "reason": reason,
        "automatic_activation_authorized": False,
        "linux_lifecycle_certified": False,
        "artifact_provenance_verified": False,
    }


def verify_rollback(
    candidate_root: Path, previous_root: Path, *, runtime_root: Path | None,
    previous_runtime_root: Path | None, schema_revision: str | None,
) -> VerificationResult:
    """Check both artifact/runtime pairs and the previous app against the current schema.

    The candidate need not accept the schema: that failure can itself motivate rollback.
    No database downgrade, external-effect reversal or rollback execution is performed.
    """
    _verify_runtime(verify(candidate_root), runtime_root)
    return verify_compatibility(
        previous_root, runtime_root=previous_runtime_root, schema_revision=schema_revision,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify an extracted IMTégrale release artifact")
    parser.add_argument("artifact_root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-compatibility", action="store_true")
    mode.add_argument("--qualification-report", action="store_true")
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--schema-revision")
    parser.add_argument("--previous-release", type=Path)
    parser.add_argument("--previous-runtime-root", type=Path)
    args = parser.parse_args()
    if not (args.check_compatibility or args.qualification_report) and any(
        item is not None for item in (
            args.runtime_root, args.schema_revision, args.previous_release, args.previous_runtime_root,
        )
    ):
        parser.error("compatibility inputs require --check-compatibility or --qualification-report")
    if args.qualification_report and any(
        item is not None for item in (args.previous_release, args.previous_runtime_root)
    ):
        parser.error("rollback checking requires --check-compatibility")
    if args.previous_runtime_root is not None and args.previous_release is None:
        parser.error("--previous-runtime-root requires --previous-release")
    try:
        if args.qualification_report:
            report = qualification_report(
                args.artifact_root, runtime_root=args.runtime_root, schema_revision=args.schema_revision,
            )
            print(json.dumps(report, sort_keys=True))
            return 0 if report["classification"] == "OFFLINE_COMPATIBILITY_VERIFIED" else 1
        if args.previous_release is not None:
            result = verify_rollback(
                args.artifact_root, args.previous_release, runtime_root=args.runtime_root,
                previous_runtime_root=args.previous_runtime_root, schema_revision=args.schema_revision,
            )
        elif args.check_compatibility:
            result = verify_compatibility(
                args.artifact_root, runtime_root=args.runtime_root, schema_revision=args.schema_revision,
            )
        else:
            result = verify(args.artifact_root)
    except ReleaseArtifactError as exc:
        print(f"release-artifact: denied code={exc.code}", file=sys.stderr)
        return 1
    except Exception:
        print("release-artifact: denied code=VERIFIER_INTERNAL_ERROR", file=sys.stderr)
        return 1
    label = "release-compatibility" if args.check_compatibility else "release-artifact"
    print(f"{label}: ok files={result.files} frontend_files={result.frontend_files} hidden_files=1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
