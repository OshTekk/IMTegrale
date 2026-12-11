-- Single diagnostic snapshot. Input is a digest of sorted, newline-joined IDs.
-- Do not supply raw historical IDs or run against an unapproved target.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '4s';
SET LOCAL lock_timeout = '1s';
SET LOCAL search_path = pg_catalog;
SET LOCAL row_security = off;
WITH historical AS (
    SELECT count(*) AS n,
           encode(sha256(convert_to(string_agg(id, E'\n' ORDER BY id COLLATE "C"), 'UTF8')), 'hex') AS digest
    FROM (
        SELECT id FROM public.durable_jobs
        WHERE kind = 'calendar' AND status = 'dead_letter'
        LIMIT 5
    ) AS bounded
),
sample AS (
    SELECT
        (SELECT count(*) = 1 AND min(version_num) = '0029' FROM public.alembic_version)
            AND inet_server_addr() IS NULL
            AND current_setting('server_version_num') = '150020'
            AND current_setting('transaction_read_only') = 'on'
            AND :'historical_digest' ~ '^[0-9a-f]{64}$' AS scope_ok,
        (SELECT n = 4 AND digest = :'historical_digest' FROM historical) AS historical_ids,
        (SELECT n = 0 FROM historical) AS calendar_empty,
        EXISTS (SELECT 1 FROM public.durable_jobs WHERE kind <> 'calendar' AND status = 'dead_letter')
          OR EXISTS (SELECT 1 FROM public.notification_outbox WHERE status = 'dead_letter') AS other_debt,
        EXISTS (SELECT 1 FROM public.durable_jobs WHERE status IN ('queued', 'running'))
          OR EXISTS (SELECT 1 FROM public.notification_outbox WHERE status IN ('pending', 'sending')) AS unsettled
)
SELECT CASE
    WHEN NOT scope_ok THEN 'REFUSED_SCOPE'
    ELSE concat_ws('|',
        CASE WHEN historical_ids THEN 'HISTORICAL_IDS_MATCH'
             WHEN calendar_empty THEN 'NO_CALENDAR_DEBT'
             ELSE 'CALENDAR_IDS_DIFFER' END,
        CASE WHEN other_debt THEN 'OTHER_DEBT_PRESENT' ELSE 'OTHER_DEBT_NOT_OBSERVED' END,
        CASE WHEN unsettled THEN 'QUEUED_OR_RUNNING_PRESENT' ELSE 'QUEUED_OR_RUNNING_NOT_OBSERVED' END)
    END
FROM sample;
ROLLBACK;
