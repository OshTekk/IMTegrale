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
    trap - ERR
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
    pguser timeout 5 "$pg/psql" -XqAt -v ON_ERROR_STOP=1 -h "$root/$cluster/socket" -d botnote_test "$@"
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
    if test -d "$media/phase3"; then
        /usr/bin/python3 "$media/phase3/phase3_release.py" /opt/botnote "$revision"
        test "$(readlink /opt/botnote/current)" = "releases/$revision"
        test "$(readlink -e /opt/botnote/current/source)" = "$runtime/source"
        test "$(readlink -e /opt/botnote/current/frontend)" = "$runtime/frontend"
        test "$(readlink -e /opt/botnote/runtime)" = "$runtime/runtime"
        test "$(stat -c '%i' /opt/botnote/runtime)" = "$runtime_alias_inode"
        printf 'BOTNOTE_PHASE3_ATOMIC revision=%s\n' "$revision"
    fi
    lab_web "$runtime" "$cluster" "$revision"
    if ! test -d "$media/phase3"; then
        test "$(readlink /opt/botnote/current)" = "$runtime/source"
        test "$(readlink /opt/botnote/runtime)" = "$runtime/runtime"
    fi
    local units=(botnote-web.service botnote-sync-worker.service botnote-job-worker@calendar.service botnote-scheduler.service)
    if test "$revision" = 0033; then units+=(botnote-web.socket); fi
    systemd-analyze verify "${units[@]}"
}

assert_quiet() {
    test "$(sql "$1" -c "SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()")" = 0
}

fingerprint() {
    local cluster=$1
    shift
    pguser "$pg/pg_dump" -h "$root/$cluster/socket" -d botnote_test --no-owner --no-privileges \
        --restrict-key=BotnoteSynthetic "$@" | sha256sum | cut -d ' ' -f 1
}

sequence() { sql "$1" -c 'SELECT last_value,is_called FROM pass_system_state_id_seq'; }
identifier() { sql "$1" -c 'SELECT system_identifier FROM pg_control_system()'; }

restore() {
    sha256sum --status -c "$root/dump.sha256" || return 1
    make_cluster "$1"
    test "$(identifier "$1")" != "$witness_id"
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
if test -d "$media/phase3"; then
    ln -s /opt/botnote-lab /opt/botnote/releases
    ln -s current/runtime /opt/botnote/runtime
    runtime_alias_inode=$(stat -c '%i' /opt/botnote/runtime)
fi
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
assert_quiet witness
pguser "$pg/pg_dump" -Fc -h "$root/witness/socket" -d botnote_test |
    age --encrypt -r "$(age-keygen -y "$root/identity")" -o "$root/dump.encrypted"
sha256sum "$root/dump.encrypted" > "$root/dump.sha256"
cat "$root/dump.sha256"
if test -d "$media/phase3"; then
    assert_quiet witness
    test "$(fingerprint witness)" = "$witness_hash"
    test "$(sequence witness)" = "$witness_sequence"
    witness_data=$(fingerprint witness --data-only)
    mv "$root/dump.encrypted" "$root/dump.original"
    printf 'invalid ciphertext\n' > "$root/dump.encrypted"
    if restore tampered; then exit 1; fi
    test ! -e "$root/tampered"
    mv "$root/dump.original" "$root/dump.encrypted"
    echo 'BOTNOTE_PHASE3_SEAL tampered=rejected quiescent=yes'
fi
restore restored
restored_hash=$(fingerprint restored)
if test -d "$media/phase3"; then
    assert_quiet restored
    restored_data=$(fingerprint restored --data-only)
    check phase3.restore.witness-data test "$restored_data" = "$witness_data"
    echo 'BOTNOTE_PHASE3_DUMP restored=0029 witness_data=equal'
fi
stop_cluster restored
rm -rf -- "$root/restored"
echo 'BOTNOTE_0033_WITNESS 0029'

ready_status() {
    timeout 10 "$new/runtime/bin/python" - <<'PY'
import requests

with requests.Session() as session:
    session.trust_env = False
    root = "/etc/botnote/mtls"
    session.verify = f"{root}/ca.crt"
    session.cert = (f"{root}/client.crt", f"{root}/client.key")
    response = session.get("https://imtegrale.test:8443/health/ready", timeout=5, allow_redirects=False)
    print(response.status_code)
PY
}

ready() {
    local status
    status=$(ready_status 2>/dev/null) && test "$status" = "$1"
}

activate_candidate() {
    local scenario=$1 unit pid environment
    select_release "$new" migrated 0033
    "$new/runtime/bin/python" "$media/app-client.py" candidate "$root/migrated/socket" "$scenario"
    test "$(sql migrated -c 'SELECT count(*) > 0 FROM academic_imports')" = t
    systemctl start botnote-sync-worker.service
    case "$scenario" in worker-loss|postgres-loss) ;; *) ready 200 ;; esac
    for unit in botnote-web.service botnote-sync-worker.service; do
        pid=$(systemctl show "$unit" -p MainPID --value)
        test "$pid" -gt 0
        environment=$(tr '\0' '\n' < "/proc/$pid/environ")
        case "$environment" in
            *BOTNOTE_ACADEMIC_ARCHIVE_DIR=*|*BOTNOTE_ACADEMIC_ARCHIVE_RECIPIENT=*) return 1 ;;
        esac
    done
}

