#!/usr/bin/env bash
# NoCloud invokes this on each stage's first boot.
set -Eeuo pipefail
umask 077
export LC_ALL=C
trap 'printf "BOTNOTE_PHASE3_APT_FAILED stage=bootstrap line=%s\n" "$LINENO" > /dev/ttyAMA0; systemctl poweroff --no-block' ERR
test "$(hostname)" = botnote-phase3-lab
test "$(ls -1 /sys/class/net)" = lo
cd /mnt/botnote-phase3
findmnt -n -o OPTIONS --mountpoint "$PWD" | grep -qE '(^|,)ro(,|$)'
sha256sum --strict --status -c payload.sha256
temporary=$(mktemp -d /run/botnote-phase3-boot.XXXXXXXX)
tar -xf payload.tar -C "$temporary"
support=/usr/local/lib/botnote-phase3
stage=$(cat "$temporary/stage")
case "$stage" in
    checkpoint)
        install -d -m 0755 "$support" /proof /proof/state
        install -m 0644 "$temporary"/phase3_apt_* "$support/"
        install -m 0644 "$temporary"/units/* /etc/systemd/system/
        install -m 0600 "$temporary"/runtime/* "$support/"
        (cd "$support" && sha256sum --strict --status -c runtime.sha256)
        install -m 0644 "$temporary/proof/transaction.tsv" /proof/
        install -m 0644 "$temporary"/proof/state/* /proof/state/
        ;;
    apply)
        cmp "$temporary/proof/transaction.tsv" /proof/transaction.tsv
        cmp "$temporary/proof/state/status" /proof/state/status
        cmp "$temporary/proof/state/extended_states" /proof/state/extended_states
        cp -R "$temporary/proof/." /proof/
        chmod -R a+rX /proof
        ;;
    return) ;;
    *) exit 2 ;;
esac
rm -r -- "$temporary"
bash "$support/phase3_apt_actions.sh" "$stage"
