-- PostgreSQL 15: compare privately, never publish this inventory or source data.
-- Requires explicit psql scope_schema and scope_roles (comma-separated names).
-- This is a comparator input, not a role export/import or an authorization to connect.
\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';

WITH requested AS (
    SELECT unnest(string_to_array(:'scope_roles', ',')) AS name
), found AS (
    SELECT r.oid FROM pg_roles r JOIN requested q ON q.name = r.rolname
)
SELECT
    (current_setting('server_version_num')::integer / 10000 = 15
     AND inet_server_addr() IS NULL
     AND (SELECT count(*) FROM pg_namespace WHERE nspname = :'scope_schema') = 1
     AND :'scope_schema' NOT IN ('pg_catalog', 'information_schema')
     AND :'scope_schema' NOT LIKE 'pg\_%'
     AND (SELECT count(*) FROM requested) BETWEEN 1 AND 50
     AND (SELECT count(DISTINCT name) FROM requested) = (SELECT count(*) FROM requested)
     AND (SELECT count(*) FROM found) = (SELECT count(*) FROM requested)) AS valid
\gset
\if :valid
\else
-- Error closes the comparison; an empty scope must not produce an equal digest.
SELECT 1 / 0;
\endif

WITH
ns AS (SELECT oid,nspname,nspowner,nspacl FROM pg_namespace WHERE nspname = :'scope_schema'),
actors AS (
    SELECT oid,rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,rolcanlogin,
           rolreplication,rolconnlimit,rolbypassrls,rolvaliduntil
    FROM pg_roles WHERE rolname = ANY(string_to_array(:'scope_roles', ',')::name[])
),
rels AS (
    SELECT c.oid,c.relname,c.relkind,c.relowner,c.relrowsecurity,c.relforcerowsecurity,c.relacl FROM pg_class c JOIN ns ON c.relnamespace = ns.oid
    WHERE c.relkind IN ('r','p','v','m','S','f')
),
proc AS (SELECT p.oid,p.proname,p.proowner,p.prokind,p.prosecdef,p.proacl FROM pg_proc p JOIN ns ON p.pronamespace = ns.oid),
inventory(k, ident, owner_id, descriptors, acl) AS (
    SELECT 'schema', jsonb_build_array(nspname), nspowner, '{}'::jsonb,
           coalesce(nspacl, acldefault('n', nspowner))
    FROM ns
    UNION ALL
    SELECT 'relation', jsonb_build_array(relname), relowner,
           jsonb_build_object('kind',relkind,'rls',relrowsecurity,'force_rls',relforcerowsecurity),
           coalesce(relacl, acldefault(CASE WHEN relkind='S' THEN 's'::"char" ELSE 'r'::"char" END, relowner))
    FROM rels
    UNION ALL
    SELECT 'column', jsonb_build_array(c.relname,a.attname), c.relowner, '{}'::jsonb, a.attacl
    FROM pg_attribute a JOIN rels c ON c.oid=a.attrelid
    WHERE a.attnum>0 AND NOT a.attisdropped AND a.attacl IS NOT NULL
    UNION ALL
    SELECT 'routine', jsonb_build_array(proname,pg_get_function_identity_arguments(oid)),
           proowner, jsonb_build_object('kind',prokind,'security_definer',prosecdef),
           coalesce(proacl, acldefault('f', proowner))
    FROM proc
    UNION ALL
    SELECT 'default', jsonb_build_array(pg_get_userbyid(defaclrole),defaclobjtype,
               CASE WHEN defaclnamespace=0 THEN 'global' ELSE 'scoped' END),
           defaclrole, '{}'::jsonb, defaclacl
    FROM pg_default_acl d
    WHERE d.defaclrole IN (SELECT oid FROM actors)
      AND (d.defaclnamespace=0 OR d.defaclnamespace IN (SELECT oid FROM ns))
),
observed(payload) AS (
    SELECT jsonb_build_array(i.k,i.ident,pg_get_userbyid(i.owner_id),i.descriptors,
        coalesce((SELECT jsonb_agg(g ORDER BY g::text COLLATE "C") FROM
            (SELECT jsonb_build_array(pg_get_userbyid(x.grantor),
                        CASE WHEN x.grantee=0 THEN 'public' ELSE 'role' END,
                        CASE WHEN x.grantee=0 THEN NULL ELSE pg_get_userbyid(x.grantee) END,
                        x.privilege_type,x.is_grantable) AS g
             FROM aclexplode(i.acl) x) entries), '[]'::jsonb))
    FROM inventory i
    UNION ALL
    SELECT jsonb_build_array('actor',rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,
           rolcanlogin,rolreplication,rolconnlimit,rolbypassrls,extract(epoch from rolvaliduntil))
    FROM actors
    UNION ALL
    SELECT jsonb_build_array('member',pg_get_userbyid(roleid),pg_get_userbyid(member),
                             pg_get_userbyid(grantor),admin_option)
    FROM pg_auth_members
    WHERE roleid IN (SELECT oid FROM actors) OR member IN (SELECT oid FROM actors)
    UNION ALL
    -- Do not emit policy expressions or function bodies.
    SELECT jsonb_build_array('policy',c.relname,p.polname,p.polcmd,p.polpermissive,
                 (SELECT jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)::text COLLATE "C")
                  FROM (SELECT CASE WHEN x=0 THEN 'public' ELSE 'role' END AS kind,
                            CASE WHEN x=0 THEN NULL ELSE pg_get_userbyid(x) END AS name
                        FROM unnest(p.polroles) x) r))
    FROM pg_policy p JOIN rels c ON c.oid=p.polrelid
)
SELECT jsonb_agg(payload ORDER BY payload::text COLLATE "C")
FROM observed;
COMMIT;
