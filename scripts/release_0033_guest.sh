#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
test "$(hostname)" = botnote-0033-lab
test "$(ps -p 1 -o comm=)" = systemd
test "$(ls -1 /sys/class/net)" = lo
test -z "$(ip -4 route show table main)$(ip -6 route show table main)"
test -z "$(pg_lsclusters --no-header)"
unset BOTNOTE_ACADEMIC_ARCHIVE_DIR BOTNOTE_ACADEMIC_ARCHIVE_RECIPIENT

media=$PWD
cd /opt/botnote-lab
old=/opt/botnote-lab/0029
new=/opt/botnote-lab/0033
pg=/usr/lib/postgresql/15/bin
root=$(mktemp -d /run/botnote-pg.XXXXXX)
chown postgres:postgres "$root"
source "$media/services.sh"
source "$media/queues.sh"
source "$media/assertions.sh"

writers=(botnote-web.socket botnote-web.service botnote-sync-worker.service
    botnote-job-worker@calendar.service botnote-job-worker@outbox.service botnote-scheduler.service
    botnote-worker.timer botnote-worker.service botnote-backup.timer botnote-backup.service
    botnote-restore-test.timer botnote-restore-test.service botnote-operations-check.timer botnote-operations-check.service)

pguser() { runuser -u postgres -- "$@"; }

within_restore_budget() {
    (( SECONDS - $1 < 120 ))
}