loss_clock() {
    local uptime seconds fraction
    read -r uptime _ < /proc/uptime || return 1
    [[ $uptime =~ ^([0-9]+)\.([0-9]{2})$ ]] || return 1
    seconds=${BASH_REMATCH[1]}
    fraction=${BASH_REMATCH[2]}
    printf '%d\n' "$((10#$seconds * 100 + 10#$fraction))"
}

loss_fail() {
    printf 'BOTNOTE_ASSERT_FAIL id=%s.%s line=%s\n' "${1//-/_}" "$2" "${3:-${BASH_LINENO[0]}}" >&2
    exit 1
}

loss_ready() {
    local scenario=$1 status
    web_pid=$(systemctl show botnote-web.service -p MainPID --value 2>/dev/null) || loss_fail "$scenario" web_pid
    [[ $web_pid =~ ^[1-9][0-9]*$ ]] || loss_fail "$scenario" web_pid
    status=$(ready_status 2>/dev/null) || loss_fail "$scenario" ready_before_transport
    [[ $status == 200 ]] || loss_fail "$scenario" ready_before_http
    printf 'BOTNOTE_0033_LOSS_READY %s ready=200 web_pid=%s\n' "$scenario" "$web_pid"
}

loss_inject() {
    injection_cs=$(loss_clock) || loss_fail "$1" clock
    printf 'BOTNOTE_0033_LOSS_INJECT %s at_cs=%s\n' "$1" "$injection_cs"
}

sync_heartbeat() {
    sql migrated -c "SELECT seen_at FROM runtime_heartbeats WHERE component='sync' AND state IN ('starting','ok')"
}

worker_loss_fail() {
    loss_fail worker-loss "$1" "${BASH_LINENO[0]}"
}

