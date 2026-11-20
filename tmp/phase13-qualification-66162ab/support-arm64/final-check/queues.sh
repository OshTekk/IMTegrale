queue_units() {
    local runtime=$1
    install -m 0644 "$runtime/source/deploy/botnote-job-worker@.service" /etc/systemd/system/
    install -m 0644 "$runtime/source/deploy/botnote-scheduler.service" /etc/systemd/system/
    systemctl daemon-reload
}

queue_stop() {
    systemctl stop botnote-scheduler.service botnote-job-worker@calendar.service botnote-job-worker@outbox.service
    lab_stop_app
}

telegram_calls() {
    grep -c '^POST api.telegram.org /sendMessage$' /run/botnote-lab/portal.log || true
}

queue_candidate_outbox() {
    local start=$SECONDS
    queue_units "$new"
    test "$(telegram_calls)" = 0
    systemctl start botnote-job-worker@outbox.service
    until test "$(sql migrated -c "SELECT status||':'||attempts FROM notification_outbox WHERE idempotency_key='fixture-pending'")" = delivered:1; do
        test "$((SECONDS-start))" -lt 120 || return 1
        sleep 1
    done
    queue_stop
    test "$(telegram_calls)" = 1
    test "$(sql migrated -c "SELECT status||':'||attempts FROM notification_outbox WHERE idempotency_key='fixture-delivered'")" = delivered:0
    printf 'BOTNOTE_0032_OUTBOX_EFFECT_OK synthetic_id=fixture-pending calls=1 seconds=%d\n' "$((SECONDS-start))"
}

queue_reconcile_outbox() {
    test "$(telegram_calls)" = 1
    local delivered_at
    delivered_at=$(sql migrated -c "SELECT delivered_at FROM notification_outbox WHERE idempotency_key='fixture-pending' AND status='delivered' AND attempts=1")
    test -n "$delivered_at"
    for expected in 1 0; do
        test "$(sql restored -v delivered_at="$delivered_at" <<'SQL'
WITH replay AS (
    UPDATE notification_outbox
    SET status='delivered', attempts=1, delivered_at=:'delivered_at'
    WHERE idempotency_key='fixture-pending' AND kind='telegram_new_notes' AND status='pending' AND attempts=0
    RETURNING 1
) SELECT count(*) FROM replay;
SQL
        )" = "$expected"
    done
    printf 'BOTNOTE_OUTBOX_LEDGER_RECONCILED synthetic_id=fixture-pending effects=1 replay_updates=1,0\n'
}

queue_restored_check() {
    local start=$SECONDS
    queue_units "$old"
    # Restrict the compatibility override to the restored 0029 calendar worker.
    install -d -m 0755 /etc/systemd/system/botnote-job-worker@calendar.service.d
    cat > /etc/systemd/system/botnote-job-worker@calendar.service.d/restoration-lock.conf <<'EOF'
[Service]
SupplementaryGroups=botnote-sync-lock
ReadWritePaths=/run/botnote-sync-locks
EOF
    test "$(stat -c '%a:%U:%G' /run/botnote-sync-locks)" = 2770:root:botnote-sync-lock
    systemctl daemon-reload
    systemctl start botnote-sync-worker.service botnote-job-worker@calendar.service botnote-job-worker@outbox.service
    until test "$(sql restored -c "SELECT count(*) FROM durable_jobs WHERE status='succeeded' AND attempts=1 AND idempotency_key IN ('fixture-calendar-queued','sync:phase13-legacy-sync-request')")" = 2; do
        test "$((SECONDS-start))" -lt 120 || return 1
        sleep 1
    done
    test "$(sql restored -c "SELECT status FROM sync_requests WHERE id='phase13-legacy-sync-request'")" = succeeded
    test "$(sql restored -c "SELECT last_status FROM calendar_subscriptions")" = success
    test "$(sql restored -c "SELECT count(*) FROM calendar_events")" = 1
    test "$(grep -c '^GET pass.imt-atlantique.fr /OpDotNet/synthetic-export$' /run/botnote-lab/portal.log)" = 1
    test "$(grep -c '^GET inpass.imt-atlantique.fr /passcal/getics$' /run/botnote-lab/portal.log)" = 1
    test "$(telegram_calls)" = 1
    systemctl start botnote-scheduler.service
    sleep 4
    test "$(telegram_calls)" = 1
    test "$(sql restored -c "SELECT count(*) FROM durable_jobs WHERE status='queued' OR status='running'")" = 0
    sql restored -c "SELECT kind,id,status,attempts,available_at,error_code FROM durable_jobs ORDER BY kind,id"
    sql restored -c "SELECT kind,id,status,attempts,available_at,error_code FROM notification_outbox ORDER BY id"
    cat /run/botnote-lab/portal.log
    test "$((SECONDS-start))" -lt 120
    printf 'BOTNOTE_0029_QUEUES_OK pass_exports=1 calendar_effects=1 telegram_effects_total=1 seconds=%d\n' "$((SECONDS-start))"
    queue_stop
}
