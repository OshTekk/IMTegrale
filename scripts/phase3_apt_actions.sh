#!/usr/bin/env bash
# Entry point for the three boot media and the two persistent systemd actions.
set -Eeuo pipefail
umask 077
export LC_ALL=C
stage=$1
support=/usr/local/lib/botnote-phase3
proof=/proof
state=/var/lib/botnote-phase3
root=/opt/botnote
release="$root/current"
data=/var/lib/botnote-phase3-db
socket=/run/botnote-phase3-db
probe=/run/botnote-phase3-probe
app=botnote-phase3
db=botnote-phase3-db
postgres=botnote-phase3-postgres.service
web=botnote-phase3-web.service
calendar=botnote-phase3-calendar.service
boot=$(cat /proc/sys/kernel/random/boot_id)
units=/etc/systemd/system

serial() { printf '%s\n' "$*" > /dev/ttyAMA0; }
failed() {
    serial "BOTNOTE_PHASE3_APT_FAILED stage=$stage line=$1"
    systemctl poweroff --no-block
    exit 1
}
trap 'failed "$LINENO"' ERR

isolated() {
    test "$(ps -p 1 -o comm=)" = systemd
    test "$(ls -1 /sys/class/net)" = lo
    test -z "$(ip -4 route show table main)"
    test -z "$(ip -6 route show table main)"
    test -f "$state/admission-closed"
}

pg() { runuser -u "$db" -- "$release/pg" "$@"; }
sql() { pg psql -h "$1" -d botnote -XqAt -v ON_ERROR_STOP=1 -c "$2"; }
unit_state() { systemctl show -p ActiveState --value "$1"; }

wait_db() {
    local path=$1
    for _ in {1..30}; do
        if pg pg_isready -q -h "$path"; then return; fi
        sleep 1
    done
    return 1
}

assert_quiet() {
    test "$(unit_state "$web")" = inactive
    test "$(unit_state "$calendar")" = inactive
    test "$(sql "$socket" "SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()")" = 0
    test "$(sql "$socket" "SELECT (SELECT count(*) FROM durable_jobs WHERE status='running') + (SELECT count(*) FROM notification_outbox WHERE status='sending')")" = 0
}

witness() {
    local path=$1
    test "$(sql "$path" 'SELECT version_num FROM alembic_version')" = 0029
    test "$(sql "$path" "SELECT to_regclass('academic_imports') IS NULL AND to_regclass('academic_changes') IS NULL AND to_regclass('taf_preferences') IS NULL")" = t
    sql "$path" "SELECT last_value,is_called FROM pass_system_state_id_seq"
    sql "$path" "SELECT id,imt_username,display_name FROM accounts ORDER BY id"
    sql "$path" "SELECT id,account_id,raw_score FROM notes ORDER BY id"
    sql "$path" "SELECT id,kind,status,attempts FROM durable_jobs ORDER BY id"
    sql "$path" "SELECT id,kind,status,attempts FROM notification_outbox ORDER BY id"
}

stop_database() {
    systemctl stop "$postgres"
    test "$(unit_state "$postgres")" = inactive
    test ! -e "$data/postmaster.pid"
    unlink "$probe"
}

start_database() {
    install -m 0600 /dev/null "$probe"
    systemctl start "$postgres"
    wait_db "$socket"
}

network_wait_masked() {
    test "$(readlink "$units/systemd-networkd-wait-online.service")" = /dev/null
}

baseline() {
    network_wait_masked
    cmp "$proof/state/status" /var/lib/dpkg/status
    cmp "$proof/state/extended_states" /var/lib/apt/extended_states
    test "$(dpkg-query -W -f='${db:Status-Status}\n' | grep -cx installed)" -eq 323
    test "$(readlink "$root/current")" = releases/0029
    test "$(readlink "$root/runtime")" = current/runtime
}

