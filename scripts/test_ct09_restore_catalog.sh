#!/bin/bash
# Opt-in local integration, only newly initialized synthetic clusters on Unix sockets.
set -Eeuo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
catalog=${1:-"$here/ct09_restore_catalog.sql"}
pg=/opt/homebrew/opt/postgresql@15/bin
test "$("$pg/postgres" --version | awk '{print $3}')" = 15.20
age=/opt/homebrew/bin/age
agekey=/opt/homebrew/bin/age-keygen
root="$(mktemp -d /tmp/imt-ct09-catalog.XXXXXXXX)"
cleanup() {
 local rc=$?
 set +e
 for n in src dst; do
  if [[ -f $root/$n/data/postmaster.pid ]]; then "$pg/pg_ctl" -m fast -w -D "$root/$n/data" stop >/dev/null || rc=77; fi
 done
 if [[ $rc != 77 ]]; then rm -rf -- "$root"; fi
 echo "fixture_cleanup_exit=$rc"
 exit "$rc"
}
trap cleanup EXIT
for n in src dst; do
 mkdir -m 700 -p "$root/$n/s"
 "$pg/initdb" -D "$root/$n/data" -U cattest_admin --no-instructions --auth-local=trust --auth-host=reject --locale=C --encoding=UTF8 >/dev/null
 "$pg/pg_ctl" -w -D "$root/$n/data" -l "$root/$n/log" -o "-h '' -p 57130 -k $root/$n/s" start >/dev/null
 "$pg/createdb" -h "$root/$n/s" -p 57130 -U cattest_admin cattest
done
query(){ local n=$1; shift; "$pg/psql" -X -w -qAt -v ON_ERROR_STOP=1 -h "$root/$n/s" -p 57130 -U cattest_admin -d cattest "$@"; }
for n in src dst; do
 query "$n" -c 'CREATE ROLE fixture_owner NOLOGIN; CREATE ROLE fixture_worker NOLOGIN INHERIT; CREATE ROLE fixture_reader NOLOGIN; GRANT fixture_reader TO fixture_worker WITH ADMIN OPTION;' >/dev/null
done
[[ "$(query src -c 'SELECT system_identifier FROM pg_control_system()')" != "$(query dst -c 'SELECT system_identifier FROM pg_control_system()')" ]]
for n in src dst; do
 test "$(query "$n" -c "SELECT current_setting('listen_addresses') = '' AND inet_server_addr() IS NULL")" = t
done
query src <<'SQL'
CREATE SCHEMA scoped AUTHORIZATION fixture_owner;
SET ROLE fixture_owner;
CREATE TABLE scoped.witness (id serial PRIMARY KEY, label text);
INSERT INTO scoped.witness(label) VALUES ('fictif-a'),('fictif-b');
ALTER TABLE scoped.witness ENABLE ROW LEVEL SECURITY;
CREATE POLICY fixture_read ON scoped.witness FOR SELECT TO fixture_reader USING (true);
GRANT USAGE ON SCHEMA scoped TO fixture_reader;
GRANT SELECT (id) ON scoped.witness TO fixture_reader;
GRANT SELECT, INSERT ON scoped.witness TO fixture_worker;
GRANT USAGE ON SEQUENCE scoped.witness_id_seq TO fixture_worker;
ALTER DEFAULT PRIVILEGES IN SCHEMA scoped GRANT SELECT ON TABLES TO fixture_reader;
CREATE FUNCTION scoped.test_fn() RETURNS int LANGUAGE sql AS 'SELECT 1';
REVOKE EXECUTE ON FUNCTION scoped.test_fn() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION scoped.test_fn() TO fixture_worker;
SQL
"$agekey" -pq=false -o "$root/key" 2>/dev/null
recipient="$("$agekey" -y "$root/key")"
"$pg/pg_dump" -w -Fc -h "$root/src/s" -p 57130 -U cattest_admin -d cattest | "$age" -r "$recipient" >"$root/backup.age"
"$age" -d -i "$root/key" "$root/backup.age" | "$pg/pg_restore" -w --exit-on-error --single-transaction -h "$root/dst/s" -p 57130 -U cattest_admin -d cattest
take() {
 query "$1" -v scope_schema=scoped -v scope_roles='fixture_owner,fixture_worker,fixture_reader' -f "$catalog" >"$root/$2"
}
same(){
 take dst actual
 if ! cmp -s "$root/witness" "$root/actual"; then echo "unexpected mismatch: $1"; exit 1; fi
}
differs(){
 take dst actual
 if cmp -s "$root/witness" "$root/actual"; then echo "missed delta: $1"; exit 8; fi
 echo "PASS reject $1"
}
take src witness; test -s "$root/witness"
same "after age restore"
echo 'PASS restored source/destination catalog is identical'
for check in column default routine membership rls ownership role grant_option; do
 case "$check" in
 column) change='GRANT SELECT (label) ON scoped.witness TO fixture_reader'; undo='REVOKE SELECT (label) ON scoped.witness FROM fixture_reader';;
 default) change='ALTER DEFAULT PRIVILEGES FOR ROLE fixture_owner IN SCHEMA scoped REVOKE SELECT ON TABLES FROM fixture_reader'; undo='ALTER DEFAULT PRIVILEGES FOR ROLE fixture_owner IN SCHEMA scoped GRANT SELECT ON TABLES TO fixture_reader';;
 routine) change='GRANT EXECUTE ON FUNCTION scoped.test_fn() TO PUBLIC'; undo='REVOKE EXECUTE ON FUNCTION scoped.test_fn() FROM PUBLIC';;
 membership) change='REVOKE ADMIN OPTION FOR fixture_reader FROM fixture_worker'; undo='GRANT fixture_reader TO fixture_worker WITH ADMIN OPTION';;
 rls) change='ALTER TABLE scoped.witness FORCE ROW LEVEL SECURITY'; undo='ALTER TABLE scoped.witness NO FORCE ROW LEVEL SECURITY';;
 ownership) change='ALTER FUNCTION scoped.test_fn() OWNER TO fixture_reader'; undo='ALTER FUNCTION scoped.test_fn() OWNER TO fixture_owner';;
 role) change='ALTER ROLE fixture_reader LOGIN'; undo='ALTER ROLE fixture_reader NOLOGIN';;
 grant_option) change='SET ROLE fixture_owner; GRANT USAGE ON SCHEMA scoped TO fixture_reader WITH GRANT OPTION'; undo='SET ROLE fixture_owner; REVOKE GRANT OPTION FOR USAGE ON SCHEMA scoped FROM fixture_reader';;
 esac
 query dst -c "$change" >/dev/null
 differs "$check"
 query dst -c "$undo" >/dev/null
 same "$check restored"
done
test "$(query dst -c 'SELECT count(*)::text || chr(124) || (SELECT last_value FROM scoped.witness_id_seq)::text FROM scoped.witness')" = '2|2'
bad_scope() {
 local name=$1 schema=$2 roles=$3
 if LC_ALL=C query src -v scope_schema="$schema" -v scope_roles="$roles" -f "$catalog" >"$root/scope.out" 2>"$root/scope.err"; then
  echo "accepted bad scope: $name"; exit 9
 fi
 test ! -s "$root/scope.out"
 grep -q 'division by zero' "$root/scope.err"
 echo "PASS reject $name"
}
bad_scope missing_schema no_fixture_schema fixture_owner
bad_scope catalog_schema pg_catalog fixture_owner
bad_scope missing_role scoped fixture_missing
bad_scope repeated_roles scoped fixture_owner,fixture_owner
