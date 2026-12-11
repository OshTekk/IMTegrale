#!/usr/bin/env bash
# Synthetic only. Fresh distinct clusters, no TCP, no port forwarding.
set -Eeuo pipefail
umask 077
export LC_ALL=C
unset PGHOST PGHOSTADDR PGPORT PGDATABASE PGUSER PGSERVICE PGSERVICEFILE PGOPTIONS PGPASSFILE PGSSLMODE PGTARGETSESSIONATTRS
[[ $# == 1 && -d $1 ]]
pg=$(cd "$1" && pwd -P)
[[ $("$pg/pg_restore" --version) == *" 15.20" ]]
root=$(mktemp -d /tmp/ct09encrypted.XXXXXXXX)
age=/opt/homebrew/bin/age
agekey=/opt/homebrew/bin/age-keygen
cleanup() {
  local rc=$? safe=1 n
  trap - EXIT
  for n in src dst; do
    if [[ -f $root/$n/data/postmaster.pid ]]; then
      "$pg/pg_ctl" -D "$root/$n/data" -m fast -w stop >/dev/null || safe=0
    fi
    if [[ -f $root/$n/data/postmaster.pid || -S $root/$n/socket/.s.PGSQL.57289 ]]; then safe=0; fi
  done
  if [[ $safe == 1 ]]; then
    rm -rf -- "$root"
    [[ ! -e $root ]] || exit 3
    echo "CLEANUP_OK"
  else
    echo "CLEANUP_UNCONFIRMED"
    exit 3
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
port=57289
for n in src dst; do
  mkdir -m 700 -- "$root/$n" "$root/$n/socket"
  "$pg/initdb" -D "$root/$n/data" -U ct09_admin --auth-local=trust --auth-host=reject \
    --no-instructions --locale=C --encoding=UTF8 --wal-segsize=1 >/dev/null
  if ! "$pg/pg_ctl" -D "$root/$n/data" -w -l "$root/$n/postgres.log" \
    -o "-c listen_addresses='' -k $root/$n/socket -p $port -c min_wal_size=2MB -c max_wal_size=16MB" start >/dev/null; then
    tail -10 "$root/$n/postgres.log" >&2
    exit 5
  fi
done
read_sql() {
  local loc=$1 role=$2 db=$3
  shift 3
  "$pg/psql" -XAtqw -v ON_ERROR_STOP=1 -h "$root/$loc/socket" -p "$port" -U "$role" -d "$db" "$@"
}
for n in src dst; do
  [[ $(read_sql "$n" ct09_admin postgres -c "select current_setting('server_version_num'),inet_server_addr() is null,current_setting('listen_addresses')=''") == "150020|t|t" ]]
  read_sql "$n" ct09_admin postgres <<'SQL'
CREATE ROLE ct09_owner NOLOGIN;
CREATE ROLE ct09_app LOGIN;
CREATE ROLE ct09_denied LOGIN;
SQL
done
[[ $(read_sql src ct09_admin postgres -c 'SELECT system_identifier FROM pg_control_system()') != $(read_sql dst ct09_admin postgres -c 'SELECT system_identifier FROM pg_control_system()') ]]
read_sql src ct09_admin postgres -c 'CREATE DATABASE ct09_source OWNER ct09_owner;'
read_sql src ct09_admin ct09_source <<'SQL'
CREATE TABLE public.ct09_witness(id serial PRIMARY KEY, score integer NOT NULL);
ALTER TABLE public.ct09_witness OWNER TO ct09_owner;
INSERT INTO public.ct09_witness(score) VALUES (42);
GRANT SELECT ON public.ct09_witness TO ct09_app;
REVOKE ALL ON DATABASE ct09_source FROM PUBLIC;
GRANT CONNECT ON DATABASE ct09_source TO ct09_app;
ALTER DATABASE ct09_source SET lock_timeout TO '321ms';
ALTER ROLE ct09_app IN DATABASE ct09_source SET statement_timeout TO '987ms';
SQL
probe() {
  local loc=$1 db=$2
  local info acl
  info=$(read_sql "$loc" ct09_app "$db" -c "select session_user, current_setting('statement_timeout'),current_setting('lock_timeout'),id,score from public.ct09_witness")
  acl=$(read_sql "$loc" ct09_admin "$db" -c "select pg_get_userbyid(datdba),has_database_privilege('ct09_app',oid,'CONNECT'),has_database_privilege('ct09_app',oid,'TEMP'),has_database_privilege('ct09_denied',oid,'CONNECT') from pg_database where datname=current_database()")
  printf '%s\n%s\n' "$info" "$acl"
  if read_sql "$loc" ct09_app "$db" -c 'CREATE TEMP TABLE ct09_probe(a integer);' >"$root/temp.out" 2>"$root/temp.err"; then
    echo TEMP_ALLOWED
  else
    grep -q 'permission denied to create temporary tables' "$root/temp.err" || return 8
    echo TEMP_DENIED
  fi
  if read_sql "$loc" ct09_denied "$db" -c 'SELECT session_user' >"$root/connect.out" 2>"$root/connect.err"; then
    [[ $(cat "$root/connect.out") == ct09_denied ]] || return 8
    echo CONNECT_ALLOWED
  else
    grep -q 'permission denied for database' "$root/connect.err" || return 8
    echo CONNECT_DENIED
  fi
}
expected=$'ct09_app|987ms|321ms|1|42\nct09_owner|t|f|f\nTEMP_DENIED\nCONNECT_DENIED'
[[ $(probe src ct09_source) == "$expected" ]]
# SET ROLE in an existing admin session has the DB default, but not the login-only per-role setting.
[[ $(read_sql src ct09_admin ct09_source -c "SET ROLE ct09_app; select session_user,current_user,current_setting('statement_timeout'),current_setting('lock_timeout')") == "ct09_admin|ct09_app|0|321ms" ]]
echo SOURCE_AND_SET_ROLE_CONTROL_OK
# No plaintext archive file: dump and restore custom-format bytes through
# pipelines. This program never targets a pre-existing non-fixture cluster.
"$agekey" -pq=false -o "$root/key" 2>/dev/null
"$agekey" -pq=false -o "$root/wrong-key" 2>/dev/null
recipient=$("$agekey" -y "$root/key")
"$pg/pg_dump" -w -h "$root/src/socket" -p "$port" -U ct09_admin -Fc ct09_source |
  "$age" -r "$recipient" > "$root/fixture.age"
expected_cipher=$(shasum -a 256 "$root/fixture.age" | cut -d' ' -f1)
restore=("$pg/pg_restore" -w --exit-on-error -h "$root/dst/socket" -p "$port" -U ct09_admin)
read_sql dst ct09_admin postgres -c 'CREATE DATABASE ct09_precreated;'
"$age" -d -i "$root/key" "$root/fixture.age" |
  "${restore[@]}" --single-transaction -d ct09_precreated
observed_red=$(probe dst ct09_precreated)
[[ $observed_red == $'ct09_app|0|0|1|42\nct09_admin|t|t|t\nTEMP_ALLOWED\nCONNECT_ALLOWED' ]]
echo RED_ENCRYPTED_ROWS_RESTORED_DATABASE_METADATA_MISSING

# Authentication must complete before the non-atomic restore can create a DB.
# Trusted private fixture directory and same process; not a production pin.
restored_source_is_absent() {
  [[ $(read_sql dst ct09_admin postgres -c "SELECT count(*) FROM pg_database WHERE datname='ct09_source'") == 0 ]]
}
preflight() {
  local archive=$1 identity=$2 sealed=$3
  [[ $(shasum -a 256 "$archive" | cut -d' ' -f1) == "$sealed" ]] || return 12
  "$age" -d -i "$identity" "$archive" >/dev/null 2>/dev/null || return 13
}
restored_source_is_absent
if preflight "$root/fixture.age" "$root/wrong-key" "$expected_cipher"; then exit 6; else test "$?" = 13; fi
restored_source_is_absent
dd if="$root/fixture.age" of="$root/truncated.age" bs=1 count=256 2>/dev/null
if preflight "$root/truncated.age" "$root/key" "$expected_cipher"; then exit 7; else test "$?" = 12; fi
truncated_cipher=$(shasum -a 256 "$root/truncated.age" | cut -d' ' -f1)
if preflight "$root/truncated.age" "$root/key" "$truncated_cipher"; then exit 7; else test "$?" = 13; fi
restored_source_is_absent
echo WRONG_KEY_TRUNCATION_AND_SEAL_REFUSED_BEFORE_CREATION

preflight "$root/fixture.age" "$root/key" "$expected_cipher"
"$age" -d -i "$root/key" "$root/fixture.age" |
  "${restore[@]}" --create -d postgres
test "$(shasum -a 256 "$root/fixture.age" | cut -d' ' -f1)" = "$expected_cipher"
[[ $(probe dst ct09_source) == "$expected" ]]
[[ $(read_sql dst ct09_admin ct09_source -c 'SELECT last_value,is_called FROM public.ct09_witness_id_seq') == "1|t" ]]
[[ $(read_sql dst ct09_admin ct09_source -c 'INSERT INTO public.ct09_witness(score) VALUES (43) RETURNING id') == 2 ]]
echo GREEN_ENCRYPTED_ARCHIVE_RESTORES_LOGIN_RIGHTS_ROWS_AND_NEXT_ID