checkpoint() {
    install -d -m 0711 "$state"
    install -m 0600 /dev/null "$state/admission-closed"
    isolated
    # cloud-init orders sysinit after this waiter. This clone only has loopback.
    systemctl mask systemd-networkd-wait-online.service
    network_wait_masked
    systemctl mask --now apt-daily.service apt-daily-upgrade.service apt-daily.timer \
        apt-daily-upgrade.timer unattended-upgrades.service packagekit.service
    test ! -e /usr/sbin/policy-rc.d
    printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
    chmod 0755 /usr/sbin/policy-rc.d
    install -d -m 0755 /var/log/journal
    systemd-tmpfiles --create --prefix /var/log/journal
    journalctl --flush
    install -d -m 0700 /run/botnote-phase3-runtime /etc/botnote-phase3
    tar -xzf "$support/runtime.tar.gz" -C /run/botnote-phase3-runtime
    bash "$support/install-runtime.sh" /run/botnote-phase3-runtime "$root"
    install -m 0644 "$release/units/"*.service "$units/"
    install -d -m 0755 "$units/$web.d"
    cat > "$units/$web.d/admission.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=/opt/botnote/runtime/bin/python -m uvicorn --factory phase3_apt_fixture:guarded_app --app-dir /usr/local/lib/botnote-phase3 --host 127.0.0.1 --port 8080
EOF
    groupadd --system "$app"
    useradd --system --gid "$app" --shell /usr/sbin/nologin "$app"
    useradd --system --gid "$app" --shell /usr/sbin/nologin "$db"
    install -d -o "$db" -g "$app" -m 0700 "$data"
    pg initdb -D "$data" --auth=peer --no-locale --encoding=UTF8 >/dev/null
    # POSIX search access to the private socket for the application role.
    printf '\nunix_socket_group = %s\nunix_socket_permissions = 0770\n' "$app" >> "$data/postgresql.conf"
    cat > /etc/botnote-phase3/runtime.env <<EOF
BOTNOTE_ENVIRONMENT=test
BOTNOTE_DATABASE_URL=postgresql+psycopg://$app@/botnote?host=$socket
BOTNOTE_CREDENTIAL_KEY=$(openssl rand -base64 32)
BOTNOTE_TOKEN_PEPPER=$(openssl rand -hex 32)
BOTNOTE_ALLOW_IMT_SIGNUP=false
BOTNOTE_AUTONOMOUS_SYNC_ENABLED=false
BOTNOTE_AUTONOMOUS_SYNC_ENROLLMENT_ENABLED=false
BOTNOTE_ALLOWED_HOSTS='["localhost","127.0.0.1"]'
BOTNOTE_FRONTEND_DIST=$release/frontend
BOTNOTE_SYNC_LOCK_DIR=/var/lib/botnote-phase3-locks
EOF
    install -d -o "$app" -g "$app" -m 0700 /var/lib/botnote-phase3-locks
    systemctl daemon-reload
    start_database
    pg createuser -h "$socket" "$app"
    pg createdb -h "$socket" --owner="$app" botnote
    run_application "$root/runtime/bin/alembic" upgrade 0029
    run_application "$root/runtime/bin/python" "$support/phase3_apt_fixture.py" seed
    assert_quiet
    witness "$socket" > "$state/witness"
    sql "$socket" 'SELECT system_identifier FROM pg_control_system()' > "$state/cluster-id"
    "$release/age-keygen" -o "$state/identity" 2>/dev/null
    pg pg_dump -h "$socket" -d botnote -Fc --no-owner --no-acl |
        "$release/age" -r "$("$release/age-keygen" -y "$state/identity")" -o "$state/checkpoint.age"
    (cd "$state" && sha256sum checkpoint.age > dump.sha256)
    restore_witness
    assert_quiet
    stop_database
    baseline
    printf '%s\n' "$transaction" > "$state/transaction"
    sync
    serial "BOTNOTE_PHASE3_APT_CHECKPOINT transaction=$transaction dump=$(cut -d' ' -f1 "$state/dump.sha256")"
}

run_application() (
    cd "$release/source"
    set -a
    # shellcheck disable=SC1091
    source /etc/botnote-phase3/runtime.env
    set +a
    exec runuser -u "$app" -- "$@"
)

