#!/usr/bin/env bash
# Sourced by the sealed, NIC-free 0033 bootstrap after both runtimes are built.

phase3_prepare() {
    local payload=$PWD/phase3 stage=/opt/botnote-staging/candidate
    local candidate=/opt/botnote-lab/0033 runtime=/opt/botnote-lab/0033/runtime
    local timer=botnote-staging-qualification.timer service=botnote-staging-qualification.service
    local dropin=/run/systemd/system/botnote-staging-qualification.timer.d
    local deadline cursor unit

    test "$(dpkg-query -W -f='${Version}' unattended-upgrades 2>/dev/null || true)" != '' ||
        apt-get -qy --no-install-recommends -o Dir::Etc::sourcelist=/dev/null \
            -o Dir::Etc::sourceparts=- -o Dir::State::lists=/var/lib/apt/botnote-empty-lists \
            install "$payload"/debs/*.deb
    systemctl stop apt-daily.timer apt-daily-upgrade.timer apt-daily.service apt-daily-upgrade.service
    install -m 0644 "$payload/unattended-upgrades-lxc.conf" /etc/apt/apt.conf.d/99botnote-lab
    install -Dm 0644 "$payload/apt-daily-upgrade-lxc.timer.conf" \
        /run/systemd/system/apt-daily-upgrade.timer.d/botnote.conf
    systemctl daemon-reload
    systemd-analyze verify apt-daily-upgrade.timer
    apt-config dump | grep -Fx 'Unattended-Upgrade::Automatic-Reboot "false";'
    dpkg-query -W > /run/botnote-packages.before
    APT_CONFIG="$payload/apt-offline.conf" timeout 40 unattended-upgrade --dry-run --debug > /run/botnote-apt.log 2>&1
    dpkg-query -W | cmp - /run/botnote-packages.before
    echo 'BOTNOTE_PHASE3_APT dry_run=yes packages=unchanged'

    test "$("$runtime/bin/python" -c 'import soupsieve; print(soupsieve.__version__)')" = 4.0
    install -d -m 0755 "$stage"
    cp -a "$candidate/source" "$stage/source"
    install -m 0644 "$payload/test_postgres_local.py" "$stage/source/scripts/test_postgres_local.py"
    useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin botnote-qualification
    "$runtime/bin/python" -m venv "$stage/runtime"
    "$stage/runtime/bin/python" -m pip --quiet --disable-pip-version-check install --no-index \
        --find-links "$PWD/wheels-0029" --find-links "$payload/wheels" \
        -r "$payload/runtime.lock" -r "$payload/fixtures.lock"
    "$stage/runtime/bin/python" -m pip check
    test "$("$stage/runtime/bin/python" -c 'import soupsieve; print(soupsieve.__version__)')" = 4.1.3
    chmod -R a+rX "$stage/runtime"

    install -m 0644 "$payload/$timer" "$payload/$service" /run/systemd/system/
    systemctl daemon-reload
    systemd-analyze verify "$timer" "$service"
    systemd-analyze calendar 'Mon *-*-* 02:00:00 Europe/Paris'
    systemctl start "$timer"
    systemctl show "$timer" -p TimersCalendar --value | grep -F 'Mon *-*-* 02:00:00 Europe/Paris'
    systemctl stop "$timer"
    install -d "$dropin"
    printf '[Timer]\nOnCalendar=\nOnActiveSec=2s\nAccuracySec=1s\n' > "$dropin/rehearsal.conf"
    systemctl daemon-reload
    systemctl start "$timer"
    deadline=$((SECONDS + 125))
    until test "$(systemctl show "$service" -p ExecMainStartTimestampMonotonic --value)" -gt 0 &&
        test "$(systemctl show "$service" -p ActiveState --value)" != activating; do
        if (( SECONDS >= deadline )); then return 1; fi
        sleep 1
    done
    journalctl -u "$service" -o cat --no-pager
    test "$(systemctl show "$service" -p Result --value)" = success
    test "$(systemctl show "$service" -p ExecMainStatus --value)" = 0
    journalctl -u "$service" -o cat --no-pager | grep -Fx 'Academic qualification passed'
    echo 'BOTNOTE_PHASE3_TIMER trigger=elapsed golden=pass soupsieve=4.0,4.1.3'
    systemctl stop "$timer"
    journalctl --sync
    cursor=$(journalctl -u "$service" -n 1 -o cat --show-cursor --no-pager | sed -n 's/^-- cursor: //p')
    test -n "$cursor"
    systemctl start "$service"
    journalctl --sync
    journalctl -u "$service" --after-cursor="$cursor" -o cat --no-pager | grep -Fx 'Academic qualification passed'
    echo 'BOTNOTE_PHASE3_MANUAL golden=pass'
    systemctl stop "$service"
    test "$(systemctl is-enabled "$timer" 2>/dev/null || true)" = disabled
    test "$(systemctl show "$timer" -p ActiveState --value)" = inactive
    rm -f "/run/systemd/system/$timer" "/run/systemd/system/$service" "$dropin/rehearsal.conf"
    systemctl daemon-reload
    echo 'BOTNOTE_PHASE3_TIMER_CLEANUP disabled=yes inactive=yes'

    # Use the qualified version only in the unpublished candidate runtime.
    "$runtime/bin/python" -m pip --quiet --disable-pip-version-check install --no-index \
        --no-deps "$payload"/wheels/soupsieve-4.1.3-*.whl
    "$runtime/bin/python" -m pip check
    test "$("$runtime/bin/python" -c 'import soupsieve; print(soupsieve.__version__)')" = 4.1.3
    chmod -R a+rX "$runtime"

    # Preserve the sealed unit files. Only this temporary guest uses the tuple layout.
    for unit in botnote-web.service botnote-sync-worker.service botnote-job-worker@.service botnote-scheduler.service; do
        install -d "/run/systemd/system/$unit.d"
        printf '[Service]\nWorkingDirectory=/opt/botnote/current/source\n' \
            > "/run/systemd/system/$unit.d/phase3-tuple.conf"
    done
}
