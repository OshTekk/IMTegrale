\set ON_ERROR_STOP on

DO $provision$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'botnote-sync') THEN
        CREATE ROLE "botnote-sync"
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            NOBYPASSRLS;
    ELSE
        ALTER ROLE "botnote-sync"
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            NOBYPASSRLS;
    END IF;
END
$provision$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM "botnote-sync";
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM "botnote-sync";
DO $grant_connect$
BEGIN
    EXECUTE format(
        'GRANT CONNECT ON DATABASE %I TO "botnote-sync"',
        current_database()
    );
END
$grant_connect$;
GRANT USAGE ON SCHEMA public TO "botnote-sync";
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    notes,
    ue_settings,
    events,
    sync_requests,
    pass_system_state,
    pass_operations,
    pass_service_sessions,
    pass_denials,
    auth_attempts,
    auth_throttle_states,
    cohort_pulses,
    leaderboard_profiles,
    durable_jobs,
    notification_outbox,
    runtime_heartbeats
TO "botnote-sync";
GRANT SELECT, UPDATE ON TABLE accounts TO "botnote-sync";
DO $imt_login$
BEGIN
    IF EXISTS (SELECT 1 FROM alembic_version WHERE version_num IN ('0032', '0033')) THEN
        GRANT INSERT ON TABLE accounts TO "botnote-sync";
    END IF;
END
$imt_login$;
GRANT SELECT ON TABLE imt_sync_credentials TO "botnote-sync";
GRANT UPDATE (
    encrypted_envelope,
    envelope_version,
    key_id,
    credential_generation,
    state,
    last_used_at,
    last_success_at,
    last_failure_at,
    failure_count,
    revoked_at,
    revoked_reason,
    updated_at
) ON TABLE imt_sync_credentials TO "botnote-sync";
GRANT USAGE, SELECT ON SEQUENCE
    auth_attempts_id_seq,
    events_id_seq,
    pass_denials_id_seq
TO "botnote-sync";

-- On 0031+, separate journal DDL ownership from both runtime identities.
DO $academic$
BEGIN
    IF to_regclass('public.academic_imports') IS NULL THEN
        RETURN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'botnote-academic-maintenance') THEN
        CREATE ROLE "botnote-academic-maintenance"
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
    END IF;
    ALTER TABLE public.academic_imports OWNER TO "botnote-academic-maintenance";
    ALTER TABLE public.academic_changes OWNER TO "botnote-academic-maintenance";
    ALTER FUNCTION public.protect_academic_history() OWNER TO "botnote-academic-maintenance";
    GRANT SELECT, INSERT ON public.academic_imports, public.academic_changes TO "botnote-sync";
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'botnote') THEN
        REVOKE ALL ON public.academic_imports, public.academic_changes FROM botnote;
        GRANT SELECT, INSERT ON public.academic_imports, public.academic_changes TO botnote;
    END IF;
END
$academic$;