restore_witness() (
    local temporary
    temporary=$(mktemp -d /run/botnote-phase3-restore.XXXXXXXX)
    chown "$db:$app" "$temporary"
    # shellcheck disable=SC2329
    cleanup_restore() {
        local result=$?
        if test -f "$temporary/data/postmaster.pid"; then
            pg pg_ctl -D "$temporary/data" -m fast -w stop >/dev/null || exit 1
        fi
        rm -r -- "$temporary"
        exit "$result"
    }
    trap cleanup_restore EXIT
    (cd "$state" && sha256sum --strict --status -c dump.sha256)
    pg initdb -D "$temporary/data" --auth=peer --no-locale --encoding=UTF8 >/dev/null
    pg pg_ctl -D "$temporary/data" -l "$temporary/log" \
        -o "-c listen_addresses='' -c unix_socket_directories=$temporary -c jit=off" -w start >/dev/null
    pg createdb -h "$temporary" botnote
    "$release/age" -d -i "$state/identity" "$state/checkpoint.age" |
        pg pg_restore -h "$temporary" -d botnote --no-owner --no-acl --single-transaction --exit-on-error
    test "$(sql "$temporary" 'SELECT system_identifier FROM pg_control_system()')" != "$(cat "$state/cluster-id")"
    witness "$temporary" > "$state/restored"
    cmp "$state/witness" "$state/restored"
)

return_to_checkpoint() {
    isolated
    baseline
    start_database
    assert_quiet
    witness "$socket" > "$state/returned"
    cmp "$state/witness" "$state/returned"
    test "$(sql "$socket" 'SELECT system_identifier FROM pg_control_system()')" = "$(cat "$state/cluster-id")"
    restore_witness
    stop_database
    sync
    serial "BOTNOTE_PHASE3_APT_RETURN transaction=$transaction dump=$(cut -d' ' -f1 "$state/dump.sha256")"
}

quiescent_for_apt() {
    isolated
    network_wait_masked
    test ! -e "$probe"
    test ! -e "$data/postmaster.pid"
    for service in "$postgres" "$web" "$calendar"; do
        test "$(unit_state "$service")" = inactive
    done
    /usr/bin/python3 -B "$support/phase3_apt_guest.py" locks
}

application() {
    baseline
    quiescent_for_apt
    serial "BOTNOTE_PHASE3_REBOOT_BOOT id=$boot"
    # This unit is the sole entry point for mutation and configured cleanup.
    systemctl daemon-reload
    systemctl start botnote-phase3-apply.service
    test "$(systemctl show -p Result --value botnote-phase3-apply.service)" = success
    test "$(systemctl show -p ExecMainStatus --value botnote-phase3-apply.service)" = 0
    test -s "$state/apt/application-end"
    quiescent_for_apt
    serial "BOTNOTE_PHASE3_APT_APPLIED transaction=$transaction"
    printf '%s\n' "$boot" > "$state/applied-boot"
    systemd-analyze calendar --iterations=3 '*-*-* 04:00:00 Europe/Paris'
    systemd-analyze calendar --base-time='2027-03-27 12:00:00 UTC' --iterations=3 '*-*-* 04:00:00 Europe/Paris'
    systemd-analyze calendar --base-time='2027-10-30 12:00:00 UTC' --iterations=3 '*-*-* 04:00:00 Europe/Paris'
    systemctl enable botnote-phase3-resume.service
    systemctl start botnote-phase3-reboot.timer
    test "$(unit_state botnote-phase3-reboot.timer)" = active
    sync
}

reboot_at_slot() {
    local slot kernel
    slot=$(TZ=Europe/Paris date +%FT%H:%M)
    test "${slot#*T}" = 04:00
    test "$(cat "$state/applied-boot")" = "$boot"
    test ! -e "$state/reboot-request"
    quiescent_for_apt
    kernel=$(expected_kernel)
    test "$(cat /run/reboot-required.pkgs)" = "linux-image-$kernel"
    cmp /run/reboot-required.pkgs "$state/apt/reboot-required.pkgs"
    test /run/reboot-required -nt "$state/apt/application-start-marker"
    printf '%s\n' "$boot" "$transaction" "$slot" > "$state/reboot-request"
    sync
    serial "BOTNOTE_PHASE3_APT_SLOT transaction=$transaction local=$slot Europe/Paris"
    serial "BOTNOTE_PHASE3_REBOOT_REQUEST id=$boot transaction=$transaction"
    systemctl reboot --no-block
}

