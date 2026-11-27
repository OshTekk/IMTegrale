#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 4 )); then
    echo 'Usage: prepare_phase3_release.sh SEALED_0033_ISO WHEELS DEBS NEW_OUTPUT' >&2
    exit 2
fi

repo=$(cd "$(dirname "$0")/.." && pwd)
seed=$1
wheels=$(cd "$2" && pwd)
debs=$(cd "$3" && pwd)
printf '%s  %s\n' 983bb6da1e157ae1febf0a062b6e175d3b572b65c428f79ab3e7ec4cb52b56ae "$seed" |
    shasum -a 256 --status -c -
mkdir "$4"
output=$(cd "$4" && pwd)
stage=$(mktemp -d "$output/stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/seed" "$stage/payload"
bsdtar -xf "$seed" -C "$stage/seed"
(cd "$stage/seed" && shasum -a 256 --status -c payload.sha256)
tar -xf "$stage/seed/payload.tar" -C "$stage/payload"
payload="$stage/payload"
mkdir "$payload/phase3" "$payload/phase3/wheels" "$payload/phase3/debs"
inputs="$repo/docs/phase3-maintenance-inputs.sha256"
while read -r _ package; do
    case "$package" in
        wheels/*) cp "$wheels/${package#wheels/}" "$payload/phase3/$package" ;;
        debs/*) cp "$debs/${package#debs/}" "$payload/phase3/$package" ;;
        *) exit 1 ;;
    esac
done < "$inputs"
(cd "$payload/phase3" && shasum -a 256 --status -c "$inputs")
cp "$repo/deploy/"botnote-staging-qualification.{service,timer} "$payload/phase3/"
cp "$repo/deploy/security/"{apt-daily-upgrade-lxc.timer,unattended-upgrades-lxc}.conf "$payload/phase3/"
cp "$repo/scripts/phase3_release.py" "$payload/phase3/"
cp "$repo/scripts/phase3_guest.sh" "$payload/phase3/guest.sh"
cp "$repo/scripts/test_postgres_local.py" "$payload/phase3/"
cp "$repo/scripts/release_0033_guest.sh" "$payload/guest.sh"
cp "$repo/scripts/release_0033_bootstrap.sh" "$stage/seed/bootstrap-guest.sh"
test "$(grep -Fxc 'soupsieve==4.0' "$payload/0033/requirements.lock")" = 1
sed 's/^soupsieve==4\.0$/soupsieve==4.1.3/' "$payload/0033/requirements.lock" > "$payload/phase3/runtime.lock"
cat > "$payload/phase3/fixtures.lock" <<'EOF'
httpcore2==2.16.2
httpx2==2.16.2
hypothesis==6.170.17
iniconfig==2.3.1
packaging==26.3
pluggy==1.7.0
Pygments==2.21.0
pypdf==6.13.3
pytest==9.2.0
sortedcontainers==2.4.0
truststore==0.10.5
EOF
cat > "$payload/phase3/apt-offline.conf" <<'EOF'
Dir::Etc::sourcelist "/dev/null";
Dir::Etc::sourceparts "-";
Dir::State::lists "/var/lib/apt/botnote-empty-lists";
EOF
python3 - "$payload" <<'PY'
import sys
from pathlib import Path

payload = Path(sys.argv[1])
for name, old, new in (
    ('services.sh',
     '    ln -sfn "$runtime/source" /opt/botnote/current\n'
     '    ln -sfn "$runtime/runtime" /opt/botnote/runtime\n', ''),
    ('services.sh',
     '        printf \'BOTNOTE_FRONTEND_DIST=%s/frontend\\n\' "$runtime"\n',
     '        printf \'BOTNOTE_FRONTEND_DIST=/opt/botnote/current/frontend\\n\'\n'),
    ('inspect.sh', '''    if test "$unit" = botnote-web.service; then
        expected=/etc/systemd/system/botnote-web.service.d/qualification-probe.conf
    else
        expected=
    fi
''', '''    # systemd reports drop-ins in filename order. Check the full list for each unit.
    case "$unit" in
        botnote-web.service)
            expected="/run/systemd/system/$unit.d/phase3-tuple.conf /etc/systemd/system/$unit.d/qualification-probe.conf"
            ;;
        botnote-web.socket)
            expected=
            ;;
        botnote-sync-worker.service)
            expected="/run/systemd/system/$unit.d/phase3-tuple.conf"
            ;;
        *) exit 1 ;;
    esac
'''),
):
    path = payload / name
    text = path.read_text()
    if text.count(old) != 1:
        raise SystemExit(f'unexpected release fixture: {name}')
    path.write_text(text.replace(old, new))
PY
COPYFILE_DISABLE=1 tar -cf "$stage/seed/payload.tar" -C "$payload" .
(cd "$stage/seed" && shasum -a 256 payload.tar > payload.sha256)
hdiutil makehybrid -quiet -iso -joliet -default-volume-name CIDATA \
    -o "$output/qualification.iso" "$stage/seed"
for name in payload.tar payload.sha256 bootstrap-guest.sh user-data meta-data network-config; do
    bsdtar -xOf "$output/qualification.iso" "$name" | cmp - "$stage/seed/$name"
done
(cd "$output" && shasum -a 256 qualification.iso > image.sha256)
