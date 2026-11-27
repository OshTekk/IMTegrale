"""Run the PostgreSQL contract suite on a fresh, private, TCP-disabled cluster.

Usage: python scripts/test_postgres_local.py [pytest arguments]
Requires PostgreSQL binaries on PATH and the existing application dev dependencies.
Never accepts a database URL or reuses an existing cluster.
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    binaries = {name: shutil.which(name) for name in ("initdb", "pg_ctl", "createdb")}
    if not all(binaries.values()):
        raise SystemExit("Requires local initdb, pg_ctl and createdb; no installation is attempted")
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="imtegrale-pg-") as temporary:
        root = Path(temporary).resolve()
        socket = root / "socket"
        socket.mkdir(mode=0o700)
        data = root / "data"
        # A unique private socket directory isolates even the fixed port number.
        port = "55439"
        environment = dict(os.environ)
        environment.update(
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(repo / "backend"),
            BOTNOTE_ENVIRONMENT="test",
            BOTNOTE_CREDENTIAL_KEY=base64.urlsafe_b64encode(b"p" * 32).decode(),
            BOTNOTE_TOKEN_PEPPER="disposable-postgres-test-pepper-only",
        )
        url = f"postgresql+psycopg:///imtegrale_contracts_test?host={socket}&port={port}"
        environment["BOTNOTE_DATABASE_URL"] = url
        environment["BOTNOTE_POSTGRES_TEST_URL"] = url

        def run(arguments: list[str], **kwargs) -> subprocess.CompletedProcess:
            return subprocess.run(arguments, cwd=repo, env=environment, check=True, **kwargs)

        started = False
        with (root / "bootstrap.log").open("w") as log:
            try:
                run(
                    [binaries["initdb"], "-D", str(data), "-A", "trust", "--no-locale", "-E", "UTF8"],
                    stdout=log,
                    stderr=log,
                )
                run(
                    [
                        binaries["pg_ctl"],
                        "-D",
                        str(data),
                        "-l",
                        str(root / "server.log"),
                        "-o",
                        f"-c listen_addresses= -c unix_socket_directories={socket} "
                        f"-c unix_socket_permissions=0700 -p {port}",
                        "-w",
                        "start",
                    ],
                    stdout=log,
                    stderr=log,
                )
                started = True
                run([binaries["createdb"], "-h", str(socket), "-p", port, "imtegrale_contracts_test"])
                run([sys.executable, "-m", "alembic", "upgrade", "head"])
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "backend/postgres_tests",
                        "-p",
                        "no:cacheprovider",
                        *sys.argv[1:],
                    ],
                    cwd=repo,
                    env=environment,
                    check=False,
                )
                return result.returncode
            except subprocess.CalledProcessError:
                print((root / "bootstrap.log").read_text(errors="replace"), file=sys.stderr, end="")
                raise
            finally:
                if started:
                    # Stop only the cluster this invocation created before deleting it.
                    run(
                        [binaries["pg_ctl"], "-D", str(data), "-m", "fast", "-w", "stop"],
                        stdout=log,
                        stderr=log,
                    )


if __name__ == "__main__":
    raise SystemExit(main())
