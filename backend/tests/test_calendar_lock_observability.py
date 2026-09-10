from __future__ import annotations

import errno
import fcntl
import json
import logging
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from app.database import SessionLocal, utcnow
from app.models import Account, CalendarSubscription
from app.observability import JsonLogFormatter
from app.services import calendar_feed, jobs
from app.services.calendar_feed import (
    CALENDAR_SYNC_LOCK_NATIVE_ERROR,
    CALENDAR_SYNC_LOCK_OPERATIONS,
    CalendarAlreadyRefreshing,
)


def _native_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if getattr(record, "event", None) == CALENDAR_SYNC_LOCK_NATIVE_ERROR
    ]


def _serialized(record: logging.LogRecord) -> dict[str, object]:
    return json.loads(JsonLogFormatter().format(record))


def _lock_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "calendar-locks"
    monkeypatch.setattr(calendar_feed, "get_settings_lock_dir", lambda: directory)
    return directory


def _assert_common_event_fields(
    event: dict[str, object],
    *,
    operation: str,
    native_errno: int | None,
    errno_name: str | None,
    safe_path: Path | str,
    job_id: str | None,
    attempt: int | None,
    correlation_id: str,
) -> None:
    lock_root = Path(safe_path if operation == "CREATE_LOCK_DIRECTORY" else Path(safe_path).parent)
    assert event == {
        "timestamp": event["timestamp"],
        "level": "ERROR",
        "logger": "app.services.calendar_feed",
        "message": "calendar_sync_lock_native_error",
        "correlation_id": correlation_id,
        "event": CALENDAR_SYNC_LOCK_NATIVE_ERROR,
        "operation": operation,
        "native_errno": native_errno,
        "errno_name": errno_name,
        "path_role": "LOCK_DIRECTORY" if operation == "CREATE_LOCK_DIRECTORY" else "LOCK_FILE",
        "safe_path": "LOCK_DIRECTORY" if operation == "CREATE_LOCK_DIRECTORY" else "LOCK_FILE",
        "lock_root": str(lock_root.absolute()),
        "calendar_job_id": job_id,
        "attempt": attempt,
        "source_component": "calendar_feed",
    }


@pytest.mark.parametrize(
    ("error_number", "error_type", "errno_name"),
    [
        (errno.EACCES, PermissionError, "EACCES"),
        (errno.EPERM, PermissionError, "EPERM"),
    ],
)
def test_mkdir_native_error_preserves_errno_and_serializes_exact_operation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    error_number: int,
    error_type: type[OSError],
    errno_name: str,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    correlation_id = str(uuid.uuid4())
    injected = error_type(error_number, "calendar title=SECRET description=SECRET")

    def fail_mkdir(self: Path, *args: object, **kwargs: object) -> None:  # noqa: ANN001
        raise injected

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(error_type) as raised, calendar_feed._calendar_lock(
        "account-1",
        calendar_job_id="job-1",
        attempt=2,
        correlation_id=correlation_id,
    ):
        raise AssertionError("lock unexpectedly acquired")

    assert raised.value is injected
    assert raised.value.errno == error_number
    records = _native_records(caplog)
    assert len(records) == 1
    _assert_common_event_fields(
        _serialized(records[0]),
        operation="CREATE_LOCK_DIRECTORY",
        native_errno=error_number,
        errno_name=errno_name,
        safe_path=directory,
        job_id="job-1",
        attempt=2,
        correlation_id=correlation_id,
    )


@pytest.mark.parametrize(
    ("error_number", "error_type", "errno_name"),
    [
        (errno.EACCES, PermissionError, "EACCES"),
        (errno.ENOENT, FileNotFoundError, "ENOENT"),
    ],
)
def test_lock_file_open_native_error_is_observable_without_exception_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    error_number: int,
    error_type: type[OSError],
    errno_name: str,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    correlation_id = str(uuid.uuid4())
    injected = error_type(error_number, "event title=SECRET attendee=SECRET")

    def fail_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        raise injected

    monkeypatch.setattr(Path, "open", fail_open)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(error_type) as raised, calendar_feed._calendar_lock(
        "account-1",
        calendar_job_id="job-2",
        attempt=3,
        correlation_id=correlation_id,
    ):
        raise AssertionError("lock unexpectedly acquired")

    assert raised.value is injected
    assert raised.value.errno == error_number
    records = _native_records(caplog)
    assert len(records) == 1
    _assert_common_event_fields(
        _serialized(records[0]),
        operation="OPEN_LOCK_FILE",
        native_errno=error_number,
        errno_name=errno_name,
        safe_path=directory / "calendar-account-1.lock",
        job_id="job-2",
        attempt=3,
        correlation_id=correlation_id,
    )
    serialized = json.dumps(_serialized(records[0]), sort_keys=True)
    assert "SECRET" not in serialized
    assert "event title" not in serialized