worker_loss() {
    local unit=botnote-sync-worker.service worker current state heartbeat observed deadline now frozen waiting
    loss_ready worker-loss

    # Type=simple can report the unit started before the worker publishes its first heartbeat.
    waiting=$(loss_clock) || worker_loss_fail clock
    deadline=$((waiting + 1500))
    while :; do
        heartbeat=$(sync_heartbeat 2>/dev/null) || worker_loss_fail heartbeat_before_stop_read
        now=$(loss_clock) || worker_loss_fail clock
        if (( now > deadline )); then worker_loss_fail heartbeat_before_stop_missing; fi
        if [[ -n $heartbeat ]]; then break; fi
        if (( now == deadline )); then worker_loss_fail heartbeat_before_stop_missing; fi
        sleep 1
    done

    worker=$(systemctl show "$unit" -p MainPID --value 2>/dev/null) || worker_loss_fail main_pid
    [[ $worker =~ ^[1-9][0-9]*$ ]] || worker_loss_fail main_pid
    loss_inject worker-loss
    deadline=$((injection_cs + 500))
    systemctl kill --kill-who=main -s SIGSTOP "$unit" 2>/dev/null || worker_loss_fail signal_stop
    printf 'BOTNOTE_0033_WORKER_STOP pid=%s signal=SIGSTOP heartbeat=present wait_cs=%s\n' \
        "$worker" "$((now-waiting))"
    while :; do
        state=$(ps -o stat= -p "$worker" 2>/dev/null) || worker_loss_fail process_state_read
        now=$(loss_clock) || worker_loss_fail clock
        if (( now > deadline )); then worker_loss_fail process_not_stopped; fi
        if [[ $state =~ ^[[:space:]]*T ]]; then break; fi
        if (( now == deadline )); then worker_loss_fail process_not_stopped; fi
        sleep 0.1
    done
    printf 'BOTNOTE_0033_WORKER_FROZEN pid=%s state=T at_cs=%s\n' "$worker" "$now"

    # Read again after the stop in case a heartbeat was committed during signal delivery.
    heartbeat=$(sync_heartbeat 2>/dev/null) || worker_loss_fail heartbeat_after_stop_read
    [[ -n $heartbeat ]] || worker_loss_fail heartbeat_after_stop_missing
    frozen=$(loss_clock) || worker_loss_fail clock
    printf 'BOTNOTE_0033_WORKER_HEARTBEAT at_cs=%s sql=present\n' "$frozen"
    sleep 35
    now=$(loss_clock) || worker_loss_fail clock
    (( now - frozen >= 3500 )) || worker_loss_fail observation_window
    observed=$(sync_heartbeat 2>/dev/null) || worker_loss_fail heartbeat_after_observation_read
    [[ -n $observed ]] || worker_loss_fail heartbeat_after_observation_missing
    [[ $observed == "$heartbeat" ]] || worker_loss_fail heartbeat_advanced
    current=$(systemctl show "$unit" -p MainPID --value 2>/dev/null) || worker_loss_fail main_pid
    [[ $current == "$worker" ]] || worker_loss_fail main_pid_changed
    state=$(ps -o stat= -p "$worker" 2>/dev/null) || worker_loss_fail process_state_read
    [[ $state =~ ^[[:space:]]*T ]] || worker_loss_fail process_not_stopped
    printf 'BOTNOTE_0033_WORKER_OBSERVED pid=%s state=T at_cs=%s sql=unchanged\n' "$current" "$now"
    systemctl kill --kill-who=main -s SIGKILL "$unit" 2>/dev/null || worker_loss_fail signal_kill
    now=$(loss_clock) || worker_loss_fail clock
    deadline=$((now + 500))
    while kill -0 "$worker" 2>/dev/null; do
        now=$(loss_clock) || worker_loss_fail clock
        (( now < deadline )) || worker_loss_fail process_survived_kill
        sleep 0.1
    done
    printf 'BOTNOTE_0033_WORKER_KILLED pid=%s signal=SIGKILL gone=yes\n' "$worker"
}

postgres_loss() {
    local candidate_id data socket status current witness_revision current_witness_id
    loss_ready postgres-loss
    candidate_id=$(identifier migrated 2>/dev/null) || loss_fail postgres-loss cluster_id
    [[ $candidate_id =~ ^[1-9][0-9]{0,19}$ && $witness_id =~ ^[1-9][0-9]{0,19}$ &&
       $candidate_id != "$witness_id" ]] || loss_fail postgres-loss cluster_id
    data=$(sql migrated -c 'SHOW data_directory' 2>/dev/null) || loss_fail postgres-loss data_directory
    [[ $data == "$root/migrated/data" ]] || loss_fail postgres-loss data_directory
    socket=$(sql migrated -c 'SHOW unix_socket_directories' 2>/dev/null) || loss_fail postgres-loss socket_directory
    [[ $socket == "$root/migrated/socket" ]] || loss_fail postgres-loss socket_directory
    [[ -f $data/postmaster.pid ]] || loss_fail postgres-loss postmaster_pid_before
    printf 'BOTNOTE_0033_POSTGRES_TARGET data=migrated/data socket=migrated/socket system_id=%s witness_id=%s\n' \
        "$candidate_id" "$witness_id"
    loss_inject postgres-loss
    pguser "$pg/pg_ctl" -D "$data" -m fast -w -t 60 stop >/dev/null 2>&1 || loss_fail postgres-loss stop
    [[ ! -e $data/postmaster.pid ]] || loss_fail postgres-loss postmaster_pid_after
    printf 'BOTNOTE_0033_POSTGRES_STOPPED mode=fast postmaster_pid=absent\n'
    current=$(systemctl show botnote-web.service -p MainPID --value 2>/dev/null) || loss_fail postgres-loss web_pid
    [[ $current == "$web_pid" ]] || loss_fail postgres-loss web_pid_changed
    status=$(ready_status 2>/dev/null) || loss_fail postgres-loss ready_after_transport
    [[ $status == 503 ]] || loss_fail postgres-loss ready_after_http
    current=$(systemctl show botnote-web.service -p MainPID --value 2>/dev/null) || loss_fail postgres-loss web_pid
    [[ $current == "$web_pid" ]] || loss_fail postgres-loss web_pid_changed
    witness_revision=$(sql witness -c 'SELECT version_num FROM alembic_version' 2>/dev/null) ||
        loss_fail postgres-loss witness_unavailable
    current_witness_id=$(identifier witness 2>/dev/null) || loss_fail postgres-loss witness_unavailable
    [[ $witness_revision == 0029 && $current_witness_id == "$witness_id" ]] ||
        loss_fail postgres-loss witness_unavailable
    printf 'BOTNOTE_0033_POSTGRES_READY ready=503 web_pid=%s witness=0029\n' "$current"
}

