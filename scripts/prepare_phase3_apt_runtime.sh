#!/usr/bin/env bash
# Assemble the 0029 runtime payload separately from the signed APT mirror.
set -euo pipefail
umask 077

if (( $# != 4 )); then
    echo 'Usage: prepare_phase3_apt_runtime.sh RELEASE_ISO PYTHON_TAR PYTHON_SHA256 NEW_OUTPUT' >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")" && pwd)
seed=$(realpath "$1")
python=$(realpath "$2")
python_sha=$3
output=$4
[[ $python_sha =~ ^[a-f0-9]{64}$ ]]
printf '%s  %s\n' \
    983bb6da1e157ae1febf0a062b6e175d3b572b65c428f79ab3e7ec4cb52b56ae "$seed" \
    "$python_sha" "$python" | shasum -a 256 --status -c -

mkdir -m 0700 "$output"
stage=$(mktemp -d "$output/stage.XXXXXXXX")
trap 'rm -r -- "$stage"' EXIT
mkdir "$stage/payload"
bsdtar -xOf "$seed" payload.tar | tar -xf - -C "$stage/payload" ./0029 ./build-0029 ./wheels-0029
packages=(postgresql-15 postgresql-client-15 libpq5 libxslt1.1 libllvm14 libz3-4 libedit2 age)
patterns=()
for package in "${packages[@]}"; do patterns+=("./debian-packages/${package}_*.deb"); done
bsdtar -xOf "$seed" payload.tar | bsdtar -xf - -C "$stage/payload" "${patterns[@]}"
cp "$python" "$stage/payload/python-311-arm64.tar.gz"
cp -R "$repo/phase3_apt_units" "$stage/payload/units"
mkdir "$stage/image"
cp "$repo/phase3_apt_runtime.sh" "$stage/image/install-runtime.sh"

COPYFILE_DISABLE=1 tar --no-xattrs -czf "$stage/image/runtime.tar.gz" -C "$stage/payload" .
(cd "$stage/image" && shasum -a 256 runtime.tar.gz install-runtime.sh > runtime.sha256)
hdiutil makehybrid -quiet -iso -joliet -default-volume-name BOTNOTEAPT \
    -o "$output/runtime.iso" "$stage/image"
for item in runtime.tar.gz install-runtime.sh runtime.sha256; do
    bsdtar -xOf "$output/runtime.iso" "$item" | cmp "$stage/image/$item" -
done
(cd "$output" && shasum -a 256 runtime.iso > image.sha256)
