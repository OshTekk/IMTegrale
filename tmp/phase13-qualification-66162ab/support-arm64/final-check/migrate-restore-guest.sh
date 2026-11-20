#!/bin/bash
set -Eeuo pipefail
umask 077
test "$(ps -p 1 -o comm=)" = systemd
test "$(ls -1 /sys/class/net)" = lo
test -z "$(ip -4 route show table main)"
test -z "$(ip -6 route show table main)"
test -z "$(pg_lsclusters --no-header)"
root=$(mktemp -d /run/botnote-pg.XXXXXX)
pg=/usr/lib/postgresql/15/bin
media=/mnt/botnote-support
source "$media/services.sh"
source "$media/queues.sh"
cleanup() {
    local result=$?
    trap - EXIT
    if test -e /run/botnote-lab; then
        if test "$result" != 0; then
            journalctl -u botnote-web.service -u botnote-sync-worker.service -u botnote-job-worker@outbox.service -u botnote-job-worker@calendar.service --no-pager -n 65
        fi
        lab_close || result=1
    fi
    for cluster in migrated restored; do
        if test -f "$root/$cluster/data/postmaster.pid"; then
            runuser -u postgres -- "$pg/pg_ctl" -D "$root/$cluster/data" -m fast -w stop
        fi
        test ! -f "$root/$cluster/data/postmaster.pid"
    done
    rm -rf -- "$root"
    test ! -e "$root"
    printf 'BOTNOTE_DATABASE_CLEANUP_OK\n'
    exit "$result"
}
trap cleanup EXIT
chown postgres:postgres "$root"
chmod 0700 "$root"
pguser() { runuser -u postgres -- "$@"; }
make_cluster() {
    local cluster=$1 directory="$root/$1"
    install -d -o postgres -g postgres -m 0700 "$directory" "$directory/socket"
    pguser "$pg/initdb" --auth=peer --no-locale --encoding=UTF8 -D "$directory/data" >/dev/null
    pguser "$pg/pg_ctl" -D "$directory/data" -l "$directory/server.log" \
        -o "-c listen_addresses='' -c unix_socket_directories=$directory/socket -c unix_socket_permissions=0700" \
        -w start >/dev/null
    pguser "$pg/createuser" -h "$directory/socket" botnote
    pguser "$pg/createdb" -h "$directory/socket" botnote_test
    pguser "$pg/pg_controldata" "$directory/data" | grep 'Database system identifier'
}
sql() {
    local cluster=$1
    shift
    pguser "$pg/psql" -XqAt -v ON_ERROR_STOP=1 -h "$root/$cluster/socket" -d botnote_test "$@"
}
grant_web() {
    sql "$1" -c 'GRANT CONNECT ON DATABASE botnote_test TO botnote'
    sql "$1" -c 'GRANT USAGE ON SCHEMA public TO botnote'
    sql "$1" -c 'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO botnote'
    sql "$1" -c 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO botnote'
}
revision_at() { sql "$1" -c 'SELECT version_num FROM alembic_version'; }
run_alembic() (
    local runtime=$1 cluster=$2 revision=$3
    cd "$runtime/source"
    pguser env BOTNOTE_ENVIRONMENT=test \
        "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/$cluster/socket" \
        "$runtime/runtime/bin/alembic" -c "$runtime/source/alembic.ini" upgrade "$revision"
)
old=/opt/botnote-lab/0029
new=/opt/botnote-lab/0032
make_cluster migrated
run_alembic "$old" migrated 0029
test "$(revision_at migrated)" = 0029
pguser env BOTNOTE_ENVIRONMENT=test \
    "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/migrated/socket" \
    "$old/runtime/bin/python" - <<'PY'
from app.database import SessionLocal
from app.models import Account, LeaderboardProfile, Note
from app.models_operations import DurableJob, NotificationOutbox

with SessionLocal.begin() as db:
    account = Account(id="phase13-synthetic-account", imt_username="fixture@example.test", display_name="Fixture")
    db.add(account)
    db.flush()
    db.add(LeaderboardProfile(account_id=account.id))
    db.add(Note(id="phase13-synthetic-note", account_id=account.id, source="pass",
                source_key="fixture-1", ue_code="FIX101", raw_label="Fixture", raw_score=14))
    for kind in ("sync", "calendar"):
        for status in ("queued", "succeeded"):
            db.add(DurableJob(account_id=account.id, kind=kind, status=status,
                              idempotency_key=f"fixture-{kind}-{status}"))
    for status in ("pending", "delivered"):
        db.add(NotificationOutbox(account_id=account.id, kind="telegram_new_notes", status=status,
                                  idempotency_key=f"fixture-{status}"))
PY
snapshot() {
    sql "$1" <<'SQL'
SELECT id,imt_username,display_name FROM accounts ORDER BY id;
SELECT id,account_id,source,source_key,ue_code,raw_label,raw_score FROM notes ORDER BY id;
SELECT account_id,is_participating,verification_status FROM leaderboard_profiles ORDER BY account_id;
SELECT id,account_id,kind,status,idempotency_key,attempts,available_at FROM durable_jobs WHERE idempotency_key <> 'phase13-0032-only-login' ORDER BY id;
SELECT id,account_id,kind,status,idempotency_key,attempts,available_at FROM notification_outbox WHERE idempotency_key <> 'phase13-0032-only-telegram' ORDER BY id;
SQL
}
lab_prepare
grant_web migrated
lab_web "$old" migrated 0029
"$old/runtime/bin/python" "$media/app-client.py" baseline "$root/migrated/socket"
lab_stop_app
chmod 0700 "$root/migrated/socket"
source /etc/botnote/botnote.env
pguser env BOTNOTE_ENVIRONMENT=test "BOTNOTE_CREDENTIAL_KEY=$BOTNOTE_CREDENTIAL_KEY" \
    "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/migrated/socket" \
    "$old/runtime/bin/python" "$media/seed-queues.py"
