from __future__ import annotations

import argparse
import json
import os
import pwd
import socket
import ssl
import sys
from pathlib import Path

import uvicorn

from app.config import RuntimeRole, get_settings
from app.database import Base, SessionLocal, engine
from app.observability import configure_json_logging
from app.services.operations import operational_alert_codes
from app.services.sync import sync_account, sync_all_accounts, sync_due_accounts
from app.services.worker_runtime import ISOLATED_SYNC_RUNTIME_DETAILS, run_general_worker, run_worker


def _runtime_role(command: str, worker_kind: str | None = None) -> RuntimeRole:
    if command == "serve":
        return RuntimeRole.WEB
    if command in {"sync", "sync-all", "sync-worker"}:
        return RuntimeRole.SYNC
    if command == "sync-due":
        return RuntimeRole.SCHEDULER
    if command == "operations-check":
        return RuntimeRole.OPERATIONS
    if command == "operational-sequence":
        return RuntimeRole.OPERATIONS
    if command == "pass-sessions-migrate-hpke":
        return RuntimeRole.SYNC_MIGRATION
    if command == "hpke-rotate-envelopes":
        return RuntimeRole.HPKE_ROTATION
    if command == "worker":
        return RuntimeRole(worker_kind or "")
    return RuntimeRole.CLI


def _load_sync_runtime_context():  # noqa: ANN202
    from app.services.sync_worker_credentials import (
        SyncWorkerCredentialError,
        build_sync_runtime_context,
        load_sync_worker_credentials,
        self_test_sync_worker_credentials,
    )

    settings = get_settings()
    if settings.environment == "production":
        try:
            runtime_username = pwd.getpwuid(os.geteuid()).pw_name
        except KeyError:
            raise SystemExit("SYNC_WORKER_IDENTITY_INVALID") from None
        if runtime_username != "botnote-sync":
            raise SystemExit("SYNC_WORKER_IDENTITY_INVALID")
    try:
        credentials = load_sync_worker_credentials()
        self_test_sync_worker_credentials(credentials)
    except SyncWorkerCredentialError as exc:
        raise SystemExit(exc.code) from None
    return build_sync_runtime_context(credentials)


def _load_sync_migration_runtime_context():  # noqa: ANN202
    from app.security import cipher_for

    runtime = _load_sync_runtime_context()
    return runtime, cipher_for(get_settings())