def test_native_error_without_errno_serializes_explicit_null_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    injected = OSError("native errno unavailable")

    def fail_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        raise injected

    monkeypatch.setattr(Path, "open", fail_open)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(OSError) as raised, calendar_feed._calendar_lock("account-1"):
        raise AssertionError("lock unexpectedly acquired")

    assert raised.value is injected
    records = _native_records(caplog)
    assert len(records) == 1
    payload = _serialized(records[0])
    assert payload["native_errno"] is None
    assert payload["errno_name"] is None
    assert payload["calendar_job_id"] is None
    assert payload["attempt"] is None


def test_flock_acquire_blocking_error_keeps_existing_application_exception(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    correlation_id = str(uuid.uuid4())
    original_flock = calendar_feed.fcntl.flock

    def fail_acquire(file_descriptor: int, operation: int) -> None:
        if operation == fcntl.LOCK_EX | fcntl.LOCK_NB:
            raise BlockingIOError(errno.EWOULDBLOCK, "refresh already running")
        original_flock(file_descriptor, operation)

    monkeypatch.setattr(calendar_feed.fcntl, "flock", fail_acquire)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(CalendarAlreadyRefreshing) as raised, calendar_feed._calendar_lock(
        "account-1",
        calendar_job_id="job-3",
        attempt=1,
        correlation_id=correlation_id,
    ):
        raise AssertionError("lock unexpectedly acquired")

    assert isinstance(raised.value.__cause__, BlockingIOError)
    assert raised.value.__cause__.errno == errno.EWOULDBLOCK
    records = _native_records(caplog)
    assert len(records) == 1
    _assert_common_event_fields(
        _serialized(records[0]),
        operation="FLOCK_ACQUIRE",
        native_errno=errno.EWOULDBLOCK,
        errno_name=errno.errorcode[errno.EWOULDBLOCK],
        safe_path=directory / "calendar-account-1.lock",
        job_id="job-3",
        attempt=1,
        correlation_id=correlation_id,
    )


def test_flock_acquire_other_oserror_is_reraised_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    correlation_id = str(uuid.uuid4())
    injected = OSError(errno.EPERM, "access token=SECRET")
    original_flock = calendar_feed.fcntl.flock

    def fail_acquire(file_descriptor: int, operation: int) -> None:
        if operation == fcntl.LOCK_EX | fcntl.LOCK_NB:
            raise injected
        original_flock(file_descriptor, operation)

    monkeypatch.setattr(calendar_feed.fcntl, "flock", fail_acquire)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(OSError) as raised, calendar_feed._calendar_lock(
        "account-1",
        calendar_job_id="job-4",
        attempt=4,
        correlation_id=correlation_id,
    ):
        raise AssertionError("lock unexpectedly acquired")

    assert raised.value is injected
    assert raised.value.errno == errno.EPERM
    records = _native_records(caplog)
    assert len(records) == 1
    _assert_common_event_fields(
        _serialized(records[0]),
        operation="FLOCK_ACQUIRE",
        native_errno=errno.EPERM,
        errno_name="EPERM",
        safe_path=directory / "calendar-account-1.lock",
        job_id="job-4",
        attempt=4,
        correlation_id=correlation_id,
    )
    assert "access token=SECRET" not in caplog.text


def test_flock_release_error_is_logged_and_preserves_release_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    correlation_id = str(uuid.uuid4())
    injected = OSError(errno.EIO, "release cookie=SECRET")
    original_flock = calendar_feed.fcntl.flock

    def fail_release(file_descriptor: int, operation: int) -> None:
        if operation == fcntl.LOCK_UN:
            raise injected
        original_flock(file_descriptor, operation)

    monkeypatch.setattr(calendar_feed.fcntl, "flock", fail_release)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(OSError) as raised, calendar_feed._calendar_lock(
        "account-1",
        calendar_job_id="job-5",
        attempt=5,
        correlation_id=correlation_id,
    ):
        pass

    assert raised.value is injected
    records = _native_records(caplog)
    assert len(records) == 1
    _assert_common_event_fields(
        _serialized(records[0]),
        operation="FLOCK_RELEASE",
        native_errno=errno.EIO,
        errno_name="EIO",
        safe_path=directory / "calendar-account-1.lock",
        job_id="job-5",
        attempt=5,
        correlation_id=correlation_id,
    )


def test_flock_release_error_keeps_existing_primary_exception_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    directory = _lock_directory(tmp_path, monkeypatch)
    directory.mkdir()
    release_error = OSError(errno.EIO, "release password=SECRET")
    primary_error = RuntimeError("primary detail must not be logged")
    original_flock = calendar_feed.fcntl.flock

    def fail_release(file_descriptor: int, operation: int) -> None:
        if operation == fcntl.LOCK_UN:
            raise release_error
        original_flock(file_descriptor, operation)

    monkeypatch.setattr(calendar_feed.fcntl, "flock", fail_release)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with pytest.raises(OSError) as raised, calendar_feed._calendar_lock("account-1"):
        raise primary_error

    assert raised.value is release_error
    assert raised.value.__context__ is primary_error
    records = _native_records(caplog)
    assert len(records) == 1
    assert "primary detail must not be logged" not in caplog.text
    assert "password=SECRET" not in caplog.text


def test_calendar_lock_success_has_no_native_error_event(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _lock_directory(tmp_path, monkeypatch)
    caplog.set_level(logging.ERROR, logger="app.services.calendar_feed")

    with calendar_feed._calendar_lock("account-1"):
        pass

    assert _native_records(caplog) == []


def test_calendar_job_native_error_and_job_failure_share_durable_correlation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _lock_directory(tmp_path, monkeypatch)
    correlation_id = str(uuid.uuid4())
    due_at = utcnow() - timedelta(minutes=1)
    with SessionLocal() as db:
        account = Account(imt_username="native-observability.test", display_name="Synthetic")
        db.add(account)
        db.flush()
        db.add(
            CalendarSubscription(
                account_id=account.id,
                encrypted_url="synthetic-envelope",
                url_digest="a" * 64,
                account_hint="synthetic",
                next_refresh_at=due_at,
            )
        )
        job = jobs.enqueue_job(
            db,
            kind="calendar",
            idempotency_key="calendar-native-observability-0001",
            account_id=account.id,
            payload={"due_at": due_at.isoformat()},
            correlation_id=correlation_id,
        )
        job_id = job.id
        db.commit()

    injected = PermissionError(errno.EACCES, "event description=SECRET")

    def fail_mkdir(self: Path, *args: object, **kwargs: object) -> None:  # noqa: ANN001
        raise injected

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)
    caplog.set_level(logging.ERROR)

    assert jobs.process_one("calendar") is True
    native = _native_records(caplog)
    assert len(native) == 1
    native_payload = _serialized(native[0])
    assert native_payload["calendar_job_id"] == job_id
    assert native_payload["attempt"] == 1
    assert native_payload["correlation_id"] == correlation_id
    assert native_payload["operation"] == "CREATE_LOCK_DIRECTORY"
    assert native_payload["native_errno"] == errno.EACCES

    failures = [
        record
        for record in caplog.records
        if getattr(record, "event", None) == "durable_job"
        and record.getMessage() == "durable_job_failed"
    ]
    assert len(failures) == 1
    failure_payload = _serialized(failures[0])
    assert failure_payload["calendar_job_id"] == job_id
    assert failure_payload["correlation_id"] == correlation_id
    assert failure_payload["attempt"] == 1
    assert "event description=SECRET" not in caplog.text

    with SessionLocal() as db:
        persisted = db.get(jobs.DurableJob, job_id)
        assert persisted is not None
        assert persisted.status == "queued"
        assert persisted.attempts == 1
        assert persisted.error_code == "JOB_HANDLER_FAILED"


def test_native_operation_contract_is_explicit_and_complete() -> None:
    assert CALENDAR_SYNC_LOCK_OPERATIONS == (
        "CREATE_LOCK_DIRECTORY",
        "OPEN_LOCK_FILE",
        "FLOCK_ACQUIRE",
        "FLOCK_RELEASE",
    )