expected_kernel() {
    awk -F '\t' '
        $1 == "install" && $2 ~ /^linux-image-[0-9].*-arm64$/ { count++; print substr($2, 13) }
        END { if (count != 1) exit 1 }
    ' "$proof/transaction.tsv"
}

verify_health() {
    local endpoint
    for endpoint in live ready; do
        test "$(curl -sS --max-time 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:8080/health/$endpoint")" = 200 || return 1
    done
    test "$(curl -sS --max-time 2 -X POST -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/auth/login)" = 503
}

fresh_calendar_heartbeat() {
    test "$(sql "$socket" "SELECT count(*) FROM runtime_heartbeats WHERE component='calendar' AND state='ok' AND started_at >= pg_postmaster_start_time() AND seen_at >= clock_timestamp() - interval '45 seconds'")" = 1
}

boot_uptime_cs() {
    awk '$1 ~ /^[0-9]+[.][0-9][0-9]$/ {
        split($1, parts, "."); printf "%d\n", parts[1] * 100 + parts[2]; exit
    }
    { exit 1 }' /proc/uptime
}

resume() {
    local prior recorded_transaction slot kernel now ready
    { read -r prior; read -r recorded_transaction; read -r slot; } < "$state/reboot-request"
    test "$prior" = "$(cat "$state/applied-boot")"
    test "$prior" != "$boot"
    test "$transaction" = "$recorded_transaction"
    test "${slot#*T}" = 04:00
    serial "BOTNOTE_PHASE3_CONTROL SECOND_BOOT id=$boot previous=$prior transaction=$transaction"
    quiescent_for_apt
    test ! -e /run/reboot-required
    kernel=$(uname -r)
    test "$kernel" = "$(expected_kernel)"
    test "$(unit_state botnote-phase3-reboot.timer)" = inactive
    export APT_CONFIG=/proof/state/apt.conf
    dpkg --audit > "$state/apt/dpkg-audit-resume"
    test ! -s "$state/apt/dpkg-audit-resume"
    apt-get -qq check
    /usr/bin/python3 -B "$support/phase3_apt_guest.py" inventory "$proof/expected-inventory.tsv"
    test "$(readlink "$root/current")" = releases/0029
    test "$(readlink "$root/runtime")" = current/runtime
    start_database
    assert_quiet
    witness "$socket" > "$state/resumed"
    cmp "$state/witness" "$state/resumed"
    test "$(sql "$socket" 'SELECT system_identifier FROM pg_control_system()')" = "$(cat "$state/cluster-id")"
    start_fixture
    now=$(boot_uptime_cs)
    test "$now" -lt 12000
    systemctl start "$web" "$calendar"
    now=$(boot_uptime_cs)
    while (( now < 12000 )); do
        if verify_health &&
            test "$(sql "$socket" "SELECT status FROM durable_jobs WHERE id='phase3-synthetic-calendar'")" = succeeded &&
            fresh_calendar_heartbeat; then
            break
        fi
        sleep 1
        now=$(boot_uptime_cs)
    done
    test "$(sql "$socket" "SELECT status || ':' || attempts FROM durable_jobs WHERE id='phase3-synthetic-calendar'")" = succeeded:1
    test "$(sql "$socket" "SELECT last_status FROM calendar_subscriptions WHERE account_id='phase3-synthetic-account'")" = success
    test "$(sql "$socket" 'SELECT count(*) FROM calendar_events')" = 1
    isolated
    verify_health
    fresh_calendar_heartbeat
    ready=$(boot_uptime_cs)
    test "$ready" -lt 12000
    serial "BOTNOTE_PHASE3_REBOOT_READY id=$boot transaction=$transaction kernel=$kernel uptime_cs=$ready"
    while true; do
        isolated
        verify_health
        test "$(unit_state "$web")" = active
        test "$(unit_state "$calendar")" = active
        fresh_calendar_heartbeat
        now=$(boot_uptime_cs)
        if (( now - ready >= 6000 )); then break; fi
        sleep 2
    done
    test "$(grep -Fxc 'calendar fetched' /run/botnote-phase3-fixture.log)" = 1
    journalctl --no-pager -o short-iso -b -1 -u botnote-phase3-apply.service -u botnote-phase3-reboot.service > "$state/prior-boot-journal"
    test -s "$state/prior-boot-journal"
    grep -Fq 'Finished' "$state/prior-boot-journal"
    serial "BOTNOTE_PHASE3_CONTROL kernel=$(uname -r) inventory=exact revision=0029 queue=succeeded:1 calendar=success stable_seconds=60"
    serial "BOTNOTE_PHASE3_REBOOT_STABLE id=$boot transaction=$transaction uptime_cs=$now"
    serial "BOTNOTE_PHASE3_REBOOT_RESUME id=$boot previous=$prior transaction=$transaction"
    systemctl stop "$calendar" "$web"
    assert_quiet
    stop_database
    systemctl stop botnote-phase3-fixture.service
    umount "$("$root/runtime/bin/python" -m certifi)"
    ip -4 addr del 192.0.0.9/32 dev lo
    systemctl disable botnote-phase3-resume.service
    test "$(unit_state botnote-phase3-reboot.timer)" = inactive
    serial "BOTNOTE_PHASE3_REBOOT_CLEANUP id=$boot"
}

