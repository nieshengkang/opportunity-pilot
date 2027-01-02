"""Add P3 workflow reliability schema: langgraph_ckpt and 6 runtime/queue tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_p3_workflow_reliability"
down_revision = "0003_p2_sales_loop"
branch_labels = None
depends_on = None

IDENTIFIER = sa.String(length=128)
HASH = sa.CHAR(length=64)
JSONB = postgresql.JSONB(none_as_null=True)
NOW = sa.text("now()")
EMPTY_JSON = sa.text("'{}'::jsonb")


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS langgraph_ckpt")

    # 1. workflow_runs
    op.create_table(
        "workflow_runs",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("thread_id", IDENTIFIER, nullable=False),
        sa.Column("attempt_no", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "graph_name", sa.String(length=64), server_default="sales_review", nullable=False
        ),
        sa.Column("graph_version", sa.String(length=32), server_default="p3.v1", nullable=False),
        sa.Column("subject_type", sa.String(length=32), server_default="QUOTE", nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("round_id", IDENTIFIER, nullable=False),
        sa.Column("status", sa.String(length=32), server_default="QUEUED", nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=True),
        sa.Column("checkpoint_ref", sa.String(length=256), nullable=True),
        sa.Column("live_interrupt_id", IDENTIFIER, nullable=True),
        sa.Column("last_seq", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("waiting_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("row_version", sa.Integer(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
            name="fk_workflow_runs_quote",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "round_id"],
            ["review_rounds.tenant_id", "review_rounds.id"],
            name="fk_workflow_runs_round",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_workflow_runs"),
        sa.UniqueConstraint("tenant_id", "thread_id", name="uq_workflow_runs_thread"),
        sa.CheckConstraint(
            "status IN ('QUEUED','RUNNING','WAITING','SUCCEEDED','RETRYABLE','FAILED','CANCELLED')",
            name="ck_workflow_runs_status",
        ),
        sa.CheckConstraint(
            "outcome IS NULL OR outcome IN ('APPROVED','REJECTED','EXPIRED','CANCELLED')",
            name="ck_workflow_runs_outcome",
        ),
        sa.CheckConstraint("subject_type = 'QUOTE'", name="ck_workflow_runs_subject_type"),
        sa.CheckConstraint(
            "attempt_no >= 1 AND last_seq >= 0 AND row_version >= 1",
            name="ck_workflow_runs_counters",
        ),
        sa.CheckConstraint(
            "(status IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NOT NULL) OR "
            "(status NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND resolved_at IS NULL)",
            name="ck_workflow_runs_resolved",
        ),
    )
    op.create_index(
        "uq_workflow_runs_active_round",
        "workflow_runs",
        ["tenant_id", "round_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('QUEUED','RUNNING','WAITING','RETRYABLE')"),
    )
    op.create_index(
        "ix_workflow_runs_round",
        "workflow_runs",
        ["tenant_id", "round_id", "created_at"],
    )
    op.create_index(
        "ix_workflow_runs_status",
        "workflow_runs",
        ["tenant_id", "status", "updated_at"],
    )

    # 2. run_events
    op.create_table(
        "run_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("run_id", IDENTIFIER, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("node_name", sa.String(length=64), nullable=True),
        sa.Column("payload", JSONB, server_default=EMPTY_JSON, nullable=False),
        sa.Column("trace_id", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["workflow_runs.tenant_id", "workflow_runs.id"],
            name="fk_run_events_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_run_events"),
        sa.UniqueConstraint("tenant_id", "run_id", "seq", name="uq_run_events_run_seq"),
        sa.CheckConstraint("seq >= 1", name="ck_run_events_seq"),
        sa.CheckConstraint("jsonb_typeof(payload) = 'object'", name="ck_run_events_payload"),
    )
    op.create_index(
        "ix_run_events_stream",
        "run_events",
        ["tenant_id", "run_id", "seq"],
    )

    # 3. jobs
    op.create_table(
        "jobs",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("run_id", IDENTIFIER, nullable=True),
        sa.Column("round_id", IDENTIFIER, nullable=True),
        sa.Column("dedupe_key", sa.String(length=256), nullable=False),
        sa.Column("payload_ref", JSONB, server_default=EMPTY_JSON, nullable=False),
        sa.Column("status", sa.String(length=32), server_default="QUEUED", nullable=False),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("claim_epoch", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("claimed_by", IDENTIFIER, nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_jobs_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["workflow_runs.tenant_id", "workflow_runs.id"],
            name="fk_jobs_run",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "round_id"],
            ["review_rounds.tenant_id", "review_rounds.id"],
            name="fk_jobs_round",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_jobs"),
        sa.CheckConstraint(
            "status IN ('QUEUED','CLAIMED','SUCCEEDED','RETRYABLE','DEAD_LETTER','CANCELLED')",
            name="ck_jobs_status",
        ),
        sa.CheckConstraint(
            "kind IN ('WORKFLOW_START','WORKFLOW_RESUME','OUTBOX_DISPATCH')",
            name="ck_jobs_kind",
        ),
        sa.CheckConstraint(
            "attempt >= 0 AND max_attempts >= 1 AND claim_epoch >= 0",
            name="ck_jobs_counters",
        ),
        sa.CheckConstraint(
            "(status = 'CLAIMED' AND claimed_by IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(status <> 'CLAIMED')",
            name="ck_jobs_claim_fields",
        ),
        sa.CheckConstraint("jsonb_typeof(payload_ref) = 'object'", name="ck_jobs_payload_ref"),
    )
    op.create_index(
        "uq_jobs_active_dedupe",
        "jobs",
        ["tenant_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('QUEUED','CLAIMED','RETRYABLE')"),
    )
    op.create_index(
        "ix_jobs_claimable",
        "jobs",
        ["status", "available_at"],
        postgresql_where=sa.text("status IN ('QUEUED','RETRYABLE')"),
    )
    op.create_index(
        "ix_jobs_expired_lease",
        "jobs",
        ["lease_until"],
        postgresql_where=sa.text("status = 'CLAIMED'"),
    )

    # 4. inbox
    op.create_table(
        "inbox",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("event_key", sa.String(length=320), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=64), server_default="REVIEW_DECISION", nullable=False),
        sa.Column(
            "target_type", sa.String(length=32), server_default="REVIEW_TASK", nullable=False
        ),
        sa.Column("target_id", IDENTIFIER, nullable=False),
        sa.Column("actor_id", IDENTIFIER, nullable=False),
        sa.Column("payload_hash", HASH, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ignore_reason", sa.String(length=64), nullable=True),
        sa.Column("duplicate_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cached_status", sa.Integer(), nullable=True),
        sa.Column("cached_response", JSONB, nullable=True),
        sa.Column("trace_id", IDENTIFIER, nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_inbox_tenant",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "event_key", name="pk_inbox"),
        sa.CheckConstraint(
            "source IN ('API','WEB','CALLBACK_SIM','RECONCILER')",
            name="ck_inbox_source",
        ),
        sa.CheckConstraint("status IN ('PROCESSED','IGNORED')", name="ck_inbox_status"),
        sa.CheckConstraint("duplicate_count >= 0", name="ck_inbox_dup"),
        sa.CheckConstraint("payload_hash ~ '^[0-9a-f]{64}$'", name="ck_inbox_hash"),
        sa.CheckConstraint(
            "cached_response IS NULL OR jsonb_typeof(cached_response) = 'object'",
            name="ck_inbox_cached_response",
        ),
    )
    op.create_index(
        "ix_inbox_target",
        "inbox",
        ["tenant_id", "target_id", "received_at"],
    )

    # 5. outbox
    op.create_table(
        "outbox",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("event_key", sa.String(length=256), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("run_id", IDENTIFIER, nullable=False),
        sa.Column("round_id", IDENTIFIER, nullable=False),
        sa.Column("payload", JSONB, server_default=EMPTY_JSON, nullable=False),
        sa.Column("status", sa.String(length=32), server_default="PENDING", nullable=False),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("trace_id", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["workflow_runs.tenant_id", "workflow_runs.id"],
            name="fk_outbox_run",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "round_id"],
            ["review_rounds.tenant_id", "review_rounds.id"],
            name="fk_outbox_round",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_outbox"),
        sa.UniqueConstraint("tenant_id", "event_key", name="uq_outbox_event_key"),
        sa.CheckConstraint(
            "status IN ('PENDING','DISPATCHED','FAILED','CANCELLED')",
            name="ck_outbox_status",
        ),
        sa.CheckConstraint(
            "kind IN ('WORKFLOW_RESUME','CARD_DISPATCH_SIM')",
            name="ck_outbox_kind",
        ),
        sa.CheckConstraint("attempt >= 0", name="ck_outbox_attempt"),
        sa.CheckConstraint("jsonb_typeof(payload) = 'object'", name="ck_outbox_payload"),
    )
    op.create_index(
        "ix_outbox_pending",
        "outbox",
        ["status", "available_at"],
        postgresql_where=sa.text("status = 'PENDING'"),
    )

    # 6. review_task_forms
    op.create_table(
        "review_task_forms",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("task_id", IDENTIFIER, nullable=False),
        sa.Column("round_id", IDENTIFIER, nullable=False),
        sa.Column("required_role", sa.String(length=32), nullable=False),
        sa.Column(
            "form_schema_version", sa.String(length=32), server_default="p3.form.v1", nullable=False
        ),
        sa.Column("form_payload", JSONB, nullable=False),
        sa.Column("prepared_by_run_id", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "task_id"],
            ["review_tasks.tenant_id", "review_tasks.id"],
            name="fk_review_task_forms_task",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "round_id"],
            ["review_rounds.tenant_id", "review_rounds.id"],
            name="fk_review_task_forms_round",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "prepared_by_run_id"],
            ["workflow_runs.tenant_id", "workflow_runs.id"],
            name="fk_review_task_forms_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "task_id", name="pk_review_task_forms"),
        sa.CheckConstraint(
            "required_role IN ('technical','finance')",
            name="ck_review_task_forms_role",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(form_payload) = 'object'",
            name="ck_review_task_forms_payload",
        ),
    )


def downgrade() -> None:
    # Reverse dependency order for the 6 P3 tables, then drop the isolated schema.
    op.drop_table("review_task_forms")

    op.drop_index("ix_outbox_pending", table_name="outbox")
    op.drop_table("outbox")

    op.drop_index("ix_inbox_target", table_name="inbox")
    op.drop_table("inbox")

    op.drop_index("ix_jobs_expired_lease", table_name="jobs")
    op.drop_index("ix_jobs_claimable", table_name="jobs")
    op.drop_index("uq_jobs_active_dedupe", table_name="jobs")
    op.drop_table("jobs")

    op.drop_index("ix_run_events_stream", table_name="run_events")
    op.drop_table("run_events")

    op.drop_index("ix_workflow_runs_status", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_round", table_name="workflow_runs")
    op.drop_index("uq_workflow_runs_active_round", table_name="workflow_runs")
    op.drop_table("workflow_runs")

    op.execute("DROP SCHEMA IF EXISTS langgraph_ckpt CASCADE")
