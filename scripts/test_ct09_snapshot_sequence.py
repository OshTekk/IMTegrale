#!/usr/bin/env python3
"""Local-only fixture: exported snapshot + age restore, with sequence drift."""

import os
import select
import shutil
from pathlib import Path
import subprocess as sp
import tempfile

PG = Path("/opt/homebrew/opt/postgresql@15/bin")
BIN = Path("/opt/homebrew/bin")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "AGE_"))}
PORT = "57130"


def run(*args, data=None):
    return sp.run(
        args, check=True, input=data, capture_output=True, timeout=30, env=ENV
    ).stdout


def conn(root, name):
    return ["-h", str(root / name / "s"), "-p", PORT, "-U", "witness_admin"]


def sql(root, name, statement):
    return run(
        PG / "psql", "-XqwAt", "-v", "ON_ERROR_STOP=1",
        *conn(root, name), "-d", "witness", "-c", statement
    ).decode().strip()


def restore(root, ident, target, advance):
    def seq(name):
        return sql(root, name, "SELECT last_value,is_called FROM witness_data_id_seq")

    # Keep the exported snapshot open through pg_dump. No writer fencing is
    # claimed: in the red case another connection deliberately calls nextval.
    with sp.Popen(
        [PG / "psql", "-XqwAt", "-v", "ON_ERROR_STOP=1",
         *conn(root, "src"), "-d", "witness"],
        stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, env=ENV
    ) as exporter:
        try:
            exporter.stdin.write(
                b"BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
                b"SELECT pg_export_snapshot();\n"
            )
            exporter.stdin.flush()
            # Bound even the read of the witness. The fixture uses short output.
            assert select.select([exporter.stdout], [], [], 5)[0]
            snap = exporter.stdout.readline().decode().strip()
            assert snap and all(c in "0123456789ABCDEF-" for c in snap)
            before = seq("src")
            assert before == "2|t"
            if advance:
                assert sql(root, "src", "SELECT nextval('witness_data_id_seq')") == "3"
            dump = run(
                PG / "pg_dump", "-w", "-Fc", "--snapshot", snap,
                *conn(root, "src"), "-d", "witness",
            )
            after = seq("src")
            exporter.stdin.write(b"ROLLBACK;\n\\q\n")
            exporter.stdin.flush()
            assert exporter.wait(timeout=5) == 0
        finally:
            if exporter.poll() is None:
                exporter.kill()
                exporter.wait(timeout=5)

    recipient = run(BIN / "age-keygen", "-y", ident).strip()
    encrypted = root / (target + ".age")
    encrypted.write_bytes(run(BIN / "age", "-r", recipient, data=dump))
    run(
        PG / "pg_restore", "-w", "--exit-on-error", "--single-transaction",
        *conn(root, target), "-d", "witness",
        data=run(BIN / "age", "-d", "-i", ident, encrypted),
    )
    rows = "SELECT string_agg(id || ':' || label, ',' ORDER BY id) FROM witness_data"
    assert sql(root, "src", rows) == sql(root, target, rows) == "1:synthetic-a,2:synthetic-b"
    expected = "3|t" if advance else before
    assert seq(target) == after == expected
    # Check the app-visible consequence on the disposable restore only.
    next_id = sql(root, target, "INSERT INTO witness_data(label) VALUES ('probe') RETURNING id")
    assert next_id == ("4" if advance else "3")
    return before == after


def main():
    if not __debug__ or os.geteuid() == 0:
        raise SystemExit("fixture requires assertions and a non-root account")
    os.umask(0o077)
    assert run(PG / "postgres", "--version").split()[2] == b"15.20"
    root = Path(tempfile.mkdtemp(prefix="imt-ct09-seq-", dir="/tmp"))
    names = ("src", "nominal", "drift")
    try:
        for name in names:
            d = root / name
            (d / "s").mkdir(parents=True, mode=0o700)
            run(
                PG / "initdb", "-D", d / "data", "-U", "witness_admin",
                "--auth-local=trust", "--auth-host=reject", "--no-instructions",
                "--locale=C", "--encoding=UTF8",
            )
            run(
                PG / "pg_ctl", "-D", d / "data", "-w", "-t", "8",
                "-l", d / "log", "-o", f"-h '' -p {PORT} -k {d / 's'}", "start",
            )
            run(PG / "createdb", *conn(root, name), "witness")
            assert sql(
                root, name, "SELECT current_setting('listen_addresses') = '' AND inet_server_addr() IS NULL"
            ) == "t"
        assert len({sql(root, n, "SELECT system_identifier FROM pg_control_system()") for n in names}) == 3
        sql(
            root, "src",
            "CREATE TABLE witness_data (id serial PRIMARY KEY, label text NOT NULL);"
            "INSERT INTO witness_data(label) VALUES ('synthetic-a'), ('synthetic-b');",
        )
        ident = root / "temp.key"
        run(BIN / "age-keygen", "-pq=false", "-o", ident)
        assert restore(root, ident, "nominal", advance=False)
        print("PASS stable sequence: two rows and next ID 3")
        assert not restore(root, ident, "drift", advance=True)
        print("PASS reject drift: same two rows, but next ID 4")
    finally:
        failed = []
        for name in reversed(names):
            data = root / name / "data"
            if (data / "postmaster.pid").exists():
                try:
                    run(PG / "pg_ctl", "-D", data, "-m", "fast", "-w", "-t", "8", "stop")
                except sp.SubprocessError:
                    failed.append(data)
        assert not failed, "synthetic cluster shutdown failed"
        shutil.rmtree(root)
    assert not root.exists()
    print("PASS cleanup: three private, Unix-socket-only clusters")


if __name__ == "__main__":
    main()
