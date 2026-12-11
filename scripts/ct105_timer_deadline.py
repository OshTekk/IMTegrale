"""Non-actuating projection for the timer return gate; no SSH or systemd adapter here."""

TASKS = {
    f"botnote-{topic}.timer": f"botnote-{topic}.service"
    for topic in ("backup", "restore-test", "worker", "operations-check")
}
MAX_U64 = (1 << 64) - 1


def deadline(name, *, expected_binding, binding, capture, clocks):
    """Project a same-host, read-only capture to the guard's monotonic clock.

    The caller must pin the target and boot in binding(), use integer local
    realtime/monotonic microseconds, and produce two equal observations of the
    exact loaded units (with no pending reload). No use across hosts or time
    namespaces; equality is only a sampled observation. Missing means refusal.
    """
    if name not in TASKS or expected_binding is None:
        return None
    wall0, mono0 = clocks()
    if binding() != expected_binding:
        return None
    pair = capture().get(name)
    if pair is None or binding() != expected_binding:
        return None
    wall1, mono1 = clocks()
    if not (0 <= mono1 - mono0 <= 2_000_000 and 0 <= wall1 - wall0 <= 2_000_000
            and abs((wall1 - wall0) - (mono1 - mono0)) <= 20_000):
        return None
    timer = pair.get("timer")
    if timer is None or pair.get("service") not in {"inactive", "failed"}:
        return None
    if (timer.get("active"), timer.get("sub"), timer.get("target")) != (
        "active", "waiting", TASKS[name],
    ):
        return None
    real, mono = timer.get("next_utc_us"), timer.get("next_mono_us")
    if any(type(x) is not int or not 0 <= x <= MAX_U64 for x in (real, mono)):
        return None
    # Earliest bound: the first monotonic sample and last wall sample bracket
    # the reads. A disappeared deadline is 0 or the exact UINT64_MAX sentinel.
    values = []
    if mono not in (0, MAX_U64):
        values.append(mono)
    if real not in (0, MAX_U64):
        values.append(mono0 + real - wall1)
    if not values or min(values) <= mono1:
        return None
    return min(values) / 1_000_000
