#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
export DEBIAN_FRONTEND=noninteractive

failed() {
    printf 'BOTNOTE_0033_FAILED line=%s\n' "$1"
    for log in /root/python-{configure,build,install}.log; do
        if test -f "$log"; then tail -15 "$log"; fi
    done
    sync
    systemctl poweroff --no-block
    exit 1
}
trap 'failed "$LINENO"' ERR
test "$(hostname)" = botnote-0033-lab
test "$(ps -p 1 -o comm=)" = systemd
test "$(ls -1 /sys/class/net)" = lo
test -z "$(ip -4 route show table main)"
test -z "$(ip -6 route show table main)"
findmnt -n -o OPTIONS /mnt/botnote-support | grep -qE '(^|,)ro(,|$)'
echo BOTNOTE_0033_ISOLATED

install -d -m 0755 /opt/botnote-lab
mount -t tmpfs -o size=1800M,mode=0755 tmpfs /opt/botnote-lab
install -d -m 0755 /opt/botnote-lab/support /opt/botnote-lab/build
cd /mnt/botnote-support
sha256sum --status -c payload.sha256
tar -xf payload.tar -C /opt/botnote-lab/support
cd /opt/botnote-lab/support
install -d /etc/postgresql-common /var/lib/apt/botnote-empty-lists
printf 'create_main_cluster = false\n' > /etc/postgresql-common/createcluster.conf
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod 0755 /usr/sbin/policy-rc.d
apt-get -qy --no-install-recommends \
    -o Dir::Etc::sourcelist=/dev/null -o Dir::Etc::sourceparts=- \
    -o Dir::State::lists=/var/lib/apt/botnote-empty-lists install "$PWD"/debian-packages/*.deb
test -z "$(pg_lsclusters --no-header)"
echo BOTNOTE_LAB_PACKAGES_READY

tar -xJf Python-3.11.18.tar.xz -C /opt/botnote-lab/build
interpreter=/opt/botnote-lab/python311
(
    cd /opt/botnote-lab/build/Python-3.11.18
    ./configure --prefix="$interpreter" >/root/python-configure.log 2>&1
    make -s -j 4 >/root/python-build.log 2>&1
    make -s altinstall >/root/python-install.log 2>&1
)
echo BOTNOTE_LAB_PYTHON_READY
rm -rf /opt/botnote-lab/build
for revision in 0029 0033; do
    release="/opt/botnote-lab/$revision"
    install -d "$release/source"
    tar -xzf "$revision/source.tar.gz" -C "$release/source"
    mv "$revision/frontend" "$release/frontend"
    cmp "$revision/requirements.lock" "$release/source/deploy/requirements.lock"
    "$interpreter/bin/python3.11" -m venv "$release/runtime"
    pip=("$release/runtime/bin/python" -m pip --quiet --disable-pip-version-check --no-cache-dir)
    "${pip[@]}" install --no-index --find-links build-0029 pip==26.3 setuptools==84.1.0
    "${pip[@]}" install --no-index --find-links wheels-0029 -r "$revision/requirements.lock"
    "${pip[@]}" install --no-index --no-deps "$revision"/wheel/*.whl
    "${pip[@]}" check
done
chmod -R a+rX "$interpreter" /opt/botnote-lab/{0029,0033}
echo 'BOTNOTE_0033_RUNTIMES 0029 0033'
if test -f phase3/guest.sh; then
    # shellcheck source=scripts/phase3_guest.sh
    source phase3/guest.sh
    phase3_prepare
fi
bash guest.sh
sync
systemctl poweroff --no-block
