"""Add academic import provenance and materialized leaderboard scores."""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "academic_imports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("sync_request_id", sa.String(36)),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pass_digest", sa.String(64), nullable=False),
        sa.Column("competences_digest", sa.String(64)),
        sa.Column("competences_status", sa.String(16), nullable=False),
        sa.UniqueConstraint("id", "account_id", name="uq_academic_import_account"),
        sa.UniqueConstraint("sync_request_id", name="uq_academic_import_request"),
        sa.CheckConstraint(
            "competences_status IN ('cached', 'failed', 'rejected', 'partial', 'fresh', 'empty')",
            name="ck_academic_import_competences_status",
        ),
    )
    op.create_index("ix_academic_imports_account_id", "academic_imports", ["account_id"])
    op.create_table(
        "academic_changes",
        sa.Column("account_id", sa.String(36), primary_key=True),
        sa.Column("source", sa.String(16), primary_key=True),
        sa.Column("entity_key", sa.String(96), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("import_id", sa.String(36), nullable=False),
        sa.Column("previous_digest", sa.String(64)),
        sa.Column("entity_digest", sa.String(64)),
        sa.Column("revision_digest", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["import_id", "account_id"], ["academic_imports.id", "academic_imports.account_id"],
            name="fk_academic_change_import", ondelete="CASCADE",
        ),
        sa.CheckConstraint("source IN ('pass', 'competences')", name="ck_academic_change_source"),
        sa.CheckConstraint(
            "(revision = 1 AND previous_digest IS NULL) OR "
            "(revision > 1 AND previous_digest IS NOT NULL)",
            name="ck_academic_change_revision",
        ),
    )
    op.create_index("ix_academic_changes_import_id", "academic_changes", ["import_id"])
    with op.batch_alter_table("leaderboard_profiles") as batch:
        batch.add_column(sa.Column("published_import_id", sa.String(36)))
        batch.create_foreign_key(
            "fk_leaderboard_published_import", "academic_imports",
            ["published_import_id"], ["id"], ondelete="SET NULL",
        )
    op.create_index(
        "ix_leaderboard_profiles_published_import_id", "leaderboard_profiles", ["published_import_id"],
    )
    op.add_column("leaderboard_profiles", sa.Column("published_score", sa.JSON(none_as_null=True)))
    op.add_column("leaderboard_profiles", sa.Column("published_verified_at", sa.DateTime(timezone=True)))
    op.add_column("leaderboard_profiles", sa.Column("published_segment", sa.String(48)))
    op.add_column("leaderboard_profiles", sa.Column("published_score_blocked", sa.Boolean()))
    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION protect_academic_history() RETURNS trigger
            LANGUAGE plpgsql SET search_path = pg_catalog AS $$
            BEGIN
                -- Preserve the audited account deletion and its FK cascades.
                IF TG_OP = 'DELETE' AND pg_trigger_depth() > 1 THEN
                    RETURN NULL;
                END IF;
                RAISE EXCEPTION 'academic history is append-only' USING ERRCODE = '42501';
            END;
            $$
        """)
        for table in ("academic_imports", "academic_changes"):
            op.execute(f"""
                CREATE TRIGGER protect_academic_history
                BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}
                FOR EACH STATEMENT EXECUTE FUNCTION protect_academic_history()
            """)


def downgrade() -> None:
    op.drop_index("ix_leaderboard_profiles_published_import_id", table_name="leaderboard_profiles")
    with op.batch_alter_table("leaderboard_profiles") as batch:
        batch.drop_constraint("fk_leaderboard_published_import", type_="foreignkey")
        batch.drop_column("published_import_id")
    for column in (
        "published_score_blocked", "published_segment", "published_verified_at", "published_score",
    ):
        op.drop_column("leaderboard_profiles", column)
    op.drop_table("academic_changes")
    op.drop_table("academic_imports")
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP FUNCTION protect_academic_history()")
