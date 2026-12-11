from dataclasses import replace
import unittest

from ct105_dump_gate import Attempt, Completion, Refused, Sample, Scope, verify


class DumpGateTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope("fixture", "a" * 64, "b" * 64, 30.0)
        self.initial = Sample(self.scope, 10.0, True, True, True, 0, 0, 0, 0)
        self.pipeline = Completion(self.scope, 11.0, 20.0, 0, 0, 800, "e"*64)

    def test_only_exact_fresh_complete_drained_precondition(self):
        verify(self.scope, self.initial, 11.0)

    def test_drained_queues_do_not_hide_existing_writer(self):
        with self.assertRaisesRegex(Refused, "DRAIN"):
            verify(self.scope, replace(self.initial, writer_sessions=1), 11.0)

    def test_no_session_but_prepared_work_and_unknown_role(self):
        for state in (dict(prepared_transactions=1), dict(unclassified_sessions=1),
                      dict(active_queue_work=1), dict(writer_sessions=False)):
            with self.subTest(state=state), self.assertRaisesRegex(Refused, "DRAIN"):
                verify(self.scope, replace(self.initial, **state), 11.0)

    def test_requires_external_evidence_not_just_counts(self):
        for state in (dict(admission_closed=False), dict(effects_fenced=None),
                      dict(attribution_complete=False)):
            with self.subTest(state=state), self.assertRaises(Refused):
                verify(self.scope, replace(self.initial, **state), 11.0)

    def test_identity_change_and_reserve_are_rejected(self):
        for scope in (replace(self.scope, target="c"*64), replace(self.scope, fence="d"*64),
                      replace(self.scope, window="new")):
            with self.assertRaisesRegex(Refused, "SCOPE"):
                verify(scope, self.initial, 11.0)
        for t in (9.0, 14.0, 30.0, float("nan")):
            with self.assertRaisesRegex(Refused, "CLOCK"):
                verify(self.scope, self.initial, t)
        with self.assertRaisesRegex(Refused, "CLOCK"):
            verify(self.scope, replace(self.initial, tick=29.0), 30.0)

    def arm(self):
        a = Attempt(self.scope)
        a.begin(self.initial, 11.0)
        return a

    def test_completion_must_recheck_conditions_before_reserve(self):
        done = replace(self.initial, tick=21.0)
        self.assertEqual(self.arm().complete(done, self.pipeline, 21.5), "e"*64)
        with self.assertRaisesRegex(Refused, "DRAIN"):
            self.arm().complete(replace(done, prepared_transactions=1), self.pipeline, 21.5)
        with self.assertRaisesRegex(Refused, "FRESH_FINAL_SAMPLE"):
            self.arm().complete(self.initial, self.pipeline, 11.0)
        with self.assertRaisesRegex(Refused, "ARCHIVE_DIGEST"):
            self.arm().complete(done, replace(self.pipeline, archive_digest="unknown"), 21.5)

    def test_no_completion_without_begin_or_with_failed_final(self):
        done = replace(self.initial, tick=21.0)
        with self.assertRaisesRegex(Refused, "ATTEMPT_USED"):
            Attempt(self.scope).complete(done, self.pipeline, 21.5)
        attempt = self.arm()
        with self.assertRaisesRegex(Refused, "ATTEMPT_USED"):
            attempt.begin(self.initial, 11.0)
        with self.assertRaisesRegex(Refused, "FENCE"):
            attempt.complete(replace(done, effects_fenced=False), self.pipeline, 21.5)
        with self.assertRaisesRegex(Refused, "ATTEMPT_USED"):
            attempt.complete(done, self.pipeline, 21.5)

    def test_completed_attempt_cannot_be_rebound_to_a_new_fence(self):
        attempt = self.arm()
        attempt.scope = replace(self.scope, fence="d"*64)
        done = replace(self.initial, scope=attempt.scope, tick=21.0)
        with self.assertRaisesRegex(Refused, "SCOPE"):
            attempt.complete(done, self.pipeline, 21.5)


    def test_requires_post_seal_sample_both_exits_and_exact_attempt(self):
        for receipt, reason in (
            (replace(self.pipeline, sealed_tick=21.0), "FRESH_FINAL_SAMPLE"),
            (replace(self.pipeline, sealed_tick=22.0), "FRESH_FINAL_SAMPLE"),
            (replace(self.pipeline, pg_dump_status=2), "PIPELINE_FAILED"),
            (replace(self.pipeline, age_status=False), "PIPELINE_FAILED"),
            (replace(self.pipeline, begin_tick=11.01), "PIPELINE_SCOPE"),
            (replace(self.pipeline, archive_bytes=0), "ARCHIVE_DIGEST"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(Refused, reason):
                self.arm().complete(replace(self.initial, tick=21.0), receipt, 21.5)