def _run_isolated_sync_worker() -> None:
    run_worker(
        "sync",
        runtime_details=ISOLATED_SYNC_RUNTIME_DETAILS,
        sync_runtime=_load_sync_runtime_context(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="botnote")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.add_argument("--systemd-socket", action="store_true")

    sync = subparsers.add_parser("sync")
    sync.add_argument("--account", required=True)

    subparsers.add_parser("sync-all")
    subparsers.add_parser("sync-due")
    subparsers.add_parser("sync-worker")
    worker = subparsers.add_parser("worker")
    worker.add_argument("kind", choices=("calendar", "outbox", "scheduler", "general"))
    subparsers.add_parser("create-schema")
    admin_bootstrap = subparsers.add_parser("admin-bootstrap")
    admin_bootstrap.add_argument("--username", required=True)
    admin_bootstrap.add_argument("--output", required=True)
    key_rotation = subparsers.add_parser("keys-reencrypt")
    key_rotation.add_argument("--batch-size", type=int, default=100)
    key_rotation.add_argument("--dry-run", action="store_true")
    key_rotation.add_argument("--limit", type=int)
    subparsers.add_parser("operations-check")
    leaderboard_repair = subparsers.add_parser("leaderboard-repair")
    leaderboard_repair.add_argument("--account", required=True)
    leaderboard_repair.add_argument("--apply", action="store_true")
    academic_replay = subparsers.add_parser(
        "academic-replay", help="Comparer des captures académiques synthétiques",
    )
    academic_replay.add_argument("--account", required=True)
    pass_source = academic_replay.add_mutually_exclusive_group(required=True)
    pass_source.add_argument("--pass-html", type=Path)
    pass_source.add_argument("--pass-archive", type=Path)
    academic_replay.add_argument("--hub-json", type=Path)
    academic_replay.add_argument("--hub-archive", type=Path)
    academic_replay.add_argument("--age-identity", type=Path)
    academic_replay.add_argument("--captured-at")
    academic_replay.add_argument("--parser-version")
    academic_replay.add_argument("--partial-pass", action="store_true")
    academic_replay.add_argument("--apply", action="store_true")
    subparsers.add_parser("academic-archive-prune", help="Effacer les captures académiques expirées")
    operational_sequence = subparsers.add_parser("operational-sequence")
    operational_sequence.add_argument(
        "mode",
        nargs="?",
        choices=("check", "apply"),
        default="check",
    )
    operational_sequence.add_argument("--confirm")
    operational_sequence.add_argument("--quiescent", action="store_true")
    session_migration = subparsers.add_parser("pass-sessions-migrate-hpke")
    session_migration.add_argument("--dry-run", action="store_true")
    session_migration.add_argument("--verify-only", action="store_true")
    session_migration.add_argument("--batch-size", type=int, default=50)
    session_migration.add_argument("--limit", type=int)
    revoke_sessions = subparsers.add_parser("pass-sessions-revoke-all")
    revoke_sessions.add_argument(
        "--reason",
        choices=("database_restored", "key_lost"),
        required=True,
    )
    revoke_sessions.add_argument("--dry-run", action="store_true")
    revoke_sessions.add_argument(
        "--confirm",
        choices=("REVOKE-ALL-PASS-SESSIONS",),
    )
    revoke_credentials = subparsers.add_parser("sync-credentials-revoke-all")
    revoke_credentials.add_argument(
        "--reason",
        choices=("database_restored", "operator_revoked"),
        required=True,
    )
    revoke_credentials.add_argument("--dry-run", action="store_true")
    revoke_credentials.add_argument(
        "--confirm",
        choices=("REVOKE-ALL-SYNC-CREDENTIALS",),
    )
    hpke_rotation = subparsers.add_parser("hpke-rotate-envelopes")
    hpke_rotation.add_argument(
        "--purpose",
        choices=("pass-service-session", "imt-sync-credential", "all"),
        required=True,
    )
    hpke_rotation.add_argument("--source-key-id", action="append", required=True)
    hpke_rotation.add_argument("--target-key-id", action="append", required=True)
    hpke_rotation.add_argument("--batch-size", type=int, default=50)
    hpke_rotation_mode = hpke_rotation.add_mutually_exclusive_group()
    hpke_rotation_mode.add_argument("--dry-run", action="store_true")
    hpke_rotation_mode.add_argument("--verify-only", action="store_true")
    hpke_rotation.add_argument(
        "--confirm",
        choices=("ROTATE-HPKE-ENVELOPES",),
    )

    args = parser.parse_args()
    configure_json_logging(stream=sys.stderr if args.command == "academic-replay" else None)
    settings = get_settings()
    settings.validate_for_runtime(_runtime_role(args.command, getattr(args, "kind", None)))

    if args.command == "academic-replay":
        from app.services.academic_archive import AcademicArchiveError
        from app.services.academic_replay import (
            read_archived_replay_batch,
            read_replay_batch,
            replay_academic_batch,
            validate_replay_database,
        )
        from app.services.imt import ImtFetchError

        try:
            with SessionLocal() as db:
                if args.pass_archive is not None:
                    if args.age_identity is None or any((
                        args.hub_json, args.captured_at, args.parser_version,
                    )):
                        raise ValueError("L’archive requiert une identité age et sa propre provenance")
                    validate_replay_database(db, settings.environment)
                    batch = read_archived_replay_batch(
                        args.pass_archive, args.hub_archive, args.age_identity,
                        complete_pass=not args.partial_pass,
                    )
                else:
                    if any((args.age_identity, args.hub_archive)) or not all((
                        args.captured_at, args.parser_version,
                    )):
                        raise ValueError("Indiquer l’horodatage et la version des fixtures en clair")
                    batch = read_replay_batch(
                        args.pass_html, args.hub_json, captured_at=args.captured_at,
                        complete_pass=not args.partial_pass, parser_version=args.parser_version,
                    )
                report = replay_academic_batch(
                    db, account_id=args.account, batch=batch, environment=settings.environment,
                )
                if args.apply:
                    db.commit()
                else:
                    db.rollback()
        except (ValueError, OSError, ImtFetchError, AcademicArchiveError) as exc:
            parser.error(str(exc))
        report["mode"] = "apply" if args.apply else "dry-run"
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    elif args.command == "academic-archive-prune":
        from app.services.academic_archive import AcademicArchiveError, purge_academic_archive

        if settings.academic_archive_dir is None:
            parser.error("Le répertoire de capture académique doit être configuré")
        try:
            removed = purge_academic_archive(settings.academic_archive_dir)
            print(json.dumps({"expired_captures_removed": removed}))
        except AcademicArchiveError as exc:
            parser.error(str(exc))
    elif args.command == "serve":
        server_options = dict(
            host=args.host,
            port=args.port,
            workers=1,
            proxy_headers=False,
            server_header=False,
            # Nginx owns the deliberately redacted access log. Uvicorn's default
            # formatter includes request paths, which may contain private content IDs.
            access_log=False,
            log_config=None,
            ssl_certfile=str(settings.backend_tls_cert),
            ssl_keyfile=str(settings.backend_tls_key),
            ssl_ca_certs=str(settings.backend_tls_ca),
            ssl_cert_reqs=ssl.CERT_REQUIRED,
            timeout_graceful_shutdown=10,
        )
        if args.systemd_socket:
            if os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
                raise SystemExit("WEB_LISTEN_SOCKET_UNAVAILABLE")
            with socket.socket(fileno=3) as listener:
                if (
                    listener.family not in {socket.AF_INET, socket.AF_INET6}
                    or not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)
                ):
                    raise SystemExit("WEB_LISTEN_SOCKET_INVALID")
                listener.set_inheritable(False)
                uvicorn.Server(uvicorn.Config("app.main:app", **server_options)).run(sockets=[listener])
        else:
            uvicorn.run("app.main:app", **server_options)
    elif args.command == "sync":
        print(
            json.dumps(
                sync_account(
                    args.account,
                    sync_runtime=_load_sync_runtime_context(),
                ),
                ensure_ascii=False,
            )
        )
    elif args.command == "sync-all":
        results = sync_all_accounts(sync_runtime=_load_sync_runtime_context())
        print(json.dumps(results, ensure_ascii=False))
        if any(not item["ok"] for item in results):
            raise SystemExit(1)
    elif args.command == "sync-due":
        results = sync_due_accounts()
        print(json.dumps(results, ensure_ascii=False))
        if any(not item["ok"] for item in results):
            raise SystemExit(1)
    elif args.command == "sync-worker":
        _run_isolated_sync_worker()
    elif args.command == "worker":
        if args.kind == "general":
            run_general_worker()
        else:
            run_worker(args.kind)
    elif args.command == "create-schema":
        Base.metadata.create_all(engine)
    elif args.command == "admin-bootstrap":
        from sqlalchemy import select

        from app.admin_security import (
            generate_admin_password,
            hash_admin_password,
            normalize_admin_username,
            write_initial_credentials,
        )
        from app.models import AdminUser

        try:
            username = normalize_admin_username(args.username)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        password = generate_admin_password()
        with SessionLocal() as db:
            if db.scalar(select(AdminUser).where(AdminUser.username == username)) is not None:
                raise SystemExit("Administrator already exists")
            write_initial_credentials(args.output, username, password)
            db.add(
                AdminUser(
                    username=username,
                    password_hash=hash_admin_password(password),
                    must_change_password=True,
                )
            )
            db.commit()
        print(json.dumps({"ok": True, "username": username, "output": args.output}))
    elif args.command == "keys-reencrypt":
        from app.services.key_rotation import reencrypt_stored_secrets

        with SessionLocal() as db:
            result = reencrypt_stored_secrets(
                db,
                batch_size=args.batch_size,
                dry_run=args.dry_run,
                max_items=args.limit,
            )
        print(json.dumps(result, sort_keys=True))
    elif args.command == "operations-check":
        with SessionLocal() as db:
            alerts = operational_alert_codes(db, settings)
        print(json.dumps({"ok": not alerts, "alerts": alerts}, sort_keys=True))
        if alerts:
            raise SystemExit(1)
    elif args.command == "leaderboard-repair":
        from app.services.leaderboard_repair import regularize_legacy_leaderboard_basis

        with SessionLocal.begin() as db:
            outcome = regularize_legacy_leaderboard_basis(db, args.account, apply=args.apply)
        print(json.dumps({"outcome": outcome}))
        if outcome == "ineligible":
            raise SystemExit(1)
    elif args.command == "operational-sequence":
        from app.operational_sequence_tool import execute_operational_sequence_operator

        receipt = execute_operational_sequence_operator(
            engine,
            mode=args.mode,
            confirmation=args.confirm,
            quiescent_attested=args.quiescent,
        )
        print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
        if not receipt["ok"]:
            raise SystemExit(1)
    elif args.command == "pass-sessions-migrate-hpke":
        from app.services.legacy_pass_session_migration import (
            migrate_legacy_service_sessions,
        )

        runtime, legacy_cipher = _load_sync_migration_runtime_context()
        result = migrate_legacy_service_sessions(
            sealer=runtime.pass_session_sealer,
            opener=runtime.pass_session_opener,
            cipher=legacy_cipher,
            dry_run=args.dry_run,
            verify_only=args.verify_only,
            batch_size=args.batch_size,
            limit=args.limit,
        )
        print(json.dumps(result, sort_keys=True))
        if result["failed"]:
            raise SystemExit(1)
    elif args.command == "pass-sessions-revoke-all":
        from app.services.legacy_pass_session_migration import (
            revoke_all_service_sessions,
        )

        try:
            result = revoke_all_service_sessions(
                reason=args.reason,
                dry_run=args.dry_run,
                confirmed=args.confirm == "REVOKE-ALL-PASS-SESSIONS",
            )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps(result, sort_keys=True))
    elif args.command == "sync-credentials-revoke-all":
        from app.imt_sync_credential_contract import (
            ImtSyncCredentialRevocationReason,
        )
        from app.services.imt_sync_credentials import (
            revoke_all_sync_credentials_operation,
        )

        try:
            with SessionLocal() as db:
                result = revoke_all_sync_credentials_operation(
                    db,
                    reason=ImtSyncCredentialRevocationReason(args.reason),
                    dry_run=args.dry_run,
                    confirmed=args.confirm == "REVOKE-ALL-SYNC-CREDENTIALS",
                )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps(result, sort_keys=True))
    elif args.command == "hpke-rotate-envelopes":
        from app.services.hpke_envelope_rotation import (
            ROTATION_PURPOSES,
            HpkeRotationError,
            load_hpke_rotation_keys,
            rotate_hpke_envelopes,
        )

        purposes = ROTATION_PURPOSES if args.purpose == "all" else (args.purpose,)
        if len(args.source_key_id) != len(purposes) or len(args.target_key_id) != len(purposes):
            raise SystemExit("HPKE_ROTATION_KEY_ID_COUNT_INVALID")
        aggregate: dict[str, dict[str, int]] = {}
        try:
            for index, purpose in enumerate(purposes):
                keys = load_hpke_rotation_keys(purpose)
                aggregate[purpose] = rotate_hpke_envelopes(
                    purpose=purpose,
                    keys=keys,
                    source_key_id=args.source_key_id[index],
                    target_key_id=args.target_key_id[index],
                    dry_run=args.dry_run,
                    verify_only=args.verify_only,
                    batch_size=args.batch_size,
                    confirmed=args.confirm == "ROTATE-HPKE-ENVELOPES",
                )
        except HpkeRotationError as exc:
            raise SystemExit(exc.code) from None
        print(json.dumps(aggregate, sort_keys=True))
        if any(
            result["failed"]
            or result["invalid_metadata"]
            or result["mixed_active"]
            or (not args.dry_run and result["remaining_source"])
            for result in aggregate.values()
        ):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
