"""Conservative eligibility predicate for persistent calendar timers only.

No iters over real systemd, jobs or files. False means no start; true does
not authorize actuation, override a scope, or cover monotonic timer policy.
"""


def can_start(*, stamp_us, now_us, next_nominal_us, exact_conf,
              inactive_no_job, clock_bound, start_budget_us):
    """Require every calendar's first nominal deadline since the durable stamp.

    Same trusted boot/clock and unchanged effective timer config, stopped loaded
    timer and idle target with no queued job, and strictly positive worst-case
    bound through effective start (including clock uncertainty) are caller
    attestations. No estimate from an already jittered NextElapse is sufficient.
    Unknown/incomplete calendar analysis, including non-calendar triggers,
    must be refused by the caller. Never edit the timer stamp.
    """
    if not (exact_conf is True and inactive_no_job is True and clock_bound is True):
        return False
    if any(type(x) is not int for x in (stamp_us, now_us, start_budget_us)):
        return False
    if not (0 < stamp_us <= now_us and 0 < start_budget_us):
        return False
    return (type(next_nominal_us) is tuple and bool(next_nominal_us)
            and all(type(t) is int and t > now_us + start_budget_us
                    for t in next_nominal_us))
