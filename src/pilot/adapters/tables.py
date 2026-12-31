"""Tenant-scoped SQLAlchemy Core tables for the first development milestone."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
identifier = sa.String(128)

tenants = sa.Table(
    "tenants",
    metadata,
    sa.Column("id", identifier, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
)

users = sa.Table(
    "users",
    metadata,
    sa.Column("id", identifier, primary_key=True),
)

memberships = sa.Table(
    "memberships",
    metadata,
    sa.Column("tenant_id", identifier, sa.ForeignKey("tenants.id"), primary_key=True),
    sa.Column("user_id", identifier, sa.ForeignKey("users.id"), primary_key=True),
    sa.Column("role", sa.String(64), nullable=False),
    sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
)

accounts = sa.Table(
    "accounts",
    metadata,
    sa.Column("tenant_id", identifier, sa.ForeignKey("tenants.id"), primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
)


def _member_reference(column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id", column], ["memberships.tenant_id", "memberships.user_id"]
    )


opportunities = sa.Table(
    "opportunities",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("account_id", identifier, nullable=False),
    sa.Column("owner_id", identifier, nullable=False),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("budget_incl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("currency", sa.String(3), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="NEW"),
    sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(["tenant_id", "account_id"], ["accounts.tenant_id", "accounts.id"]),
    _member_reference("owner_id"),
    sa.CheckConstraint("budget_incl_tax >= 0", name="ck_opportunity_budget"),
    sa.CheckConstraint("row_version >= 1", name="ck_opportunity_version"),
    sa.Index("ix_opportunities_owner", "tenant_id", "owner_id", "status", "created_at"),
)

review_tasks = sa.Table(
    "review_tasks",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("assignee_id", identifier, nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
    ),
    _member_reference("assignee_id"),
    sa.Index("ix_review_tasks_assignee", "tenant_id", "assignee_id", "status"),
)

idempotency_records = sa.Table(
    "idempotency_records",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("actor_id", identifier, primary_key=True),
    sa.Column("operation", identifier, primary_key=True),
    sa.Column("key", identifier, primary_key=True),
    sa.Column("request_hash", sa.String(128), nullable=False),
    sa.Column("response_json", JSONB(none_as_null=True)),
    sa.Column("status_code", sa.Integer),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    _member_reference("actor_id"),
)

audit_events = sa.Table(
    "audit_events",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("actor_id", identifier, nullable=False),
    sa.Column("action", identifier, nullable=False),
    sa.Column("resource_id", identifier, nullable=False),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    _member_reference("actor_id"),
    sa.Index("ix_audit_events_trace", "tenant_id", "trace_id"),
)
