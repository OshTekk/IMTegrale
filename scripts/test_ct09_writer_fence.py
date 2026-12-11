"""Synthetic fixture only: reload, old writer, prepared work, and return."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import time

import psycopg

PG = Path("/opt/homebrew/opt/postgresql@15/bin")
PORT = "57290"


def run(*args):
    return sp.run(args, check=True, capture_output=True, timeout=30,
                  env={k: v for k, v in os.environ.items() if not k.startswith("PG")}).stdout


def publish(path, data):
    new = path.with_suffix(".fixture-new")
    with new.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    new.replace(path)


def exercise(root):
    d = root / "data"
    socket = root / "sock"
    socket.mkdir(mode=0o700)
    run(PG / "initdb", "-D", d, "-U", "fixture_admin", "--auth-local=trust",
        "--auth-host=reject", "--no-instructions", "--locale=C", "--encoding=UTF8")
    run(PG / "pg_ctl", "-D", d, "-w", "-t", "10", "-l", root / "log",
        "-o", f"-h '' -p {PORT} -k {socket} -c max_prepared_transactions=2", "start")
    passfile = root / "empty-passfile"
    passfile.touch(mode=0o600)
    hba = d / "pg_hba.conf"
    original = hba.read_bytes()

    def connect(user):
        return psycopg.connect(host=str(socket), port=PORT, dbname="postgres",
                               user=user, autocommit=True, connect_timeout=3,
                               passfile=str(passfile))
    with connect("fixture_admin") as admin:
        sql = lambda q: admin.execute(q).fetchone()[0]
        assert sql("SELECT current_setting('listen_addresses') = '' AND inet_server_addr() IS NULL")
        admin.execute("CREATE ROLE fixture_writer LOGIN NOSUPERUSER")
        admin.execute("CREATE ROLE fixture_monitor LOGIN NOSUPERUSER")
        admin.execute("CREATE TABLE witness(k int PRIMARY KEY, score int)")
        admin.execute("INSERT INTO witness VALUES (1, 0)")
        admin.execute("GRANT SELECT, UPDATE ON witness TO fixture_writer")
        admin.execute("GRANT SELECT ON witness TO fixture_monitor")
        admin.execute("ALTER ROLE fixture_monitor SET default_transaction_read_only TO on")

        def reload(data):
            before = sql("SELECT pg_conf_load_time()")
            publish(hba, data)
            assert sql("SELECT pg_reload_conf()")
            end = time.monotonic() + 3
            while sql("SELECT pg_conf_load_time()") <= before:
                assert time.monotonic() < end
                time.sleep(.025)
            assert sql("SELECT NOT EXISTS (SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)")

        def denied():
            try:
                with connect("fixture_writer"):
                    raise AssertionError("fresh writer reached the fixture")
            except psycopg.OperationalError as exc:
                assert "pg_hba.conf rejects connection" in str(exc)

        def writers():
            return sql("SELECT count(*) FROM pg_stat_activity WHERE usename='fixture_writer' AND datname=current_database()")

        def prepared():
            return sql("SELECT count(*) FROM pg_prepared_xacts WHERE database=current_database()")

        fence = (b"local all fixture_admin,fixture_monitor trust\n"
                 b"local all all reject\n")
        with connect("fixture_writer") as before_fence:
            assert writers() == 1
            reload(fence)
            denied()
            # RED: HBA reload rejects a new session, not an already authenticated one.
            before_fence.execute("UPDATE witness SET score=1 WHERE k=1")
            assert sql("SELECT score FROM witness") == 1
            print("RED_OLD_SESSION_WRITES_AFTER_NEW_WRITER_DENIAL")
            before_fence.execute("BEGIN")
            before_fence.execute("UPDATE witness SET score=2 WHERE k=1")
            before_fence.execute("PREPARE TRANSACTION 'fixture-uncommitted'")
        end = time.monotonic() + 3
        while writers():
            assert time.monotonic() < end
            time.sleep(.025)
        assert prepared() == 1
        print("RED_NO_WRITER_SESSION_BUT_PREPARED_WRITE_REMAINS")
        # Settle only our deliberate synthetic transaction; never do this to production work.
        admin.execute("ROLLBACK PREPARED 'fixture-uncommitted'")
        assert writers() == prepared() == 0
        denied()
        with connect("fixture_monitor") as monitor:
            assert monitor.execute("SELECT score FROM witness").fetchone() == (1,)
            try:
                monitor.execute("UPDATE witness SET score=4 WHERE k=1")
                raise AssertionError("read-only monitor wrote")
            except psycopg.errors.ReadOnlySqlTransaction:
                pass
        archive = run(PG / "pg_dump", "-w", "-Fc", "-h", socket, "-p", PORT,
                      "-U", "fixture_monitor", "-t", "public.witness", "postgres")
        assert archive.startswith(b"PGDMP")
        assert writers() == prepared() == 0
        print("GREEN_FRESH_WRITER_DENIED_DRAIN_COMPLETE_MONITOR_DUMP_OK")
        reload(original)
        assert hba.read_bytes() == original
        with connect("fixture_writer") as after_fence:
            after_fence.execute("UPDATE witness SET score=3 WHERE k=1")
        assert sql("SELECT score FROM witness") == 3
        print("GREEN_ORIGINAL_HBA_AND_WRITER_RESTORED")


def main():
    if not __debug__ or os.geteuid() == 0:
        raise SystemExit("fixture requires assertions and a non-root account")
    os.umask(0o077)
    assert run(PG / "postgres", "--version").split()[2] == b"15.20"
    root = Path(tempfile.mkdtemp(prefix="imt-ct09-writer-", dir="/tmp"))
    try:
        exercise(root)
    finally:
        if (root / "data" / "postmaster.pid").exists():
            run(PG / "pg_ctl", "-D", root / "data", "-m", "fast", "-w", "-t", "10", "stop")
        shutil.rmtree(root)
    print("CLEANUP_OK")


if __name__ == "__main__":
    main()
