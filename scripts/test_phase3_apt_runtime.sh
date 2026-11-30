#!/usr/bin/env bash
# Run with the sealed 0029 payload on a disposable Debian ARM64 filesystem.
set -euo pipefail
export LC_ALL=C
script=$1
media=$2
root=$3
before=$(sha256sum /var/lib/dpkg/status /var/lib/apt/extended_states)
test "$(dpkg-query -W -f='${db:Status-Status}\n' | grep -cx installed)" -eq 323
bash "$script" "$media" "$root"
test "$(readlink "$root/current")" = releases/0029
test "$(readlink "$root/runtime")" = current/runtime
test -f "$root/current/frontend/index.html"
test -f "$root/current/source/alembic.ini"
"$root/runtime/bin/python" -m pip check
"$root/runtime/bin/botnote" --help >/dev/null
"$root/current/pg" postgres --version
"$root/current/age" --version
systemd-analyze verify "$root/current/units/"*.service
pg="$root/current/pg"
db=$(mktemp -d /dev/shm/botnote-phase3.XXXXXXXX)
pguser=(setpriv --reuid=nobody --regid=nogroup --clear-groups)
cleanup() {
    local result=$? name
    for name in witness restored; do
        if test -f "$db/$name/postmaster.pid"; then
            "${pguser[@]}" "$pg" pg_ctl -D "$db/$name" -m fast -w stop || result=1
        fi
    done
    rm -r -- "$db"
    exit "$result"
}
trap cleanup EXIT
chmod 0711 "$db"
"${pguser[@]}" test -r "$root/current/frontend/index.html"
"${pguser[@]}" env BOTNOTE_ENVIRONMENT=test \
    "BOTNOTE_CREDENTIAL_KEY=$(openssl rand -base64 32)" "BOTNOTE_TOKEN_PEPPER=$(openssl rand -hex 32)" \
    "$root/runtime/bin/python" -c 'from app.main import app; assert app'
new_cluster() {
    local name=$1
    install -d -o nobody -g nogroup -m 0700 "$db/$name" "$db/$name.socket"
    "${pguser[@]}" "$pg" initdb -D "$db/$name" --auth=peer --no-locale --encoding=UTF8 >/dev/null
    "${pguser[@]}" "$pg" pg_ctl -D "$db/$name" -l "$db/$name/log" \
        -o "-c listen_addresses='' -c unix_socket_directories=$db/$name.socket -c jit=off" -w start >/dev/null
    "${pguser[@]}" "$pg" createdb -h "$db/$name.socket" botnote_test
}
query() {
    local name=$1
    shift
    "${pguser[@]}" "$pg" psql -h "$db/$name.socket" -d botnote_test -XqAt -v ON_ERROR_STOP=1 "$@"
}
new_cluster witness
(
    cd "$root/current/source"
    "${pguser[@]}" env BOTNOTE_ENVIRONMENT=test \
        "BOTNOTE_DATABASE_URL=postgresql+psycopg:///botnote_test?host=$db/witness.socket" \
        "$root/runtime/bin/alembic" upgrade 0029
)
test "$(query witness -c 'SELECT version_num FROM alembic_version')" = 0029
test "$(query witness -c "SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()")" = 0
sequence=$(query witness -c "SELECT nextval('pass_system_state_id_seq')")
"$root/current/age-keygen" -o "$db/identity" 2>/dev/null
"${pguser[@]}" "$pg" pg_dump -h "$db/witness.socket" -d botnote_test -Fc --no-owner --no-acl |
    "$root/current/age" -r "$("$root/current/age-keygen" -y "$db/identity")" -o "$db/checkpoint.age"
test -s "$db/checkpoint.age"
new_cluster restored
"$root/current/age" -d -i "$db/identity" "$db/checkpoint.age" |
    "${pguser[@]}" "$pg" pg_restore -h "$db/restored.socket" -d botnote_test --single-transaction --exit-on-error
test "$(query restored -c 'SELECT version_num FROM alembic_version')" = 0029
test "$(query restored -c 'SELECT last_value FROM pass_system_state_id_seq')" = "$sequence"
test "$(query witness -c 'SELECT system_identifier FROM pg_control_system()')" != \
     "$(query restored -c 'SELECT system_identifier FROM pg_control_system()')"
test "$(query restored -c "SELECT to_regclass('academic_imports') IS NULL AND to_regclass('academic_changes') IS NULL AND to_regclass('taf_preferences') IS NULL")" = t
for name in witness restored; do
    "${pguser[@]}" "$pg" pg_ctl -D "$db/$name" -m fast -w stop
    test ! -e "$db/$name/postmaster.pid"
done
printf 'PostgreSQL 0029 round trip: encrypted dump, separate cluster, sequence and shutdown verified\n'
printf '%s\n' "$before" | sha256sum --strict --check
