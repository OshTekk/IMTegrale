from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import uuid4

from app.database import utcnow

ACADEMIC_PARSER_VERSION = "1"
ARCHIVE_RETENTION = timedelta(days=30)
ARCHIVE_HEADER = b"age-encryption.org/v1\n"
ARCHIVE_FORMAT = 1
SOURCE_LIMITS = {"pass": 10_000_000, "hub": 2_000_000}
SOURCE_MEDIA = {"pass": "text/html", "hub": "application/json"}
SOURCE_ROUTES = {"pass": "pass.notes.html4", "hub": "hub.resultat_ue"}
PROVENANCE_FIELDS = {
    "format", "source", "route", "operation_id", "capture_id", "captured_at", "expires_at",
    "parser_version", "encoding", "media_type", "body_sha256", "recipient_sha256",
}
ALLOWED_HUB_KEYS = frozenset({
    "nom", "semestre", "valide", "code", "grade_calcule", "credit_calcule", "credit_presente",
})
IDENTIFIER = re.compile(r"[0-9a-f]{32}")
FILE_STAMP = "%Y%m%dT%H%M%S%fZ"
ARCHIVE_NAME = r"(?P<stamp>[0-9]{8}T[0-9]{12}Z)-(?P<id>[0-9a-f]{32})-(?P<source>pass|hub)\.age"
NATIVE_RECIPIENT = re.compile(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}")
NATIVE_IDENTITY = re.compile(rb"AGE-SECRET-KEY-1[023456789ACDEFGHJKLMNPQRSTUVWXYZ]{58}")
ACCEPTED_PASS_ENCODINGS = frozenset({"utf-8", "ascii", "iso8859-1", "cp1252"})
SECRET_MARKERS = re.compile(
    r"(?i)\b(?:SAMLResponse|RelayState|XSRF-TOKEN|csrf[_-]?token|ASP\.NET_SessionId|"
    r"Set-Cookie|Authorization\s*:|Bearer\s+[a-z0-9._~+/=-]{8,}|AGE-SECRET-KEY-1|"
    r"(?:password|passwd|secret|access_token|session_token)\s*[:=])"
)


class AcademicArchiveError(RuntimeError):
    """Failure of the local academic archive boundary."""


@dataclass(frozen=True, slots=True)
class ArchivedResponse:
    metadata: dict
    body: bytes


