#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# < 3 || $# > 4 )); then
    echo 'Usage: bash scripts/prepare_release_0033.sh DELIVERY HISTORICAL_SUPPORT NEW_OUTPUT [DELIVERY_MANIFEST_SHA256]' >&2
    exit 2
fi
delivery_digest=${4-abe4c7eb48b4202a0287c58659bf6dac36635a98aa480c6fe95ec500f965e0c6}
if [[ ! $delivery_digest =~ ^[0-9a-f]{64}$ ]]; then
    echo 'Expected a lowercase SHA-256 digest for SHA256SUMS' >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
delivery=$(cd "$1" && pwd)
historical=$(cd "$2" && pwd)
fixtures="$historical/final-check"
legacy=39b9e2e710c3e89f565c98ef60581f2b521bce44
candidate=4c0590606931c65771394a93b63acb5cd474be23

(cd "$delivery"
    printf '%s  %s\n' "$delivery_digest" SHA256SUMS |
        shasum -a 256 --status -c -
    shasum -a 256 --status -c SHA256SUMS)
(cd "$fixtures" && shasum -a 256 --status -c "$repo/docs/phase13-qualification/final-check-scripts.sha256"
    printf '%s  %s\n' 1fb8224a54c4e386f3463baf8cbaa08b2622cb19a8c03dba1f6e602daae5f777 seed-queues.py |
        shasum -a 256 --status -c -)
(
    cd "$historical"
    printf '%s  %s\n' \
        70652b7c0ea0cfd389e77a25cdede745b421b53cd6de4697c1a3d648b1133ba6 debian-packages.sha256 \
        2d0b2802fb84890054acaeb920fea58fc4812dc386c2a55055ba57f2c4fbf919 wheels.sha256 \
        d0cc6c4414da3fef2722bcc86376a7089bc4638e4796b3e91a14a46b98cdb276 build-wheels.sha256 \
        97a181ea6e74f7621cea6fa8db4fc5062e21ae4ea163e3ca978f3ea378a3cc0d debian-12-generic-arm64.qcow2 |
        shasum -a 256 --status -c -
    shasum -a 256 --status -c debian-packages.sha256 wheels.sha256 build-wheels.sha256
    printf '%s  %s\n' 9120e0a653868f6e3698d36cdd99e5a58903ec9469e448f21d98f7b16d8fa290 \
        Python-3.11.18.tar.xz | shasum -a 256 --status -c -
)

