#!/usr/bin/env bash
# Invoked by systemd on the application branch, after checkpoint verification.
set -euo pipefail
umask 077
export LC_ALL=C DEBIAN_FRONTEND=noninteractive APT_CONFIG=/proof/state/apt.conf
proof=/proof
check=/usr/local/lib/botnote-phase3/phase3_apt_guest.py
log=/var/lib/botnote-phase3/apt
mkdir -m 0700 "$log"

test "$(ls -1 /sys/class/net)" = lo
test "$(readlink /opt/botnote/current)" = releases/0029
test -f /var/lib/botnote-phase3/admission-closed
test ! -e /run/botnote-phase3-probe
test ! -e /var/lib/botnote-phase3-db/postmaster.pid
for unit in apt-daily.service apt-daily-upgrade.service apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service; do
    test "$(systemctl show -p LoadState --value "$unit")" = masked
    test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
for unit in botnote-phase3-{postgres,web,calendar}.service; do
    test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
test ! -e /run/reboot-required
test ! -e /run/reboot-required.pkgs
dpkg --audit > "$log/dpkg-audit"
test ! -s "$log/dpkg-audit"
cmp "$proof/state/status" /var/lib/dpkg/status
cmp "$proof/state/extended_states" /var/lib/apt/extended_states
cmp "$proof/state/debian-archive-keyring.gpg" /usr/share/keyrings/debian-archive-keyring.gpg
test -z "$(dpkg --print-foreign-architectures)"

apt-config dump > "$log/apt-config"
grep -Fxq 'Acquire::Check-Date "true";' "$log/apt-config"
grep -Fxq 'Acquire::Check-Valid-Until "true";' "$log/apt-config"
grep -Fxq 'Unattended-Upgrade::Automatic-Reboot "false";' "$log/apt-config"
apt-get -qq -o APT::Update::Error-Mode=any update
apt-get -qq check
/usr/bin/python3 -B "$check" inventory "$proof/state/inventory.tsv"
apt-get -s dist-upgrade > "$log/apt-simulation"
/usr/bin/python3 -B "$check" simulation "$proof/transaction.tsv" "$log/apt-simulation"

unattended-upgrade --dry-run --debug > "$log/unattended-dry-run" 2>&1
grep -E '^(Packages that will be upgraded:|All upgrades installed)' "$log/unattended-dry-run" > "$log/decision"
cmp "$proof/unattended-decision.txt" "$log/decision"
cmp "$proof/state/status" /var/lib/dpkg/status
cmp "$proof/state/extended_states" /var/lib/apt/extended_states
test ! -e /run/reboot-required
test ! -e /run/reboot-required.pkgs

date -u +%FT%TZ > "$log/application-start"
touch "$log/application-start-marker"
unattended-upgrade > "$log/unattended-apply" 2>&1
date -u +%FT%TZ > "$log/application-end"
dpkg --audit > "$log/dpkg-audit"
test ! -s "$log/dpkg-audit"
apt-get -qq check
/usr/bin/python3 -B "$check" inventory "$proof/expected-inventory.tsv"
test -f /run/reboot-required
test /run/reboot-required -nt "$log/application-start-marker"
test -s /run/reboot-required.pkgs
test /run/reboot-required.pkgs -nt "$log/application-start-marker"
cp /run/reboot-required.pkgs "$log/reboot-required.pkgs"
sync