class _PassivePassExport(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.table = False
        self.row = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        active = {"form", "input", "script", "iframe", "object", "embed", "meta", "link", "base", "svg"}
        if tag in active or any(
            key.startswith("on") or key in {"src", "srcset", "href", "action", "formaction", "srcdoc"}
            for key, _value in attrs
        ):
            raise AcademicArchiveError("Export PASS non admissible à la capture")
        self.table |= tag == "table"
        self.row |= tag == "tr"

    def handle_comment(self, data: str) -> None:
        if data.strip():
            raise AcademicArchiveError("Export PASS non admissible à la capture")

    def handle_pi(self, data: str) -> None:
        raise AcademicArchiveError("Export PASS non admissible à la capture")


def _unique_object(items: list[tuple[str, object]]) -> dict:
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Clés JSON dupliquées")
    return obj


def _invalid_constant(_value: str) -> None:
    raise ValueError("Constante JSON non finie")


def _admit_payload(source: str, body: bytes, encoding: str, secrets: Iterable[str]) -> None:
    if (
        source not in SOURCE_LIMITS or not 0 < len(body) <= SOURCE_LIMITS[source]
        or encoding not in ACCEPTED_PASS_ENCODINGS or (source == "hub" and encoding != "utf-8")
    ):
        raise AcademicArchiveError("Réponse académique non admissible à la capture")
    try:
        content = body.decode(encoding)
        normalized = unescape(content)
        if SECRET_MARKERS.search(normalized) or any(
            value and (value in content or value in normalized) for value in secrets
        ):
            raise AcademicArchiveError("Secret détecté dans la réponse académique")
        if source == "pass":
            parser = _PassivePassExport()
            parser.feed(content)
            parser.close()
            if (
                not parser.table or not parser.row
                or "evaluation" not in normalized.casefold() or "session perdue" in normalized.casefold()
            ):
                raise AcademicArchiveError("Export PASS non admissible à la capture")
            return
        obj = json.loads(content, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        rows = obj.get("data") if isinstance(obj, dict) and obj.keys() == {"data"} else None
        if not isinstance(rows, list) or len(rows) > 500 or any(
            not isinstance(row, dict) or row.keys() - ALLOWED_HUB_KEYS
            or any(not isinstance(value, (str, int, float, type(None))) for value in row.values())
            for row in rows
        ):
            raise AcademicArchiveError("Réponse HUB non admissible à la capture")
        if any(
            SECRET_MARKERS.search(value) or any(secret and secret in value for secret in secrets)
            for row in rows for value in row.values() if isinstance(value, str)
        ):
            raise AcademicArchiveError("Secret détecté dans la réponse académique")
    except (ValueError, RecursionError):
        raise AcademicArchiveError("Réponse académique non admissible à la capture") from None


def _archive_directory(directory: Path) -> None:
    info = directory.lstat()
    if not directory.is_absolute() or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        raise AcademicArchiveError("Le répertoire de capture doit être absolu et privé")
    if info.st_uid != os.geteuid():
        raise AcademicArchiveError("Le répertoire de capture doit appartenir au processus")


def _capture_stamp(name: str) -> datetime:
    match = re.fullmatch(ARCHIVE_NAME, name)
    if not match:
        raise AcademicArchiveError("Nom de capture académique invalide")
    return datetime.strptime(match["stamp"], FILE_STAMP).replace(tzinfo=UTC)


def _archive_name(metadata: dict) -> str:
    timestamp = datetime.fromisoformat(metadata["captured_at"]).astimezone(UTC)
    return f"{timestamp.strftime(FILE_STAMP)}-{metadata['capture_id']}-{metadata['source']}.age"


def _age_command() -> str:
    command = shutil.which("age")
    if not command:
        raise AcademicArchiveError("Binaire age indisponible")
    return command


def purge_academic_archive(directory: Path, *, now: datetime | None = None) -> int:
    cutoff = (now or utcnow()) - ARCHIVE_RETENTION
    try:
        _archive_directory(directory)
        removed = 0
        for path in directory.iterdir():
            name = path.name
            if name.startswith(".") and name.endswith(".tmp"):
                name = name[1:].split(".age.", 1)[0] + ".age"
            try:
                captured_at = _capture_stamp(name)
            except (AcademicArchiveError, ValueError):
                continue
            if captured_at <= cutoff:
                try:
                    if stat.S_ISREG(path.lstat().st_mode):
                        path.unlink()
                        removed += 1
                except FileNotFoundError:
                    continue
        return removed
    except OSError:
        raise AcademicArchiveError("Rétention des captures académiques indisponible") from None


def capture_academic_response(
    directory: Path,
    recipient: str,
    *,
    source: Literal["pass", "hub"],
    operation_id: str,
    body: bytes,
    encoding: str,
    secrets: tuple[str, ...] = (),
) -> Path:
    if not NATIVE_RECIPIENT.fullmatch(recipient) or not IDENTIFIER.fullmatch(operation_id):
        raise AcademicArchiveError("Configuration de capture académique invalide")
    _admit_payload(source, body, encoding, secrets)
    now = utcnow()
    metadata = {
        "format": ARCHIVE_FORMAT, "source": source, "route": SOURCE_ROUTES[source],
        "operation_id": operation_id, "capture_id": uuid4().hex,
        "captured_at": now.isoformat(), "expires_at": (now + ARCHIVE_RETENTION).isoformat(),
        "parser_version": ACADEMIC_PARSER_VERSION, "encoding": encoding,
        "media_type": SOURCE_MEDIA[source], "body_sha256": hashlib.sha256(body).hexdigest(),
        "recipient_sha256": hashlib.sha256(recipient.encode("ascii")).hexdigest(),
    }
    frame = json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n" + body
    final = directory / _archive_name(metadata)
    temporary = None
    published = False
    try:
        _archive_directory(directory)
        with tempfile.NamedTemporaryFile(
            dir=directory, prefix=f".{final.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            # The recipient is validated as a native age key above.
            subprocess.run(  # noqa: S603
                [_age_command(), "--encrypt", "--recipient", recipient],
                input=frame, stdout=handle, stderr=subprocess.DEVNULL, check=True, timeout=15,
                env={"PATH": os.defpath},
            )
            handle.seek(0)
            if handle.read(len(ARCHIVE_HEADER)) != ARCHIVE_HEADER:
                raise AcademicArchiveError("Chiffrement age de la capture invalide")
            os.fsync(handle.fileno())
        os.replace(temporary, final)
        published = True
        descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except (OSError, subprocess.SubprocessError, AcademicArchiveError):
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        if published:
            final.unlink(missing_ok=True)
        raise AcademicArchiveError("Capture académique chiffrée indisponible") from None
    return final


@contextmanager
def _private_file(path: Path, limit: int) -> Iterator[BinaryIO]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or info.st_size > limit
        ):
            raise AcademicArchiveError("Fichier de capture ou d’identité age non privé")
        yield handle


def _decrypt(path: Path, identity: Path) -> bytes:
    limit = max(SOURCE_LIMITS.values()) + 1_000_000
    with _private_file(path, limit) as archive, _private_file(identity, 64_000) as key:
        ciphertext = archive.read(limit + 1)
        keys = [line for line in key.read(64_001).splitlines() if line.strip() and not line.startswith(b"#")]
        if not keys or not all(NATIVE_IDENTITY.fullmatch(line) for line in keys):
            raise AcademicArchiveError("Identité native age requise")
        if len(ciphertext) > limit or not ciphertext.startswith(ARCHIVE_HEADER):
            raise AcademicArchiveError("Capture age invalide")
        key.seek(0)
        # Pass the validated native identity through the already-open private descriptor.
        return subprocess.run(  # noqa: S603
            [_age_command(), "--decrypt", "--identity", f"/dev/fd/{key.fileno()}"],
            input=ciphertext, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            pass_fds=(key.fileno(),), check=True, timeout=15, env={"PATH": os.defpath},
        ).stdout


def open_academic_archive(path: Path, identity: Path, *, now: datetime | None = None) -> ArchivedResponse:
    now = now or utcnow()
    try:
        stamp = _capture_stamp(path.name)
        if stamp + ARCHIVE_RETENTION <= now or stamp > now:
            raise AcademicArchiveError("Capture académique expirée ou postdatée")
        clear = _decrypt(path, identity)
        header, separator, body = clear.partition(b"\n")
        if not separator or len(header) > 2048:
            raise AcademicArchiveError("Provenance de capture académique invalide")
        metadata = json.loads(header, object_pairs_hook=_unique_object)
        if not isinstance(metadata, dict) or metadata.keys() != PROVENANCE_FIELDS:
            raise AcademicArchiveError("Provenance de capture académique invalide")
        source = metadata["source"]
        if (
            metadata["format"] != ARCHIVE_FORMAT or source not in SOURCE_ROUTES
            or metadata["route"] != SOURCE_ROUTES[source] or metadata["media_type"] != SOURCE_MEDIA[source]
            or _archive_name(metadata) != path.name or metadata["captured_at"] != stamp.isoformat()
            or metadata["expires_at"] != (stamp + ARCHIVE_RETENTION).isoformat()
            or metadata["body_sha256"] != hashlib.sha256(body).hexdigest()
            or not IDENTIFIER.fullmatch(metadata["operation_id"])
            or not re.fullmatch(r"[0-9a-f]{64}", metadata["recipient_sha256"])
        ):
            raise AcademicArchiveError("Provenance de capture académique invalide")
        _admit_payload(source, body, metadata["encoding"], ())
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RecursionError):
        raise AcademicArchiveError("Impossible d’ouvrir la capture académique avec cette identité") from None
    return ArchivedResponse(metadata, body)