mkdir "$3"
output=$(cd "$3" && pwd)
stage=$(mktemp -d "$output/stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/payload" "$stage/seed"
payload="$stage/payload"
for entry in "0029 $legacy rollback rollback" "0033 $candidate candidate bundle"; do
    read -r revision sha archive release <<< "$entry"
    source="$delivery/source/$archive-$sha.tar.gz"
    # Compare the whole archive, including all migrations and systemd assets, to Git.
    git -C "$repo" archive "$sha" | cmp - <(gzip -dc "$source")
    mkdir "$payload/$revision"
    ln -s "$source" "$payload/$revision/source.tar.gz"
    ln -s "$delivery/$release/frontend" "$payload/$revision/frontend"
    ln -s "$delivery/$release/wheel" "$payload/$revision/wheel"
    git -C "$repo" show "$sha:deploy/requirements.lock" > "$payload/$revision/requirements.lock"
done
cmp "$payload/0029/requirements.lock" "$payload/0033/requirements.lock"
for item in Python-3.11.18.tar.xz debian-packages wheels-0029 build-0029; do
    ln -s "$historical/$item" "$payload/$item"
done
# Keep the published peer and calendar regressions from the 0029 laboratory.
mkdir "$stage/fixtures"
cp "$fixtures"/{app-client.py,app-probe.py,inspect.sh,migrate-restore-guest.sh,portal.py,queues.sh,seed-queues.py,services.sh} "$stage/fixtures/"
for patch in assertion-logging admission-peer calendar-fixture; do
    (cd "$stage/fixtures" && GIT_CEILING_DIRECTORIES="$stage" \
        git apply --no-index --unidiff-zero "$repo/docs/phase13-qualification/$patch.patch")
done
cp "$stage/fixtures"/{app-client.py,assertions.py,assertions.sh,inspect.sh,portal.py,queues.sh,seed-queues.py} "$payload/"
sed -e 's/0032/0033/g' -e 's/inspect.sh,portal.py}/inspect.sh,portal.py,business.py}/' \
    -e '/BOTNOTE_PASS_QUIET_PERIOD_SECONDS=0/a\
        printf '\''BOTNOTE_PASS_HOURLY_QUOTA=12\\n'\''\
' "$stage/fixtures/services.sh" > "$payload/services.sh"
sed 's/0032/0033/g' "$stage/fixtures/app-probe.py" > "$payload/app-probe.py"
mkdir "$payload/golden"
for item in pass-multipages.html pass-tronque.html; do
    git -C "$repo" show "$candidate:tests/fixtures/golden/$item" > "$payload/golden/$item"
done
cp "$repo/scripts/release_0033_business.py" "$payload/business.py"
python3 - "$payload" <<'PY'
import sys
from pathlib import Path

payload = Path(sys.argv[1])
for name, anchor, replacement in (
    ("app-client.py", "    calls = portal_log.read_text()\n",
     "    if sys.argv[3:] == ['nominal']:\n"
     "        from business import verify_business\n"
     "        verify_business(client, browser, request, addr, socket_dir)\n"
     "    calls = portal_log.read_text()\n"),
    ("portal.py", '        if host == "api.telegram.org" and self.command == "POST"',
     '        from business import fixture_response\n'
     '        fixture = fixture_response(host, path, self.headers.get("Cookie", ""))\n'
     '        if fixture is not None:\n'
     '            body, mime = fixture\n'
     '        elif host == "api.telegram.org" and self.command == "POST"'),
):
    path = payload / name
    code = path.read_text()
    if code.count(anchor) != 1:
        raise SystemExit(f"unexpected fixture: {name}")
    path.write_text(code.replace(anchor, replacement))
PY
cp "$repo/scripts/release_0033_guest.sh" "$payload/guest.sh"
cp "$repo/scripts/release_0033_bootstrap.sh" "$stage/seed/bootstrap-guest.sh"
cat > "$stage/seed/user-data" <<'EOF'
#cloud-config
hostname: botnote-0033-lab
manage_etc_hosts: false
ssh_pwauth: false
disable_root: true
output:
  all: '| tee -a /var/log/cloud-init-output.log /dev/ttyAMA0'
runcmd:
  - [mkdir, -p, /mnt/botnote-support]
  - [mount, -o, ro, /dev/disk/by-label/CIDATA, /mnt/botnote-support]
  - [bash, /mnt/botnote-support/bootstrap-guest.sh]
EOF
printf 'instance-id: botnote-0033-release\nlocal-hostname: botnote-0033-lab\n' > "$stage/seed/meta-data"
printf 'version: 2\nethernets: {}\n' > "$stage/seed/network-config"

# Dereference only the input links created above, and seal the actual packed bytes.
COPYFILE_DISABLE=1 tar -chf "$stage/seed/payload.tar" -C "$payload" .
(cd "$stage/seed" && shasum -a 256 payload.tar > payload.sha256)
hdiutil makehybrid -quiet -iso -joliet -default-volume-name CIDATA \
    -o "$output/qualification.iso" "$stage/seed"
for item in user-data meta-data network-config bootstrap-guest.sh payload.sha256; do
    bsdtar -xOf "$output/qualification.iso" "$item" | cmp - "$stage/seed/$item"
done
test "$(bsdtar -xOf "$output/qualification.iso" payload.tar | shasum -a 256 | cut -d ' ' -f 1)" = \
    "$(cut -d ' ' -f 1 "$stage/seed/payload.sha256")"
(cd "$output" && shasum -a 256 qualification.iso > image.sha256)
