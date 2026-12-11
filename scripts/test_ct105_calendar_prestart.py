"""Pure fixture tests for conservative prestart refusal."""
import unittest
from ct105_calendar_prestart import can_start


class PrestartTests(unittest.TestCase):
    def setUp(self):
        self.obs = dict(stamp_us=100_000_000, now_us=110_000_000,
                        next_nominal_us=(120_000_000,), exact_conf=True,
                        inactive_no_job=True, clock_bound=True)
        self.budget = 500_000

    def admit(self, **kw):
        return can_start(**(self.obs | kw), start_budget_us=self.budget)

    def test_verified_gap(self):
        self.assertTrue(self.admit())

    def test_overdue_even_with_another_future_schedule(self):
        self.assertFalse(self.admit(next_nominal_us=(105_000_000, 120_000_000)))

    def test_near_boundary_inclusive(self):
        self.assertFalse(self.admit(next_nominal_us=(110_500_000,)))

    def test_unknown_stamp_schedules_clock_or_unit(self):
        for bad in (dict(stamp_us=None), dict(stamp_us=111_000_000),
                    dict(next_nominal_us=()), dict(next_nominal_us=(None,)),
                    dict(exact_conf=False), dict(inactive_no_job=None),
                    dict(clock_bound=False)):
            with self.subTest(bad=bad):
                self.assertFalse(self.admit(**bad))

    def test_budget_must_be_positive_integer(self):
        for bad in (0,-1,True,0.5):
            self.budget=bad
            self.assertFalse(self.admit())