unset BOTNOTE_CREDENTIAL_KEY
: > /run/botnote-lab/portal.log
snapshot migrated > "$root/witness"
sha256sum "$root/witness"
test "$(sql migrated -c 'SELECT count(*) FROM pg_stat_activity WHERE backend_type = $$client backend$$ AND pid <> pg_backend_pid()')" = 0
dump="$root/pre-migration.dump"
pguser "$pg/pg_dump" --format=custom -h "$root/migrated/socket" -d botnote_test -f "$dump"
printf 'BOTNOTE_DUMP_MANIFEST utc=%s source=39b9e2e710c3e89f565c98ef60581f2b521bce44 revision=0029 database=botnote_test postgres=15.20\n' "$(date -u +%FT%TZ)"
sha256sum "$dump" > "$root/dump.sha256"
cat "$root/dump.sha256"
SECONDS=0
for revision in 0030 0031 0032; do
    started=$SECONDS
    timeout 120 bash -c 'cd "$1/source"; exec runuser -u postgres -- env BOTNOTE_ENVIRONMENT=test "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$2" "$1/runtime/bin/alembic" upgrade "$3"' bash "$new" "$root/migrated/socket" "$revision"
    test "$(revision_at migrated)" = "$revision"
    printf 'BOTNOTE_MIGRATION_OK revision=%s seconds=%d\n' "$revision" "$((SECONDS-started))"
done
test "$SECONDS" -le 300
snapshot migrated | cmp "$root/witness" -
echo BOTNOTE_MIGRATION_WITNESS_MATCH_OK
pguser env BOTNOTE_ENVIRONMENT=test \
    "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/migrated/socket" \
    "$new/runtime/bin/python" "$media/sql-contracts.py"
sql migrated -c "UPDATE notes SET raw_score=15 WHERE id='phase13-synthetic-note' AND raw_score=14"
test "$(sql migrated -c "SELECT raw_score FROM notes WHERE id='phase13-synthetic-note'")" = 15.00
printf 'BOTNOTE_RESTORE_LEDGER preserve=phase13-synthetic-note discard=phase13-0032-only-login,phase13-0032-only-telegram\n'
pguser env BOTNOTE_ENVIRONMENT=test \
    "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$root/migrated/socket" \
    "$new/runtime/bin/python" - <<'PY'
from app.database import SessionLocal
from app.models import Account  # Register the ORM foreign key target for this fixture.
from app.models_operations import DurableJob, NotificationOutbox

with SessionLocal.begin() as db:
    account_id = "phase13-synthetic-account"
    db.add(DurableJob(account_id=account_id, kind="imt_login",
                      idempotency_key="phase13-0032-only-login"))
    db.add(NotificationOutbox(account_id=account_id, kind="telegram_test",
                              idempotency_key="phase13-0032-only-telegram"))
PY
for table in durable_jobs notification_outbox; do
    sql migrated -c "SELECT id,kind,status,attempts,available_at FROM $table ORDER BY id"
done
sql migrated -c "UPDATE notification_outbox SET available_at=now()+interval '20 minutes' WHERE idempotency_key='phase13-0032-only-telegram'"
grant_web migrated
lab_web "$new" migrated 0032
queue_candidate_outbox
printf 'BOTNOTE_RESTORE_TRIGGER utc=%s reason=planned-synthetic-recovery-test\n' "$(date -u +%FT%TZ)"
started=$SECONDS
make_cluster restored
test "$(sql migrated -c 'SELECT system_identifier FROM pg_control_system()')" != \
    "$(sql restored -c 'SELECT system_identifier FROM pg_control_system()')"
sha256sum -c "$root/dump.sha256"
pguser "$pg/pg_restore" --exit-on-error -h "$root/restored/socket" -d botnote_test "$dump"
test "$(revision_at restored)" = 0029
snapshot restored | cmp "$root/witness" -
for repeat in 1 2; do
    sql restored -c "UPDATE notes SET raw_score=15 WHERE id='phase13-synthetic-note' AND raw_score=14"
    test "$(sql restored -c "SELECT raw_score FROM notes WHERE id='phase13-synthetic-note'")" = 15.00
done
queue_reconcile_outbox
snapshot migrated | cmp - <(snapshot restored)
test "$(sql restored -c "SELECT count(*) FROM durable_jobs WHERE idempotency_key='phase13-0032-only-login'")" = 0
test "$(sql restored -c "SELECT count(*) FROM notification_outbox WHERE idempotency_key='phase13-0032-only-telegram'")" = 0
grant_web restored
lab_web "$old" restored 0029
"$old/runtime/bin/python" "$media/app-client.py" restored "$root/restored/socket"
sql restored -f "$old/source/deploy/security/provision-sync-postgres-role.sql"
queue_restored_check
test "$((SECONDS-started))" -le 300
printf 'BOTNOTE_RESTORE_OK revision=0029 seconds=%d\n' "$((SECONDS-started))"


# Exercise 0032 admission on the migrated cluster after sealed restore accounting.
sql migrated -c "DELETE FROM durable_jobs WHERE idempotency_key='phase13-0032-only-login'"
sql migrated -f "$new/source/deploy/security/provision-sync-postgres-role.sql"
lab_web "$new" migrated 0032
"$new/runtime/bin/python" "$media/app-client.py" candidate "$root/migrated/socket"
echo BOTNOTE_0032_ADMISSION_QUALIFIED
