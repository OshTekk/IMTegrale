"""Tests for the pure observation-to-guard projection."""

import unittest
from ct105_timer_deadline import MAX_U64, deadline


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.name = "botnote-backup.timer"
        self.timer = dict(active="active", sub="waiting", target="botnote-backup.service",
                          next_utc_us=110_000_000, next_mono_us=20_000_000)
        self.service = "inactive"
        self.wall1 = 101_000_000
        self.mono1 = 11_000_000

    def observe(self, binding=None):
        stamps = iter([(100_000_000, 10_000_000), (self.wall1, self.mono1)])
        return deadline(self.name, expected_binding="fixture",
                        binding=binding or (lambda: "fixture"),
                        capture=lambda: {self.name: {"timer": self.timer, "service": self.service}},
                        clocks=lambda: next(stamps))

    def test_calendar_bound_is_conservative(self):
        self.assertEqual(self.observe(), 19.0)

    def test_monotonic_only(self):
        self.timer["next_utc_us"] = MAX_U64
        self.assertEqual(self.observe(), 20.0)

    def test_due_on_either_clock_rejects_even_when_other_has_future(self):
        self.timer["next_mono_us"] = self.mono1
        self.assertIsNone(self.observe())

    def test_elapsed_undefined_sentinel_and_bad_value(self):
        for value in (0, MAX_U64, True, float(MAX_U64), "123"):
            with self.subTest(value=value):
                self.timer.update(next_mono_us=0, next_utc_us=value)
                self.assertIsNone(self.observe())
        self.timer.update(next_utc_us=110_000_000, sub="elapsed")
        self.assertIsNone(self.observe())

    def test_service_unknown_or_running_and_wrong_target(self):
        for state in (None, "active", "activating"):
            with self.subTest(state=state):
                self.service = state
                self.assertIsNone(self.observe())
        self.service = "failed"
        self.assertEqual(self.observe(), 19.0)
        self.timer["target"] = "different.service"
        self.assertIsNone(self.observe())

    def test_clock_jump_long_read_and_boot_drift(self):
        self.wall1 += 50_000
        self.assertIsNone(self.observe())
        self.wall1, self.mono1 = 103_000_000, 13_000_000
        self.assertIsNone(self.observe())
        stamps = iter(["fixture", "different"])
        self.assertIsNone(self.observe(lambda: next(stamps)))
