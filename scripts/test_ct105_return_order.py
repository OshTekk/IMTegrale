"""Fake services and fake clock: no subprocess, network or production target."""
from dataclasses import replace
import unittest

from ct105_return_order import Gate, Refusal, Snapshot, Unit


def fixture_unit(kind, state):
    return Unit(kind, state, "a" * 64)


class Lab:
    def __init__(self):
        self.now = 12.0
        self.actions = []
        self.due = {"backup-timer": 50.0, "ops-timer": 60.0}
        self.ready = True
        self.front_healthy = True
        self.source = "f" * 64
        self.edge = "a" * 64
        self.units = {
            "web": fixture_unit("service", "active"),
            "scheduler": fixture_unit("service", "active"),
            "worker": fixture_unit("service", "active"),
            "backup-timer": fixture_unit("timer", "active"),
            "ops-timer": fixture_unit("timer", "active"),
            "ops-job": fixture_unit("service", "failed"),
            "backup-job": fixture_unit("service", "failed"),
            "legacy": fixture_unit("service", "inactive"),
        }
        self.initial = self.read()
        self.paused = ("web", "worker", "scheduler", "backup-timer", "ops-timer")
        self.start_hook = lambda name: None
        self.observe_hook = lambda: None
        self.checkpoint = ""
        self.open = False

    def read(self):
        return Snapshot(self.source, dict(self.units))

    def pause_prefix(self, length):
        for name in self.paused[:length]:
            self.units[name] = replace(self.units[name], state="inactive")

    def start(self, name):
        self.actions.append(("start", name))
        assert not self.open, "unsafe start after admission"
        self.start_hook(name)
        self.units[name] = replace(self.units[name], state="active")

    def health(self):
        self.actions.append(("health", "source"))
        return self.ready

    def read_edge(self):
        self.observe_hook()
        return self.edge

    def check_front(self):
        return self.front_healthy

    def admit(self):
        self.actions.append(("edge", "open"))
        self.open = True

    def close(self):
        self.actions.append(("edge", "close"))
        self.open = False

    def clock(self):
        return self.now


