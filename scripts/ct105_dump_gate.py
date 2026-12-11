"""A–D local decision kernel. No evidence collectors or production actions."""

from dataclasses import dataclass
import math
import re


class Refused(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def digest(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


@dataclass(frozen=True)
class Scope:
    window: str
    target: str
    fence: str  # immutable generation from the exclusive maintenance executor
    reserve_edge: float  # beginning of the return reserve, same monotonic clock


@dataclass(frozen=True)
class Sample:
    scope: Scope
    tick: float
    admission_closed: bool
    effects_fenced: bool
    attribution_complete: bool
    writer_sessions: int
    unclassified_sessions: int
    prepared_transactions: int
    active_queue_work: int


@dataclass(frozen=True)
class Completion:
    scope: Scope
    begin_tick: float
    sealed_tick: float  # both processes exited, then ciphertext sealed
    pg_dump_status: int
    age_status: int
    archive_bytes: int
    archive_digest: str


def verify(scope, sample, now):
    """Only an independently authenticated, current sample is admissible."""
    require(type(scope) is Scope and type(scope.window) is str and bool(scope.window)
            and digest(scope.target) and digest(scope.fence), "SCOPE")
    require(type(sample) is Sample and type(sample.scope) is Scope and sample.scope == scope, "SCOPE")
    require(all(type(t) is float and math.isfinite(t)
                for t in (sample.tick, now, scope.reserve_edge)), "CLOCK")
    require(0 <= now - sample.tick <= 3.0 and now < scope.reserve_edge, "CLOCK")
    require(sample.admission_closed is True, "ADMISSION")
    require(sample.effects_fenced is True and sample.attribution_complete is True, "FENCE")
    counters = (sample.writer_sessions, sample.unclassified_sessions,
                sample.prepared_transactions, sample.active_queue_work)
    require(all(type(n) is int and n == 0 for n in counters), "DRAIN_NOT_PROVEN")


class Attempt:
    """One local C-stage attempt; only publish a digest after a second check.

    The caller must provide an authenticated observer and hold the separate
    exclusion and lease continuously. This class has no actuator, no durable
    journal, no evidence of active exclusion, and no restore/admission path.
    """
    def __init__(self, scope):
        self.scope = scope
        self._start = None
        self._ended = False

    def begin(self, before, now):
        require(self._start is None and not self._ended, "ATTEMPT_USED")
        verify(self.scope, before, now)
        self._start = (self.scope, now)

    def complete(self, after, completed, now):
        require(self._start is not None and not self._ended, "ATTEMPT_USED")
        self._ended = True  # invalid final evidence also consumes this local attempt
        scope, tick = self._start
        require(self.scope == scope, "SCOPE")
        verify(scope, after, now)
        require(type(completed) is Completion and type(completed.scope) is Scope
                and completed.scope == scope and type(completed.begin_tick) is float
                and completed.begin_tick == tick, "PIPELINE_SCOPE")
        require(type(completed.sealed_tick) is float and math.isfinite(completed.sealed_tick)
                and tick < completed.sealed_tick < after.tick, "FRESH_FINAL_SAMPLE")
        require(all(type(rc) is int and rc == 0 for rc in
                    (completed.pg_dump_status, completed.age_status)), "PIPELINE_FAILED")
        require(type(completed.archive_bytes) is int and completed.archive_bytes > 0
                and digest(completed.archive_digest), "ARCHIVE_DIGEST")
        return completed.archive_digest
