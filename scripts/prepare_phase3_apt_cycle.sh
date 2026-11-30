#!/usr/bin/env bash
# Build the NoCloud media while retaining the original sealed runtime ISO.
set -euo pipefail
umask 077

if (( $# != 5 )); then
    echo 'Usage: prepare_phase3_apt_cycle.sh RUNTIME_ISO MIRROR_DIR MIRROR_MANIFEST_SHA256 TRANSACTION_SHA256 NEW_OUTPUT' >&2
    exit 2
fi

scripts=$(cd "$(dirname "$0")" && pwd)
runtime=$(realpath "$1")
mirror=$(realpath "$2")
mirror_digest=$3
transaction=$4
output=$5
[[ $mirror_digest =~ ^[a-f0-9]{64}$ && $transaction =~ ^[a-f0-9]{64}$ ]]
printf '%s  %s\n' \
    37765023d468019cd816c1042a2f04db7ca355fb0e542840a0009e40a7722491 "$runtime" \
    "$mirror_digest" "$mirror/preuves-transaction.sha256" \
    "$transaction" "$mirror/transaction.tsv" | shasum -a 256 --status -c -
(cd "$mirror" && shasum -a 256 --status -c preuves-transaction.sha256)
(
    cd "$mirror"
    diff -q \
        <(awk '{ sub(/^[[:xdigit:]]+  /, ""); if ($0 ~ /^(state|mirror)\//) print }' preuves-transaction.sha256 | LC_ALL=C sort) \
        <(find state mirror -type f | LC_ALL=C sort)
    test -z "$(find state mirror -type l -print)"
)

mkdir -m 0700 "$output"
output=$(realpath "$output")
stage_root=$(mktemp -d "$output/stage.XXXXXXXX")
trap 'rm -r -- "$stage_root"' EXIT

for stage in checkpoint apply return; do
    seed="$stage_root/$stage"
    mkdir "$seed"
    cat > "$seed/user-data" <<'EOF'
#cloud-config
preserve_hostname: false
hostname: botnote-phase3-lab
manage_etc_hosts: false
ssh_pwauth: false
disable_root: true
runcmd:
  - [mkdir, -p, /mnt/botnote-phase3]
  - [mount, -t, iso9660, -o, ro, LABEL=CIDATA, /mnt/botnote-phase3]
  - [bash, /mnt/botnote-phase3/bootstrap.sh]
EOF
    printf 'instance-id: botnote-phase3-%s-%s\nlocal-hostname: botnote-phase3-lab\n' "$stage" "$transaction" > "$seed/meta-data"
    printf 'version: 2\nethernets: {}\n' > "$seed/network-config"
    printf '%s\n' "$stage" > "$seed/stage"
    cp "$scripts/phase3_apt_bootstrap.sh" "$seed/bootstrap.sh"
    payload=(stage)
    if [[ $stage == checkpoint ]]; then
        mkdir "$seed/runtime" "$seed/units"
        for item in runtime.tar.gz runtime.sha256 install-runtime.sh; do
            bsdtar -xOf "$runtime" "$item" > "$seed/runtime/$item"
        done
        (cd "$seed/runtime" && shasum -a 256 --status -c runtime.sha256)
        cp "$scripts"/phase3_apt_{actions.sh,apply.sh,guest.py,fixture.py} "$seed/"
        cp "$scripts"/phase3_apt_units/botnote-phase3-{apply.service,reboot.service,reboot.timer,resume.service} "$seed/units/"
        mkdir -p "$seed/proof/state"
        cp "$mirror/transaction.tsv" "$seed/proof/"
        cp "$mirror/state/"{status,extended_states} "$seed/proof/state/"
        payload+=(runtime units proof phase3_apt_actions.sh phase3_apt_apply.sh phase3_apt_guest.py phase3_apt_fixture.py)
    elif [[ $stage == apply ]]; then
        mkdir "$seed/proof"
        cp -R "$mirror/"{mirror,state} "$seed/proof/"
        cp "$mirror/"{transaction.tsv,expected-inventory.tsv} "$seed/proof/"
        grep -E '^(Packages that will be upgraded:|All upgrades installed)' \
            "$mirror/unattended-dry-run.log" > "$seed/proof/unattended-decision.txt"
        test "$(wc -l < "$seed/proof/unattended-decision.txt" | tr -d '[:space:]')" = 2
        payload+=(proof)
    fi
    image="$stage_root/image-$stage"
    mkdir "$image"
    # Plain tar makes permissions independent of the ISO reader. The outer seal binds it.
    COPYFILE_DISABLE=1 tar --no-xattrs -cf "$image/payload.tar" -C "$seed" "${payload[@]}"
    cp "$seed/"{user-data,meta-data,network-config,bootstrap.sh} "$image/"
    (cd "$image" && shasum -a 256 bootstrap.sh payload.tar > payload.sha256)
    hdiutil makehybrid -quiet -iso -joliet -default-volume-name CIDATA -o "$output/$stage.iso" "$image"
    for item in user-data meta-data network-config bootstrap.sh payload.tar payload.sha256; do
        bsdtar -xOf "$output/$stage.iso" "$item" | cmp "$image/$item" -
    done
    rm -r -- "$seed" "$image"
done
(cd "$output" && shasum -a 256 checkpoint.iso apply.iso return.iso > media.sha256)