class ReturnTests(unittest.TestCase):
    def stack(self, limit=30.0):
        lab = Lab()
        gate = Gate("fixture-window", lab.initial, lab.paused, ("web", "worker", "scheduler"),
                    ("backup-timer", "ops-timer"), lab.edge, limit, lab.clock, timer_due=lambda name: lab.due[name])
        return lab, gate

    def arm(self, lab, gate, prefix=5):
        lab.pause_prefix(prefix)
        return gate.restore(lab.read, lab.start, lab.health, proven_stopped=lab.paused[:prefix])

    def test_every_prefix(self):
        for count in range(6):
            with self.subTest(count=count):
                l,g=self.stack()
                r=self.arm(l,g,prefix=count)
                self.assertEqual([x[1] for x in l.actions if x[0]=="start"],
                                 [x for x in (*l.paused[:count],) if not x.endswith("-timer")])
                self.assertEqual(l.open,False)
                self.assertFalse(any(x[1]=="backup-job" for x in l.actions))
                self.assertFalse(any(x[1]=="legacy" for x in l.actions))
                self.assertEqual(r.window,"fixture-window")

    def test_timer_is_a_distinct_gate(self):
        l,g=self.stack()
        r=self.arm(l,g)
        self.assertEqual(l.units["backup-timer"].state,"inactive")
        with self.assertRaises(Refusal):
            g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset())
        self.assertFalse(l.open)
        g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        self.assertEqual(l.units["backup-job"].state,"failed")
        self.assertEqual(l.units["backup-timer"].state,"active")
        self.assertEqual(l.units["ops-timer"].state,"active")

    def test_no_receipt_means_no_admission(self):
        l,g=self.stack()
        with self.assertRaises(Refusal):
            g.open_front(None,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertEqual(l.actions,[])

    def test_proof_from_different_window_does_not_open(self):
        l,g=self.stack()
        r=replace(self.arm(l,g),window="old")
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)

    def test_ready_but_needs_permission_for_timer(self):
        l,g=self.stack()
        r=self.arm(l,g)
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)

    def test_front_has_fresh_source_health_and_byte_identity(self):
        l,g=self.stack()
        r=self.arm(l,g)
        r=g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertEqual(l.actions[-2:],[("health","source"),("edge","open")])

    def test_front_postcheck_failure_closes(self):
        l,g=self.stack()
        r=self.arm(l,g)
        r=g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        l.front_healthy=False
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)
        self.assertEqual(l.actions[-2:],[("edge","open"),("edge","close")])

    def test_inventory_drift_before_mutation(self):
        l,g=self.stack()
        l.units["backup-job"]=replace(l.units["backup-job"],state="inactive")
        with self.assertRaises(Refusal): self.arm(l,g)
        self.assertEqual(l.actions,[])

    def test_unintended_unit_activated_by_dependency(self):
        l,g=self.stack()
        def bad_start(_):
            l.units["legacy"]=replace(l.units["legacy"],state="active")
        l.start_hook=bad_start
        with self.assertRaises(Refusal): self.arm(l,g)
        self.assertEqual(l.actions,[("start","web")])

    def test_deadline_crossed_mid_return(self):
        l,g=self.stack()
        l.start_hook=lambda _: setattr(l,"now",33)
        with self.assertRaises(Refusal): self.arm(l,g)
        self.assertEqual(l.actions,[("start","web")])

    def test_unhealthy_source_cannot_issue_receipt(self):
        l,g=self.stack()
        l.ready=False
        with self.assertRaises(Refusal): self.arm(l,g)
        self.assertFalse(l.open)

    def test_source_can_drift_when_rearming_timer(self):
        l,g=self.stack()
        r=self.arm(l,g)
        l.start_hook=lambda _: l.units.update({"backup-job":fixture_unit("service","active")})
        with self.assertRaises(Refusal):
            g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        self.assertFalse(l.open)

    def test_freshness_enforced_even_before_global_deadline(self):
        l,g=self.stack()
        r=self.arm(l,g)
        r=g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        l.now+=6
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)

    def test_health_loss_after_valid_source_return(self):
        l,g=self.stack()
        r=g.restore_timers(self.arm(l,g),l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        l.ready=False
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)

    def test_config_changed_during_health(self):
        l,g=self.stack()
        r=g.restore_timers(self.arm(l,g),l.read,l.start,l.health,timer_safe=frozenset({"backup-timer","ops-timer"}))
        def change():
            l.edge="b"*64
            return True
        with self.assertRaises(Refusal):
            g.open_front(r,l.read_edge,change,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertFalse(l.open)


    def test_partial_timer_permission_starts_neither(self):
        l,g=self.stack()
        r=self.arm(l,g)
        with self.assertRaisesRegex(Refusal,"TIMER_CATCHUP_UNCHECKED"):
            g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer"}))
        self.assertEqual(l.units["backup-timer"].state,"inactive")
        self.assertEqual(l.units["ops-timer"].state,"inactive")

    def test_already_running_timers_are_not_started_again(self):
        l,g=self.stack()
        r=self.arm(l,g,prefix=3)
        g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset())
        self.assertEqual([x for x in l.actions if x[0]=="start"],
                         [("start","web"),("start","worker"),("start","scheduler")])

    def test_front_cannot_replay_receipt_within_window(self):
        l,g=self.stack()
        r=g.restore_timers(self.arm(l,g),l.read,l.start,l.health,
                           timer_safe=frozenset({"backup-timer","ops-timer"}))
        g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        with self.assertRaisesRegex(Refusal,"FRONT_ALREADY_ATTEMPTED"):
            g.open_front(r,l.read_edge,l.health,l.admit,l.close,l.check_front,lambda: not l.open)
        self.assertEqual(l.actions.count(("edge","open")),1)

    def test_dependency_can_never_start_timer_early(self):
        l,g=self.stack()
        def bad_start(_):
            l.units["backup-timer"]=replace(l.units["backup-timer"],state="active")
        l.start_hook=bad_start
        with self.assertRaisesRegex(Refusal,"UNEXPECTED_TRANSITION"):
            self.arm(l,g)
        self.assertEqual(l.actions,[("start","web")])


    def test_digest_is_insufficient_without_ordered_stop_journal(self):
        l,g=self.stack()
        l.units["worker"]=replace(l.units["worker"],state="inactive")
        with self.assertRaisesRegex(Refusal,"STOP_JOURNAL"):
            g.restore(l.read,l.start,l.health,proven_stopped=("worker",))
        self.assertEqual(l.actions,[])

    def test_journal_must_match_observed_stops(self):
        l,g=self.stack()
        with self.assertRaisesRegex(Refusal,"STOP_JOURNAL"):
            g.restore(l.read,l.start,l.health,proven_stopped=("web",))
        self.assertEqual(l.actions,[])

    def test_closed_must_be_observed_even_when_close_returns(self):
        l,g=self.stack()
        r=g.restore_timers(self.arm(l,g),l.read,l.start,l.health,
                           timer_safe=frozenset({"backup-timer","ops-timer"}))
        l.front_healthy=False
        with self.assertRaisesRegex(Refusal,"CLOSURE_UNCONFIRMED"):
            g.open_front(r,l.read_edge,l.health,l.admit,lambda: None,l.check_front,lambda: not l.open)
        self.assertTrue(l.open)  # System adapter failed; demanding an alarm, not claiming closed.

    def test_reject_timer_change_between_source_stages(self):
        l,g=self.stack()
        r=self.arm(l,g)
        l.units["ops-timer"]=replace(l.units["ops-timer"],state="active")
        with self.assertRaisesRegex(Refusal,"TIMER_JOURNAL"):
            g.restore_timers(r,l.read,l.start,l.health,timer_safe=frozenset({"backup-timer"}))
        self.assertFalse(any(x[1]=="backup-timer" for x in l.actions))

    def test_active_timer_without_deadline_must_not_release_source(self):
        for value in (None, float('inf'), float('nan'), True, 12.0, 10.0, (1 << 64) - 1):
            with self.subTest(value=value):
                l, g = self.stack()
                l.due["ops-timer"] = value
                with self.assertRaisesRegex(Refusal, "TIMER_NOT_SCHEDULED"):
                    g.restore_timers(self.arm(l, g), l.read, l.start, l.health,
                                     timer_safe=frozenset({"backup-timer", "ops-timer"}))
                self.assertFalse(l.open)

    def test_timer_without_deadline_after_health_must_not_open_front(self):
        l, g = self.stack()
        r = g.restore_timers(self.arm(l, g), l.read, l.start, l.health,
                             timer_safe=frozenset({"backup-timer", "ops-timer"}))

        def health():
            l.due["backup-timer"] = None
            return l.health()

        with self.assertRaisesRegex(Refusal, "TIMER_NOT_SCHEDULED"):
            g.open_front(r, l.read_edge, health, l.admit, l.close,
                         l.check_front, lambda: not l.open)
        self.assertNotIn(("edge", "open"), l.actions)

    def test_deadline_lost_while_opening_closes_front_again(self):
        l, g = self.stack()
        r = g.restore_timers(self.arm(l, g), l.read, l.start, l.health,
                             timer_safe=frozenset({"backup-timer", "ops-timer"}))

        def admit():
            l.admit()
            l.due["ops-timer"] = None

        with self.assertRaisesRegex(Refusal, "TIMER_NOT_SCHEDULED"):
            g.open_front(r, l.read_edge, l.health, admit, l.close,
                         l.check_front, lambda: not l.open)
        self.assertFalse(l.open)
        self.assertEqual(l.actions[-2:], [("edge", "open"), ("edge", "close")])

    def test_deadline_expires_during_last_edge_read(self):
        l, g = self.stack()
        l.due["ops-timer"] = 13.0
        r = g.restore_timers(self.arm(l, g), l.read, l.start, l.health,
                             timer_safe=frozenset({"backup-timer", "ops-timer"}))
        reads = 0

        def edge():
            nonlocal reads
            reads += 1
            if reads == 2:
                l.now = 13.0
            return l.read_edge()

        with self.assertRaisesRegex(Refusal, "TIMER_NOT_SCHEDULED"):
            g.open_front(r, edge, l.health, l.admit, l.close,
                         l.check_front, lambda: not l.open)
        self.assertNotIn(("edge", "open"), l.actions)


    def test_expired_preopen_deadline_is_not_replaced_by_next_cycle(self):
        l, g = self.stack()
        l.due["ops-timer"] = 13.0
        r = g.restore_timers(self.arm(l, g), l.read, l.start, l.health,
                             timer_safe=frozenset({"backup-timer", "ops-timer"}))

        def postcheck():
            l.now = 13.0
            l.due["ops-timer"] = 65.0
            return True

        with self.assertRaisesRegex(Refusal, "TIMER_NOT_SCHEDULED"):
            g.open_front(r, l.read_edge, l.health, l.admit, l.close,
                         postcheck, lambda: not l.open)
        self.assertFalse(l.open)
        self.assertEqual(l.actions[-2:], [("edge", "open"), ("edge", "close")])