start_fixture() {
    local tls certificate_bundle
    tls=/run/botnote-phase3-tls
    install -d -m 0700 "$tls"
    install -d -m 0755 "/run/systemd/system/$calendar.d"
    printf '[Service]\nIPAddressAllow=192.0.0.9/32\n' > "/run/systemd/system/$calendar.d/fixture.conf"
    ip -4 addr add 192.0.0.9/32 dev lo noprefixroute
    printf '\n192.0.0.9 inpass.imt-atlantique.fr\n' >> /etc/hosts
    test "$(getent ahostsv4 inpass.imt-atlantique.fr | awk '{print $1}' | sort -u)" = 192.0.0.9
    openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj '/CN=inpass.imt-atlantique.fr' \
        -addext 'subjectAltName=DNS:inpass.imt-atlantique.fr' \
        -out "$tls/server.pem" -keyout "$tls/key.pem" >/dev/null 2>&1
    certificate_bundle=$("$root/runtime/bin/python" -m certifi)
    cat "$certificate_bundle" "$tls/server.pem" > "$tls/ca.pem"
    chmod 0644 "$tls/ca.pem"
    mount --bind "$tls/ca.pem" "$certificate_bundle"
    systemctl daemon-reload
    systemd-run --quiet --unit=botnote-phase3-fixture --property=IPAddressDeny=any \
        --property=IPAddressAllow=192.0.0.9/32 --property=StandardOutput=file:/run/botnote-phase3-fixture.log \
        "$root/runtime/bin/python" "$support/phase3_apt_fixture.py" serve "$tls/server.pem" "$tls/key.pem"
    for _ in {1..20}; do
        if ss -H -ltn 'sport = :443' | grep -q '192.0.0.9:443'; then return; fi
        sleep .2
    done
    return 1
}

transaction=$(sha256sum "$proof/transaction.tsv" | cut -d' ' -f1)
if [[ "$stage" != checkpoint ]]; then
    test "$transaction" = "$(cat "$state/transaction")"
    (cd "$state" && sha256sum --strict --status -c dump.sha256)
fi

case "$stage" in
    checkpoint) checkpoint ;;
    return) return_to_checkpoint ;;
    apply) application; exit ;;
    slot) reboot_at_slot; exit ;;
    resume) resume ;;
    *) failed "$LINENO" ;;
esac
systemctl poweroff --no-block
