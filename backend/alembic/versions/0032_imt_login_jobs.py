"""Add the ephemeral IMT login job kind."""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_durable_jobs_kind", "durable_jobs", type_="check")
    op.create_check_constraint(
        "ck_durable_jobs_kind", "durable_jobs", "kind IN ('sync', 'calendar', 'imt_login')"
    )
    op.drop_constraint("ck_notification_outbox_kind", "notification_outbox", type_="check")
    op.create_check_constraint(
        "ck_notification_outbox_kind",
        "notification_outbox",
        "kind IN ('telegram_new_notes', 'telegram_test')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM notification_outbox WHERE kind = 'telegram_test'")
    op.drop_constraint("ck_notification_outbox_kind", "notification_outbox", type_="check")
    op.create_check_constraint(
        "ck_notification_outbox_kind", "notification_outbox", "kind IN ('telegram_new_notes')"
    )
    op.execute("DELETE FROM durable_jobs WHERE kind = 'imt_login'")
    op.drop_constraint("ck_durable_jobs_kind", "durable_jobs", type_="check")
    op.create_check_constraint("ck_durable_jobs_kind", "durable_jobs", "kind IN ('sync', 'calendar')")