rollback() {
    local scenario=$1 started=$2 queues_started queues_seconds restore_seconds
    local queues_start_cs queues_end_cs end_cs now
    loss_stage=rollback_stop
    stop_writers
    stop_cluster migrated
    loss_stage=rollback_restore
    restore restored
    test "$(fingerprint restored)" = "$restored_hash"
    loss_stage=rollback_select
    select_release "$old" restored 0029
    loss_stage=rollback_business
    "$old/runtime/bin/python" "$media/app-client.py" restored "$root/restored/socket"
    : > /run/botnote-lab/portal.log
    loss_stage=rollback_queues
    if [[ -n $injection_cs ]]; then queues_start_cs=$(loss_clock); fi
    queues_started=$SECONDS
    systemctl start botnote-job-worker@outbox.service
    until test "$(telegram_calls)" = 1; do
        if [[ -n $injection_cs ]]; then
            now=$(loss_clock)
            test "$((now-queues_start_cs))" -lt 12000
        else
            within_restore_budget "$queues_started"
        fi
        sleep 1
    done
    if [[ -n $injection_cs ]]; then
        queue_restored_check >/dev/null
        queues_end_cs=$(loss_clock)
    else
        queue_restored_check
        queues_seconds=$((SECONDS-queues_started))
        test "$queues_seconds" -lt 120
    fi
    loss_stage=rollback_witness
    test "$(fingerprint witness)" = "$witness_hash"
    test "$(sequence witness)" = "$witness_sequence"
    assert_quiet witness
    loss_stage=rollback_quiescence
    stop_writers
    assert_quiet restored
    stop_cluster restored
    if [[ -n $injection_cs ]]; then end_cs=$(loss_clock); fi
    rm -rf -- "$root/migrated" "$root/restored"
    restore_seconds=$((SECONDS-started))
    loss_stage=rollback_budget
    if [[ -n $injection_cs ]]; then
        printf 'BOTNOTE_0033_LOSS_RECOVERY %s end_cs=%s queues_start_cs=%s queues_end_cs=%s\n' \
            "$scenario" "$end_cs" "$queues_start_cs" "$queues_end_cs"
        test "$((end_cs-injection_cs))" -le 30000
        test "$((queues_end_cs-queues_start_cs))" -lt 12000
        restore_seconds=$(((end_cs-injection_cs)/100))
        queues_seconds=$(((queues_end_cs-queues_start_cs)/100))
    fi
    test "$restore_seconds" -le 300
    printf 'BOTNOTE_0033_ROLLBACK %s restore=%d queues=%d\n' "$scenario" "$restore_seconds" "$queues_seconds"
}

for scenario in nominal after-migration after-switch worker-loss postgres-loss; do
    injection_cs=
    case "$scenario" in
        worker-loss|postgres-loss)
            loss_stage=prepare
            trap 'loss_fail "$scenario" "$loss_stage" "$LINENO"' ERR
            ;;
    esac
    stop_writers
    restore migrated
    test "$(fingerprint migrated)" = "$restored_hash"
    for revision in 0030 0031 0032 0033; do migrate "$new" migrated "$revision"; done
    test "$(sequence migrated)" = "$witness_sequence"
    printf 'BOTNOTE_0033_MIGRATED %s 0029,0030,0031,0032,0033\n' "$scenario"
    if test "$scenario" != after-migration; then
        loss_stage=activate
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
            postgres_loss
            ;;
    esac
    if [[ -n $injection_cs ]]; then
        loss_stage=writers_not_stopped
        stop_writers >/dev/null 2>&1
        if [[ $scenario == worker-loss ]]; then
            loss_stage=writers_not_quiet
            assert_quiet migrated 2>/dev/null
        fi
        printf 'BOTNOTE_0033_LOSS_QUIESCED %s writers=stopped\n' "$scenario"
    fi
    if test "$scenario" != nominal; then printf 'BOTNOTE_0033_INTERRUPTED %s\n' "$scenario"; fi
    rollback "$scenario" "$started"
    trap - ERR
done
