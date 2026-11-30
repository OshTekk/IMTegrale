#!/usr/bin/env bash
# Install the synthetic 0029 tuple without registering any Debian packages.
set -euo pipefail
umask 022

media=$(realpath "$1")
root=$2
test ! -e "$root" && test ! -L "$root"
mkdir -m 0755 "$root"
release="$root/releases/0029"
install -d -m 0755 "$release/source" "$release/debian"
install -d -m 0755 "$root/python"
tar -xzf "$media/python-311-arm64.tar.gz" -C "$root/python"
"$root/python/bin/python3.11" -c 'import sys; assert sys.version_info[:3] == (3, 11, 18)'
tar -xzf "$media/0029/source.tar.gz" -C "$release/source"
cp -R "$media/0029/frontend" "$release/frontend"
cmp "$media/0029/requirements.lock" "$release/source/deploy/requirements.lock"
install -d -m 0755 "$release/units"
install -m 0644 "$media/units"/botnote-phase3-{postgres,web,calendar}.service "$release/units/"

"$root/python/bin/python3.11" -m venv --without-pip "$release/runtime"
python="$release/runtime/bin/python"
pip=("$python" -m pip --quiet --disable-pip-version-check --no-cache-dir)
tooling=("$media"/build-0029/pip-26.3-*.whl)
test "${#tooling[@]}" -eq 1
PYTHONPATH="${tooling[0]}" "${pip[@]}" install --no-index "${tooling[0]}" \
    "$media"/build-0029/setuptools-84.1.0-*.whl
"${pip[@]}" install --no-index --find-links "$media/wheels-0029" -r "$media/0029/requirements.lock"
"${pip[@]}" install --no-index --no-deps "$media"/0029/wheel/*.whl
"${pip[@]}" check

for package in postgresql-15 postgresql-client-15 libpq5 libxslt1.1 libllvm14 libz3-4 libedit2 age; do
    archive=("$media/debian-packages/${package}_"*.deb)
    test "${#archive[@]}" -eq 1
    dpkg-deb --extract "${archive[0]}" "$release/debian"
done
cat > "$release/pg" <<'EOF'
#!/bin/sh
set -eu
release=$(dirname "$(readlink -f "$0")")
command=$1
shift
case "$command" in
    createdb|createuser|initdb|pg_ctl|pg_dump|pg_isready|pg_restore|postgres|psql) ;;
    *) exit 2 ;;
esac
export LD_LIBRARY_PATH="$release/debian/usr/lib/aarch64-linux-gnu"
exec "$release/debian/usr/lib/postgresql/15/bin/$command" "$@"
EOF
chmod 0755 "$release/pg"
ln -s debian/usr/bin/age "$release/age"
ln -s debian/usr/bin/age-keygen "$release/age-keygen"
"$release/pg" postgres --version
"$release/age" --version
chmod -R a+rX "$root/python" "$release"
ln -s releases/0029 "$root/current"
ln -s current/runtime "$root/runtime"
