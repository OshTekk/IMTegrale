"""Orchestrate the A–D return only. Host bindings, authentication and locks are external.

No shell, network, timers or direct control of production. The system adapters must be
exclusive, deadline-bounded, cutover-specific and authorize exactly the supplied scope.
All time readings in this core are local monotonic; do not exchange them across hosts.
"""

from dataclasses import dataclass, replace
import math
import re
from types import MappingProxyType
from typing import Mapping


class Refusal(RuntimeError):
    """Gate remains closed. A failure to confirm closing needs immediate escalation."""


@dataclass(frozen=True)
class Unit:
    kind: str
    state: str
    digest: str


@dataclass(frozen=True)
class Snapshot:
    identity: str  # digest of code, runtime, database identity and revision
    units: Mapping[str, Unit]


@dataclass(frozen=True)
class Receipt:
    window: str
    identity: str
    stage: str
    local_tick: float
    pending_timers: frozenset[str] = frozenset()


def sha(value: str) -> bool:
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Refusal(reason)


class Gate:
    """Only restore the stopped prefix, never start an originally inactive/failed unit."""

    def __init__(self, window, initial, paused, order, timers, edge, limit, clock, *, timer_due):
        require(type(window) is str and bool(window), "WINDOW")
        require(sha(initial.identity) and sha(edge), "DIGEST")
        self.base = Snapshot(initial.identity, MappingProxyType(dict(initial.units)))
        self.window, self.edge, self.limit, self.clock = window, edge, limit, clock
        self.paused, self.order, self.timers = tuple(paused), tuple(order), tuple(timers)
        require(callable(timer_due), "TIMER_OBSERVER")
        self._timer_due = timer_due
        self._front_used = False
        require(math.isfinite(self.limit), "DEADLINE")
        require(
            len(set(self.paused)) == len(self.paused)
            and len(set(self.order)) == len(self.order)
            and len(set(self.timers)) == len(self.timers)
            and set(self.paused) == set(self.order) | set(self.timers)
            and not set(self.order).intersection(self.timers)
            and set(self.paused) <= set(self.base.units),
            "STOP_SCOPE",
        )
        for name, unit in self.base.units.items():
            require(unit.state in {"active", "inactive", "failed"} and sha(unit.digest), "INITIAL_STATE")
            require(unit.kind in {"service", "timer", "socket"}, "UNIT_KIND")
            if name in self.paused:
                require(unit.state == "active", "STOP_SCOPE")
                require((name in self.timers) == (unit.kind == "timer"), "TIMER_SCOPE")
        self._time()

    def _time(self):
        now = self.clock()
        require(math.isfinite(now) and now < self.limit, "DEADLINE")
        return now

    def _inspect(self, read, may_be_paused=frozenset()):
        self._time()
        actual = read()
        require(actual.identity == self.base.identity and actual.units.keys() == self.base.units.keys(), "IDENTITY")
        for name, old in self.base.units.items():
            new = actual.units[name]
            require((old.kind, old.digest) == (new.kind, new.digest), "UNIT_DIGEST")
            allowed = {old.state, "inactive"} if name in may_be_paused else {old.state}
            require(new.state in allowed, "UNIT_STATE")
        self._time()
        return Snapshot(actual.identity, MappingProxyType(dict(actual.units)))

    def _unchanged(self, read, pending, expected):
        actual = self._inspect(read, pending)
        require(actual == expected, "UNEXPECTED_TRANSITION")
        return actual

    def _start_one(self, read, start, pending, actual, name):
        self._time()
        start(name)
        units = dict(actual.units)
        units[name] = replace(units[name], state="active")
        return self._unchanged(read, pending, Snapshot(actual.identity, units))

    def _source(self, read, health, pending, expected):
        self._unchanged(read, pending, expected)
        require(health() is True, "SOURCE_HEALTH")
        return self._unchanged(read, pending, expected)

    def _receipt(self, stage, pending_timers=frozenset()):
        return Receipt(self.window, self.base.identity, stage, self._time(), pending_timers)

    def _proof(self, proof, stage):
        require(
            isinstance(proof, Receipt)
            and (proof.window, proof.identity, proof.stage) == (self.window, self.base.identity, stage),
            "RECEIPT_SCOPE",
        )
        require(math.isfinite(proof.local_tick) and 0 <= self._time() - proof.local_tick <= 5, "RECEIPT_EXPIRED")

    def restore(self, read, start, health, *, proven_stopped):
        # The exclusive adapter supplies the verified stop journal for this window.
        require(type(proven_stopped) is tuple and proven_stopped == self.paused[:len(proven_stopped)], "STOP_JOURNAL")
        pending = set(proven_stopped)
        expected = self._inspect(read, pending)
        observed = {name for name in pending if expected.units[name].state == "inactive"}
        require(observed == pending, "STOP_JOURNAL")
        for name in self.order:
            actual = self._unchanged(read, pending, expected)
            pending.discard(name)
            if name in observed:
                expected = self._start_one(read, start, pending, actual, name)
        self._source(read, health, pending, expected)
        return self._receipt("service-only", frozenset(pending))

    def _check_scheduled_timers(self):
        # The authenticated adapter must bind the exact loaded timer and service
        # on the same boot, require waiting with a valid deadline, and project it
        # onto this clock. Raw D-Bus integers/sentinels are not evidence here.
        self._time()
        deadlines = []
        for name in self.timers:
            due = self._timer_due(name)
            require(type(due) is float and math.isfinite(due), "TIMER_NOT_SCHEDULED")
            deadlines.append(due)
        limit = min(deadlines, default=self.limit)
        self._require_timer_deadline(limit)
        return limit

    def _require_timer_deadline(self, deadline):
        require(self._time() < deadline, "TIMER_NOT_SCHEDULED")

    def restore_timers(self, proof, read, start, health, *, timer_safe):
        """Require one checked catch-up decision for each timer that will start."""
        self._proof(proof, "service-only")
        require(type(proof.pending_timers) is frozenset and proof.pending_timers <= set(self.timers), "RECEIPT_SCOPE")
        pending = set(proof.pending_timers)
        actual = self._inspect(read, pending)
        expected = self._source(read, health, pending, actual)
        needs_start = frozenset(name for name in pending if actual.units[name].state == "inactive")
        require(needs_start == proof.pending_timers, "TIMER_JOURNAL")
        require(type(timer_safe) is frozenset and timer_safe == needs_start, "TIMER_CATCHUP_UNCHECKED")
        for name in self.timers:
            actual = self._unchanged(read, pending, expected)
            pending.discard(name)
            if actual.units[name].state == "inactive":
                require(name in needs_start, "TIMER_CATCHUP_UNCHECKED")
                self._proof(proof, "service-only")
                expected = self._start_one(read, start, pending, actual, name)
        self._source(read, health, set(), expected)
        due = self._check_scheduled_timers()
        self._unchanged(read, set(), expected)
        self._require_timer_deadline(due)
        return self._receipt("source-ready")

    def open_front(self, proof, read_edge, health, admit, close, check_front, check_closed,
                   *, confirm_proof=None):
        """Confirm the opening within the original deadline, or verify reclosure."""
        require(confirm_proof is None or callable(confirm_proof), "PROOF_CONFIRMATION")
        require(not self._front_used, "FRONT_ALREADY_ATTEMPTED")
        self._proof(proof, "source-ready")
        require(read_edge() == self.edge, "FRONT_DRIFT")
        require(health() is True, "SOURCE_HEALTH")
        due = self._check_scheduled_timers()
        require(read_edge() == self.edge, "FRONT_DRIFT")
        self._proof(proof, "source-ready")
        self._require_timer_deadline(due)
        self._front_used = True
        try:
            admit()
            require(check_front() is True, "FRONT_POSTCHECK")
            next_due = self._check_scheduled_timers()
            if confirm_proof is not None:
                confirm_proof()
            self._proof(proof, "source-ready")
            # A timer can cross its deadline during the action, then display
            # the next cycle. The new deadline cannot extend this attempt.
            self._require_timer_deadline(min(due, next_due))
        except BaseException:
            try:
                close()
                require(check_closed() is True, "CLOSURE_UNCONFIRMED")
            except Exception:
                raise Refusal("CLOSURE_UNCONFIRMED") from None
            raise