stop_writers() {
    local unit
    local loaded=()
    for unit in "${writers[@]}"; do
        if test "$(systemctl show "$unit" -p LoadState --value)" = loaded; then
            loaded+=("$unit")
        fi
    done
    if (( ${#loaded[@]} )); then systemctl stop "${loaded[@]}" || return 1; fi
    for unit in "${writers[@]}"; do
        case "$(systemctl show "$unit" -p ActiveState --value)" in
            inactive|failed) ;;
            *) return 1 ;;
        esac
    done
}

stop_cluster() {
    local data="$root/$1/data"
    if test -f "$data/postmaster.pid"; then
        pguser "$pg/pg_ctl" -D "$data" -m fast -w stop >/dev/null || return 1
    fi
    test ! -f "$data/postmaster.pid"
}

cleanup() {
    local status=$? cluster
    trap - EXIT
    if (( status != 0 )); then
        journalctl -u botnote-web.service -u botnote-sync-worker.service -u botnote-lab-portal.service --no-pager -n 35
    fi
    stop_writers || status=1
    if test "$(systemctl show botnote-lab-portal.service -p LoadState --value)" = loaded; then
        systemctl stop botnote-lab-portal.service || status=1
    fi
    for cluster in witness migrated restored; do stop_cluster "$cluster" || status=1; done
    if (( status == 0 )); then
        test -z "$(systemctl list-unit-files --no-legend 'actions.runner.*')"
        rm -rf -- "$root" /run/botnote-lab /etc/credstore /etc/botnote /qualify /opt/botnote
        echo BOTNOTE_0033_CLEANUP
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

make_cluster() {
    local directory="$root/$1"
    install -d -o postgres -g postgres -m 0700 "$directory" "$directory/socket"
    pguser "$pg/initdb" --auth=peer --no-locale --encoding=UTF8 -D "$directory/data" >/dev/null
    pguser "$pg/pg_ctl" -D "$directory/data" -l "$directory/server.log" \
        -o "-c listen_addresses='' -c unix_socket_directories=$directory/socket -c unix_socket_permissions=0700" \
        -w start >/dev/null
    pguser "$pg/createuser" -h "$directory/socket" botnote
    pguser "$pg/createdb" -h "$directory/socket" botnote_test
    test "$(sql "$1" -c "SELECT bool_and(type='local' AND auth_method='peer' AND error IS NULL) FROM pg_hba_file_rules WHERE type='local'")" = t
    test "$(sql "$1" -c 'SHOW listen_addresses')" = ''
}

sql() {
    local cluster=$1
    shift
    pguser "$pg/psql" -XqAt -v ON_ERROR_STOP=1 -h "$root/$cluster/socket" -d botnote_test "$@"
}

as_migrator() {
    local runtime=$1 cluster=$2 command=$3
    shift 3
    pguser env BOTNOTE_ENVIRONMENT=test "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/$cluster/socket" \
        "$runtime/runtime/bin/$command" "$@"
}

migrate() (
    cd "$1/source"
    timeout 120 runuser -u postgres -- env BOTNOTE_ENVIRONMENT=test \
        "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/$2/socket" \
        "$1/runtime/bin/alembic" upgrade "$3"
    test "$(sql "$2" -c 'SELECT version_num FROM alembic_version')" = "$3"
)

prepare_roles() {
    local runtime=$1 cluster=$2
    sql "$cluster" -c 'GRANT CONNECT ON DATABASE botnote_test TO botnote'
    sql "$cluster" -c 'GRANT USAGE ON SCHEMA public TO botnote'
    sql "$cluster" -c 'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO botnote'
    sql "$cluster" -c 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO botnote'
    sql "$cluster" -f "$runtime/source/deploy/security/provision-sync-postgres-role.sql"
}

select_release() {
    local runtime=$1 cluster=$2 revision=$3
    stop_writers
    if test "$revision" = 0029; then rm -f /etc/systemd/system/botnote-web.socket; fi
    prepare_roles "$runtime" "$cluster"
    queue_units "$runtime"
    lab_web "$runtime" "$cluster" "$revision"
    test "$(readlink /opt/botnote/current)" = "$runtime/source"
    test "$(readlink /opt/botnote/runtime)" = "$runtime/runtime"
    local units=(botnote-web.service botnote-sync-worker.service botnote-job-worker@calendar.service botnote-scheduler.service)
    if test "$revision" = 0033; then units+=(botnote-web.socket); fi
    systemd-analyze verify "${units[@]}"
}

assert_quiet() {
    test "$(sql "$1" -c "SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()")" = 0
}

fingerprint() {
    pguser "$pg/pg_dump" -h "$root/$1/socket" -d botnote_test --no-owner --no-privileges \
        --restrict-key=BotnoteSynthetic | sha256sum | cut -d ' ' -f 1
}

sequence() { sql "$1" -c 'SELECT last_value,is_called FROM pass_system_state_id_seq'; }
identifier() { sql "$1" -c 'SELECT system_identifier FROM pg_control_system()'; }

restore() {
    make_cluster "$1"
    test "$(identifier "$1")" != "$witness_id"
    sha256sum --status -c "$root/dump.sha256"
    age --decrypt -i "$root/identity" "$root/dump.encrypted" |
        pguser "$pg/pg_restore" --single-transaction --exit-on-error --no-acl \
            -h "$root/$1/socket" -d botnote_test
    test "$(sql "$1" -c 'SELECT version_num FROM alembic_version')" = 0029
    test "$(sequence "$1")" = "$witness_sequence"
    test "$(sql "$1" -c "SELECT to_regclass('academic_imports') IS NULL AND to_regclass('academic_changes') IS NULL AND to_regclass('taf_preferences') IS NULL")" = t
}

make_cluster witness
migrate "$old" witness 0029
as_migrator "$old" witness python - <<'PY'
from app.database import SessionLocal
from app.models import Account, Note
from app.models_operations import DurableJob, NotificationOutbox

with SessionLocal.begin() as db:
    account = Account(id="phase13-synthetic-account", imt_username="fixture@example.test", display_name="Fixture")
    db.add(account)
    db.flush()
    db.add(Note(id="phase13-synthetic-note", account_id=account.id, source="pass",
                source_key="fixture-1", ue_code="FIX101", raw_label="Fixture", raw_score=14))
    for kind in ("calendar", "sync"):
        db.add(DurableJob(account_id=account.id, kind=kind, status="queued", idempotency_key=f"fixture-{kind}-queued"))
    for status in ("pending", "delivered"):
        db.add(NotificationOutbox(account_id=account.id, kind="telegram_new_notes", status=status,
                                  idempotency_key=f"fixture-{status}"))
PY
lab_prepare
select_release "$old" witness 0029
"$old/runtime/bin/python" "$media/app-client.py" baseline "$root/witness/socket"
stop_writers
chmod 0700 "$root/witness/socket"
assert_quiet witness
source /etc/botnote/botnote.env
BOTNOTE_CREDENTIAL_KEY="$BOTNOTE_CREDENTIAL_KEY" as_migrator "$old" witness python - < "$media/seed-queues.py"
unset BOTNOTE_CREDENTIAL_KEY
witness_id=$(identifier witness)
witness_hash=$(fingerprint witness)
witness_sequence=$(sequence witness)
age-keygen -o "$root/identity" 2>/dev/null
pguser "$pg/pg_dump" -Fc -h "$root/witness/socket" -d botnote_test |
    age --encrypt -r "$(age-keygen -y "$root/identity")" -o "$root/dump.encrypted"
sha256sum "$root/dump.encrypted" > "$root/dump.sha256"
cat "$root/dump.sha256"
restore restored
restored_hash=$(fingerprint restored)
stop_cluster restored
rm -rf -- "$root/restored"
echo 'BOTNOTE_0033_WITNESS 0029'

ready() {
    "$new/runtime/bin/python" - "$1" <<'PY'
import sys
import requests

with requests.Session() as session:
    session.trust_env = False
    root = "/etc/botnote/mtls"
    session.verify = f"{root}/ca.crt"
    session.cert = (f"{root}/client.crt", f"{root}/client.key")
    response = session.get("https://imtegrale.test:8443/health/ready", timeout=5)
    assert response.status_code == int(sys.argv[1]), response.status_code
PY
}

activate_candidate() {
    local scenario=$1 unit pid environment
    select_release "$new" migrated 0033
    "$new/runtime/bin/python" "$media/app-client.py" candidate "$root/migrated/socket" "$scenario"
    test "$(sql migrated -c 'SELECT count(*) > 0 FROM academic_imports')" = t
    systemctl start botnote-sync-worker.service
    ready 200
    for unit in botnote-web.service botnote-sync-worker.service; do
        pid=$(systemctl show "$unit" -p MainPID --value)
        test "$pid" -gt 0
        environment=$(tr '\0' '\n' < "/proc/$pid/environ")
        case "$environment" in
            *BOTNOTE_ACADEMIC_ARCHIVE_DIR=*|*BOTNOTE_ACADEMIC_ARCHIVE_RECIPIENT=*) return 1 ;;
        esac
    done
}

sync_heartbeat() {
    sql migrated -c "SELECT seen_at FROM runtime_heartbeats WHERE component='sync' AND state IN ('starting','ok')"
}

worker_loss_fail() {
    printf 'BOTNOTE_ASSERT_FAIL id=worker_loss.%s\n' "$1" >&2
    exit 1
}

worker_loss() {
    local unit=botnote-sync-worker.service worker current state heartbeat observed deadline

    # Type=simple can report the unit started before the worker publishes its first heartbeat.
    deadline=$((SECONDS + 15))
    while :; do
        heartbeat=$(sync_heartbeat) || worker_loss_fail heartbeat_before_stop_read
        if [[ -n $heartbeat ]]; then break; fi
        if (( SECONDS >= deadline )); then
            worker_loss_fail heartbeat_before_stop_missing
        fi
        sleep 1
    done

    worker=$(systemctl show "$unit" -p MainPID --value) || worker_loss_fail main_pid
    [[ $worker =~ ^[1-9][0-9]*$ ]] || worker_loss_fail main_pid
    systemctl kill -s SIGSTOP "$unit" || worker_loss_fail signal_stop
    deadline=$((SECONDS + 5))
    while :; do
        state=$(ps -o stat= -p "$worker") || worker_loss_fail process_state_read
        if [[ $state =~ ^[[:space:]]*T ]]; then break; fi
        if (( SECONDS >= deadline )); then
            worker_loss_fail process_not_stopped
        fi
        sleep 0.1
    done

    # Read again after the stop in case a heartbeat was committed during signal delivery.
    heartbeat=$(sync_heartbeat) || worker_loss_fail heartbeat_after_stop_read
    [[ -n $heartbeat ]] || worker_loss_fail heartbeat_after_stop_missing
    sleep 35
    observed=$(sync_heartbeat) || worker_loss_fail heartbeat_after_observation_read
    [[ -n $observed ]] || worker_loss_fail heartbeat_after_observation_missing
    [[ $observed == "$heartbeat" ]] || worker_loss_fail heartbeat_advanced
    current=$(systemctl show "$unit" -p MainPID --value) || worker_loss_fail main_pid
    [[ $current == "$worker" ]] || worker_loss_fail main_pid_changed
    state=$(ps -o stat= -p "$worker") || worker_loss_fail process_state_read
    [[ $state =~ ^[[:space:]]*T ]] || worker_loss_fail process_not_stopped
    systemctl kill -s SIGKILL "$unit" || worker_loss_fail signal_kill
}

rollback() {
    local scenario=$1 started=$2 queues_started queues_seconds restore_seconds
    stop_writers
    stop_cluster migrated
    restore restored
    test "$(fingerprint restored)" = "$restored_hash"
    select_release "$old" restored 0029
    "$old/runtime/bin/python" "$media/app-client.py" restored "$root/restored/socket"
    : > /run/botnote-lab/portal.log
    queues_started=$SECONDS
    systemctl start botnote-job-worker@outbox.service
    until test "$(telegram_calls)" = 1; do
        test "$((SECONDS-queues_started))" -lt 120
        sleep 1
    done
    queue_restored_check
    queues_seconds=$((SECONDS-queues_started))
    test "$queues_seconds" -lt 120
    test "$(fingerprint witness)" = "$witness_hash"
    test "$(sequence witness)" = "$witness_sequence"
    assert_quiet witness
    stop_writers
    assert_quiet restored
    stop_cluster restored
    rm -rf -- "$root/migrated" "$root/restored"
    restore_seconds=$((SECONDS-started))
    test "$restore_seconds" -le 300
    printf 'BOTNOTE_0033_ROLLBACK %s restore=%d queues=%d\n' "$scenario" "$restore_seconds" "$queues_seconds"
}

for scenario in nominal after-migration after-switch worker-loss postgres-loss; do
    stop_writers
    restore migrated
    test "$(fingerprint migrated)" = "$restored_hash"
    for revision in 0030 0031 0032 0033; do migrate "$new" migrated "$revision"; done
    test "$(sequence migrated)" = "$witness_sequence"
    printf 'BOTNOTE_0033_MIGRATED %s 0029,0030,0031,0032,0033\n' "$scenario"
    if test "$scenario" != after-migration; then
        activate_candidate "$scenario"
        printf 'BOTNOTE_0033_ACTIVE %s\n' "$scenario"
    fi
    started=$SECONDS
    case "$scenario" in
        nominal)
            heartbeat=$(sync_heartbeat)
            while (( SECONDS - started < 60 )); do
                ready 200
                systemctl is-active --quiet botnote-sync-worker.service
                sleep 2
            done
            test -n "$(sync_heartbeat)"
            test "$(sync_heartbeat)" != "$heartbeat"
            printf 'BOTNOTE_0033_STABLE seconds=%d\n' "$((SECONDS-started))"
            started=$SECONDS
            ;;
        after-migration)
            assert_quiet migrated
            ;;
        after-switch)
            systemctl stop botnote-web.socket botnote-web.service
            test "$(systemctl show botnote-web.service -p MainPID --value)" = 0
            ;;
        worker-loss)
            worker_loss
            ;;
        postgres-loss)
            stop_cluster migrated
            ready 503
            ;;
    esac
    if test "$scenario" != nominal; then printf 'BOTNOTE_0033_INTERRUPTED %s\n' "$scenario"; fi
    rollback "$scenario" "$started"
done
