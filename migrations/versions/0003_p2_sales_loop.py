"""Add the P2 sales-loop schema: messages, requirements, catalog, quotes, reviews and delivery."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_p2_sales_loop"
down_revision = "0002_tenant_foundation"
branch_labels = None
depends_on = None

IDENTIFIER = sa.String(length=128)
HASH = sa.CHAR(length=64)
JSONB = postgresql.JSONB(none_as_null=True)
NOW = sa.text("now()")


def upgrade() -> None:
    # 1. opportunities: non-destructive additions and history indexes.
    op.add_column(
        "opportunities",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.execute(
        "CREATE INDEX ix_opportunities_account_history "
        "ON opportunities (tenant_id, account_id, updated_at DESC, id)"
    )
    op.execute(
        "CREATE INDEX ix_opportunities_owner_updated "
        "ON opportunities (tenant_id, owner_id, status, updated_at DESC)"
    )

    # 2. idempotency_records: scope gains route and resource_id.
    op.add_column(
        "idempotency_records",
        sa.Column("route", sa.String(length=256), server_default="", nullable=False),
    )
    op.add_column(
        "idempotency_records",
        sa.Column("resource_id", IDENTIFIER, server_default="", nullable=False),
    )
    op.drop_constraint("idempotency_records_pkey", "idempotency_records", type_="primary")
    op.create_primary_key(
        "pk_idempotency_records",
        "idempotency_records",
        ["tenant_id", "actor_id", "operation", "route", "resource_id", "key"],
    )

    # 3. audit_events: structured whitelist details.
    op.add_column(
        "audit_events",
        sa.Column("details", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
    )
    op.create_check_constraint(
        "ck_audit_details_object", "audit_events", "jsonb_typeof(details) = 'object'"
    )
    op.create_index(
        "ix_audit_events_resource", "audit_events", ["tenant_id", "resource_id", "created_at"]
    )

    # 4. fixed catalog and frozen price book.
    op.create_table(
        "products",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("capacity_per_controller", sa.Integer(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint(
            "capacity_per_controller IS NULL OR capacity_per_controller > 0",
            name="ck_products_capacity",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "sku"),
    )
    op.create_table(
        "price_books",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="CNY", nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("rounding", sa.String(length=16), server_default="ROUND_HALF_UP", nullable=False),
        sa.Column(
            "quantum",
            sa.Numeric(precision=9, scale=6),
            server_default=sa.text("0.010000"),
            nullable=False,
        ),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("currency = 'CNY'", name="ck_price_books_currency"),
        sa.CheckConstraint("tax_rate >= 0 AND tax_rate <= 1", name="ck_price_books_tax"),
        sa.CheckConstraint("rounding = 'ROUND_HALF_UP'", name="ck_price_books_rounding"),
        sa.CheckConstraint("quantum > 0", name="ck_price_books_quantum"),
        sa.CheckConstraint("effective_to > effective_from", name="ck_price_books_window"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_price_books_window", "price_books", ["tenant_id", "effective_from", "effective_to"]
    )
    op.create_table(
        "price_items",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("price_book_id", IDENTIFIER, nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("unit_price_excl_tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "price_book_id"], ["price_books.tenant_id", "price_books.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id", "sku"], ["products.tenant_id", "products.sku"]),
        sa.CheckConstraint("unit_price_excl_tax >= 0", name="ck_price_items_price"),
        sa.PrimaryKeyConstraint("tenant_id", "price_book_id", "sku"),
    )

    # 5. customer messages and requirement versions.
    op.create_table(
        "opportunity_messages",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("opportunity_id", IDENTIFIER, nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_by", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "opportunity_id", "id", name="uq_opportunity_messages_opportunity_id"
        ),
        sa.CheckConstraint(
            "char_length(body) BETWEEN 1 AND 4000", name="ck_opportunity_messages_body_length"
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_opportunity_messages_opportunity",
        "opportunity_messages",
        ["tenant_id", "opportunity_id", "created_at"],
    )
    op.create_table(
        "requirements",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("opportunity_id", IDENTIFIER, nullable=False),
        sa.Column("rev", sa.Integer(), nullable=False),
        sa.Column("base_rev", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="DRAFT", nullable=False),
        sa.Column("fields", JSONB, nullable=False),
        sa.Column("missing", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("source_refs", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("confirmed_by", IDENTIFIER, nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "confirmed_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "opportunity_id", "rev", name="uq_requirements_opportunity_rev"
        ),
        sa.CheckConstraint("rev >= 1", name="ck_requirements_rev"),
        sa.CheckConstraint(
            "(rev = 1 AND base_rev IS NULL) OR (rev > 1 AND base_rev = rev - 1)",
            name="ck_requirements_base",
        ),
        sa.CheckConstraint("status IN ('DRAFT','CONFIRMED')", name="ck_requirements_status"),
        sa.CheckConstraint(
            "(status = 'CONFIRMED' AND confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL) OR "
            "(status = 'DRAFT' AND confirmed_by IS NULL AND confirmed_at IS NULL)",
            name="ck_requirements_confirmed",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(fields) = 'object' AND jsonb_typeof(missing) = 'array' "
            "AND jsonb_typeof(source_refs) = 'array'",
            name="ck_requirements_json",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.execute(
        "CREATE INDEX ix_requirements_latest ON requirements (tenant_id, opportunity_id, rev DESC)"
    )

    # 6. product matches and proposals.
    op.create_table(
        "product_matches",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("opportunity_id", IDENTIFIER, nullable=False),
        sa.Column("requirement_rev", sa.Integer(), nullable=False),
        sa.Column("release_id", sa.String(length=64), nullable=False),
        sa.Column("capacity_result", JSONB, nullable=False),
        sa.Column("dependency_path", JSONB, nullable=False),
        sa.Column("unknowns", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_by", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id", "requirement_rev"],
            ["requirements.tenant_id", "requirements.opportunity_id", "requirements.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "opportunity_id", "requirement_rev", name="uq_product_matches_requirement"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(capacity_result) = 'object' AND jsonb_typeof(dependency_path) = 'array' "
            "AND jsonb_typeof(unknowns) = 'array'",
            name="ck_product_matches_json",
        ),
        sa.CheckConstraint("release_id = 'K1'", name="ck_product_matches_release"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_table(
        "proposals",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("opportunity_id", IDENTIFIER, nullable=False),
        sa.Column("rev", sa.Integer(), server_default="1", nullable=False),
        sa.Column("match_id", IDENTIFIER, nullable=False),
        sa.Column("requirement_rev", sa.Integer(), nullable=False),
        sa.Column("release_id", sa.String(length=64), nullable=False),
        sa.Column("lines", JSONB, nullable=False),
        sa.Column("citations", JSONB, nullable=False),
        sa.Column("created_by", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "match_id"], ["product_matches.tenant_id", "product_matches.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id", "requirement_rev"],
            ["requirements.tenant_id", "requirements.opportunity_id", "requirements.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "opportunity_id", "requirement_rev", name="uq_proposals_requirement"
        ),
        sa.UniqueConstraint("tenant_id", "opportunity_id", "rev", name="uq_proposals_rev"),
        sa.CheckConstraint("rev = 1", name="ck_proposals_rev"),
        sa.CheckConstraint(
            "jsonb_typeof(lines) = 'array' AND jsonb_typeof(citations) = 'array'",
            name="ck_proposals_json",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )

    # 7. quotes and quote_lines.
    op.create_table(
        "quotes",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("rev", sa.Integer(), nullable=False),
        sa.Column("base_rev", sa.Integer(), nullable=True),
        sa.Column("opportunity_id", IDENTIFIER, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="DRAFT", nullable=False),
        sa.Column("requirement_rev", sa.Integer(), nullable=False),
        sa.Column("proposal_rev", sa.Integer(), nullable=False),
        sa.Column("match_id", IDENTIFIER, nullable=False),
        sa.Column("price_book_id", IDENTIFIER, nullable=False),
        sa.Column("release_id", sa.String(length=64), nullable=False),
        sa.Column(
            "approval_policy_version",
            sa.String(length=64),
            server_default="P2-AP-1",
            nullable=False,
        ),
        sa.Column(
            "template_version", sa.String(length=64), server_default="P2-TPL-1", nullable=False
        ),
        sa.Column("currency", sa.String(length=3), server_default="CNY", nullable=False),
        sa.Column("budget_incl_tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("discount_rate", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("rounding", sa.String(length=16), server_default="ROUND_HALF_UP", nullable=False),
        sa.Column(
            "quantum",
            sa.Numeric(precision=9, scale=6),
            server_default=sa.text("0.010000"),
            nullable=False,
        ),
        sa.Column("subtotal_excl_tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("net_total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("tax_total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("gross_total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column(
            "over_budget_by",
            sa.Numeric(precision=18, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("can_submit", sa.Boolean(), nullable=False),
        sa.Column("blockers", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("required_roles", JSONB, nullable=False),
        sa.Column("content_hash", HASH, nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("submitted_by", IDENTIFIER, nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by_rev", sa.Integer(), nullable=True),
        sa.Column("created_by", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("row_version", sa.Integer(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id", "requirement_rev"],
            ["requirements.tenant_id", "requirements.opportunity_id", "requirements.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id", "proposal_rev"],
            ["proposals.tenant_id", "proposals.opportunity_id", "proposals.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "match_id"], ["product_matches.tenant_id", "product_matches.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "price_book_id"], ["price_books.tenant_id", "price_books.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "submitted_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint("tenant_id", "opportunity_id", "rev", name="uq_quotes_opportunity_rev"),
        sa.CheckConstraint("rev >= 1", name="ck_quotes_rev"),
        sa.CheckConstraint(
            "(rev = 1 AND base_rev IS NULL) OR (rev > 1 AND base_rev = rev - 1)",
            name="ck_quotes_base_rev",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','IN_REVIEW','APPROVED','DELIVERED','REJECTED','EXPIRED',"
            "'SUPERSEDED','CANCELLED')",
            name="ck_quotes_status",
        ),
        sa.CheckConstraint(
            "discount_rate >= 0 AND discount_rate <= 0.10", name="ck_quotes_discount_range"
        ),
        sa.CheckConstraint("tax_rate >= 0 AND tax_rate <= 1", name="ck_quotes_tax_rate"),
        sa.CheckConstraint("quantum > 0", name="ck_quotes_quantum"),
        sa.CheckConstraint("currency = 'CNY'", name="ck_quotes_currency"),
        sa.CheckConstraint("rounding = 'ROUND_HALF_UP'", name="ck_quotes_rounding"),
        sa.CheckConstraint(
            "subtotal_excl_tax >= 0 AND net_total >= 0 AND tax_total >= 0 AND gross_total >= 0 "
            "AND gross_total = net_total + tax_total",
            name="ck_quotes_amounts",
        ),
        sa.CheckConstraint(
            "over_budget_by >= 0 AND ((gross_total <= budget_incl_tax AND over_budget_by = 0) OR "
            "(gross_total > budget_incl_tax AND over_budget_by = gross_total - budget_incl_tax))",
            name="ck_quotes_over_budget",
        ),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_quotes_content_hash"),
        sa.CheckConstraint(
            "jsonb_typeof(required_roles) = 'array' AND required_roles IN "
            '(\'["technical"]\'::jsonb, \'["technical","finance"]\'::jsonb)',
            name="ck_quotes_required_roles",
        ),
        sa.CheckConstraint("jsonb_typeof(blockers) = 'array'", name="ck_quotes_blockers"),
        sa.CheckConstraint(
            "(rev = 1 AND change_reason IS NULL) OR (rev > 1 AND change_reason IS NOT NULL AND "
            "char_length(btrim(change_reason)) BETWEEN 1 AND 200)",
            name="ck_quotes_change_reason",
        ),
        sa.CheckConstraint(
            "(submitted_by IS NULL) = (submitted_at IS NULL)", name="ck_quotes_submitted"
        ),
        sa.CheckConstraint(
            "superseded_by_rev IS NULL OR superseded_by_rev = rev + 1",
            name="ck_quotes_superseded",
        ),
        sa.CheckConstraint("valid_until > created_at", name="ck_quotes_validity"),
        sa.CheckConstraint("row_version >= 1", name="ck_quotes_row_version"),
        sa.PrimaryKeyConstraint("tenant_id", "id", "rev"),
    )
    op.execute(
        "CREATE INDEX ix_quotes_opportunity_latest ON quotes (tenant_id, opportunity_id, rev DESC)"
    )
    op.create_index("ix_quotes_status_validity", "quotes", ["tenant_id", "status", "valid_until"])
    op.create_index("ix_quotes_content_hash", "quotes", ["tenant_id", "content_hash"])
    op.create_index(
        "uq_quotes_one_active_per_opportunity",
        "quotes",
        ["tenant_id", "opportunity_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('DRAFT','IN_REVIEW','APPROVED')"),
    )
    op.create_table(
        "quote_lines",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("unit_price_excl_tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("line_subtotal_excl_tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("tax", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("gross", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        ),
        sa.UniqueConstraint("tenant_id", "quote_id", "quote_rev", "sku", name="uq_quote_lines_sku"),
        sa.CheckConstraint("qty > 0", name="ck_quote_lines_qty"),
        sa.CheckConstraint(
            "unit_price_excl_tax >= 0 AND line_subtotal_excl_tax = unit_price_excl_tax * qty "
            "AND net >= 0 AND tax >= 0 AND gross = net + tax",
            name="ck_quote_lines_amounts",
        ),
        sa.CheckConstraint("line_no >= 1", name="ck_quote_lines_line_no"),
        sa.PrimaryKeyConstraint("tenant_id", "quote_id", "quote_rev", "line_no"),
    )

    # 8. review rounds.
    op.create_table(
        "review_rounds",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("subject_type", sa.String(length=16), server_default="QUOTE", nullable=False),
        sa.Column("subject_id", IDENTIFIER, nullable=False),
        sa.Column("subject_rev", sa.Integer(), nullable=False),
        sa.Column("content_hash", HASH, nullable=False),
        sa.Column("approval_policy_version", sa.String(length=64), nullable=False),
        sa.Column("required_roles", JSONB, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="PENDING", nullable=False),
        sa.Column("submitted_by", IDENTIFIER, nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "submitted_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "quote_id", "quote_rev", "round_no", name="uq_review_rounds_quote_round"
        ),
        sa.CheckConstraint(
            "subject_type = 'QUOTE' AND subject_id = quote_id AND subject_rev = quote_rev",
            name="ck_review_rounds_subject",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')",
            name="ck_review_rounds_status",
        ),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_review_rounds_hash"),
        sa.CheckConstraint(
            "jsonb_typeof(required_roles) = 'array'", name="ck_review_rounds_required_roles"
        ),
        sa.CheckConstraint("round_no >= 1", name="ck_review_rounds_round_no"),
        sa.CheckConstraint("deadline_at > created_at", name="ck_review_rounds_deadline"),
        sa.CheckConstraint(
            "(status = 'PENDING' AND resolved_at IS NULL) OR "
            "(status <> 'PENDING' AND resolved_at IS NOT NULL)",
            name="ck_review_rounds_resolved",
        ),
        sa.CheckConstraint("row_version >= 1", name="ck_review_rounds_row_version"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_review_rounds_pending_deadline",
        "review_rounds",
        ["tenant_id", "status", "deadline_at"],
    )
    op.execute(
        "CREATE INDEX ix_review_rounds_quote "
        "ON review_rounds (tenant_id, quote_id, quote_rev, round_no DESC)"
    )
    op.create_index(
        "uq_review_rounds_one_pending",
        "review_rounds",
        ["tenant_id", "quote_id", "quote_rev"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )

    # 9. review_tasks: non-destructive P1-to-P2 evolution.
    op.add_column("review_tasks", sa.Column("round_id", IDENTIFIER, nullable=True))
    op.add_column("review_tasks", sa.Column("quote_id", IDENTIFIER, nullable=True))
    op.add_column("review_tasks", sa.Column("quote_rev", sa.Integer(), nullable=True))
    op.add_column("review_tasks", sa.Column("required_role", sa.String(length=32), nullable=True))
    op.add_column("review_tasks", sa.Column("content_hash", HASH, nullable=True))
    op.add_column(
        "review_tasks", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "review_tasks", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "review_tasks",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.add_column(
        "review_tasks",
        sa.Column("row_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_check_constraint(
        "ck_review_tasks_status",
        "review_tasks",
        "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')",
    )
    op.create_check_constraint(
        "ck_review_tasks_p2_fields",
        "review_tasks",
        "round_id IS NULL OR (quote_id IS NOT NULL AND quote_rev IS NOT NULL AND "
        "required_role IN ('technical','finance') AND content_hash IS NOT NULL AND "
        "deadline_at IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_review_tasks_role",
        "review_tasks",
        "required_role IS NULL OR required_role IN ('technical','finance')",
    )
    op.create_check_constraint("ck_review_tasks_row_version", "review_tasks", "row_version >= 1")
    op.create_foreign_key(
        "fk_review_tasks_round",
        "review_tasks",
        "review_rounds",
        ["tenant_id", "round_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_review_tasks_quote",
        "review_tasks",
        "quotes",
        ["tenant_id", "quote_id", "quote_rev"],
        ["tenant_id", "id", "rev"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_review_tasks_round", "review_tasks", ["tenant_id", "round_id"])
    op.create_index(
        "ix_review_tasks_deadline", "review_tasks", ["tenant_id", "status", "deadline_at"]
    )
    op.create_index(
        "uq_review_tasks_round_role",
        "review_tasks",
        ["tenant_id", "round_id", "required_role"],
        unique=True,
        postgresql_where=sa.text("round_id IS NOT NULL"),
    )

    # 10. review decisions.
    op.create_table(
        "review_decisions",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("round_id", IDENTIFIER, nullable=False),
        sa.Column("task_id", IDENTIFIER, nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("actor_id", IDENTIFIER, nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("verdict", sa.String(length=8), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("content_hash", HASH, nullable=False),
        sa.Column("event_key", IDENTIFIER, nullable=True),
        sa.Column("trace_id", IDENTIFIER, nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "round_id"], ["review_rounds.tenant_id", "review_rounds.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "task_id"], ["review_tasks.tenant_id", "review_tasks.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint("tenant_id", "task_id", name="uq_review_decisions_task"),
        sa.UniqueConstraint("tenant_id", "round_id", "role", name="uq_review_decisions_round_role"),
        sa.CheckConstraint("role IN ('technical','finance')", name="ck_review_decisions_role"),
        sa.CheckConstraint("verdict IN ('APPROVE','REJECT')", name="ck_review_decisions_verdict"),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_review_decisions_hash"),
        sa.CheckConstraint(
            "verdict <> 'REJECT' OR (reason IS NOT NULL AND "
            "char_length(btrim(reason)) BETWEEN 1 AND 100)",
            name="ck_review_decisions_reject_reason",
        ),
        sa.CheckConstraint(
            "reason IS NULL OR char_length(reason) <= 100",
            name="ck_review_decisions_reason_length",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "uq_review_decisions_event_key",
        "review_decisions",
        ["tenant_id", "event_key"],
        unique=True,
        postgresql_where=sa.text("event_key IS NOT NULL"),
    )
    op.create_index(
        "ix_review_decisions_round",
        "review_decisions",
        ["tenant_id", "round_id", "decided_at"],
    )

    # 11. delivery packages and artifacts.
    op.create_table(
        "delivery_packages",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("content_hash", HASH, nullable=False),
        sa.Column("status", sa.String(length=16), server_default="FORMAL", nullable=False),
        sa.Column("manifest", JSONB, nullable=False),
        sa.Column("requested_by", IDENTIFIER, nullable=False),
        sa.Column("generated_by", IDENTIFIER, nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "requested_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "generated_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id", "quote_id", "quote_rev", name="uq_delivery_packages_quote_rev"
        ),
        sa.CheckConstraint(
            "status IN ('STAGING','FORMAL','FAILED')", name="ck_delivery_packages_status"
        ),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_delivery_packages_hash"),
        sa.CheckConstraint(
            "jsonb_typeof(manifest) = 'object'", name="ck_delivery_packages_manifest"
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_table(
        "artifacts",
        sa.Column("tenant_id", IDENTIFIER, nullable=False),
        sa.Column("id", IDENTIFIER, nullable=False),
        sa.Column("package_id", IDENTIFIER, nullable=False),
        sa.Column("quote_id", IDENTIFIER, nullable=False),
        sa.Column("quote_rev", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("format", sa.String(length=8), nullable=False),
        sa.Column("filename", sa.String(length=128), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("digest", HASH, nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="FORMAL", nullable=False),
        sa.Column("generated_by", IDENTIFIER, nullable=False),
        sa.Column("trace_id", IDENTIFIER, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "package_id"], ["delivery_packages.tenant_id", "delivery_packages.id"]
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "quote_id", "quote_rev"],
            ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "generated_by"], ["memberships.tenant_id", "memberships.user_id"]
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "quote_id",
            "quote_rev",
            "kind",
            "format",
            name="uq_artifacts_quote_kind_format",
        ),
        sa.CheckConstraint(
            "(kind = 'QUOTE' AND format = 'html' AND filename = 'quote.html') OR "
            "(kind = 'PROPOSAL' AND format = 'html' AND filename = 'proposal.html') OR "
            "(kind = 'CITATIONS' AND format = 'csv' AND filename = 'citations.csv') OR "
            "(kind = 'MANIFEST' AND format = 'json' AND filename = 'manifest.json')",
            name="ck_artifacts_kind_format",
        ),
        sa.CheckConstraint("digest ~ '^[0-9a-f]{64}$'", name="ck_artifacts_digest"),
        sa.CheckConstraint("size_bytes >= 0", name="ck_artifacts_size"),
        sa.CheckConstraint(r"object_key !~ '(^/|\.\.|\\)'", name="ck_artifacts_object_key"),
        sa.CheckConstraint("status IN ('STAGING','FORMAL')", name="ck_artifacts_status"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index("ix_artifacts_package", "artifacts", ["tenant_id", "package_id"])


def downgrade() -> None:
    # 1. child tables of delivery and decisions.
    op.drop_index("ix_artifacts_package", table_name="artifacts")
    op.drop_table("artifacts")
    op.drop_table("delivery_packages")
    op.drop_index("ix_review_decisions_round", table_name="review_decisions")
    op.drop_index("uq_review_decisions_event_key", table_name="review_decisions")
    op.drop_table("review_decisions")

    # 2. review_tasks: remove P2 indexes, constraints and columns only.
    op.drop_index("uq_review_tasks_round_role", table_name="review_tasks")
    op.drop_index("ix_review_tasks_deadline", table_name="review_tasks")
    op.drop_index("ix_review_tasks_round", table_name="review_tasks")
    op.drop_constraint("fk_review_tasks_quote", "review_tasks", type_="foreignkey")
    op.drop_constraint("fk_review_tasks_round", "review_tasks", type_="foreignkey")
    op.drop_constraint("ck_review_tasks_row_version", "review_tasks", type_="check")
    op.drop_constraint("ck_review_tasks_role", "review_tasks", type_="check")
    op.drop_constraint("ck_review_tasks_p2_fields", "review_tasks", type_="check")
    op.drop_constraint("ck_review_tasks_status", "review_tasks", type_="check")
    op.drop_column("review_tasks", "row_version")
    op.drop_column("review_tasks", "created_at")
    op.drop_column("review_tasks", "decided_at")
    op.drop_column("review_tasks", "deadline_at")
    op.drop_column("review_tasks", "content_hash")
    op.drop_column("review_tasks", "required_role")
    op.drop_column("review_tasks", "quote_rev")
    op.drop_column("review_tasks", "quote_id")
    op.drop_column("review_tasks", "round_id")

    # 3. remaining P2 tables in reverse dependency order.
    op.drop_index("uq_review_rounds_one_pending", table_name="review_rounds")
    op.drop_index("ix_review_rounds_quote", table_name="review_rounds")
    op.drop_index("ix_review_rounds_pending_deadline", table_name="review_rounds")
    op.drop_table("review_rounds")
    op.drop_table("quote_lines")
    op.drop_index("uq_quotes_one_active_per_opportunity", table_name="quotes")
    op.drop_index("ix_quotes_content_hash", table_name="quotes")
    op.drop_index("ix_quotes_status_validity", table_name="quotes")
    op.drop_index("ix_quotes_opportunity_latest", table_name="quotes")
    op.drop_table("quotes")
    op.drop_table("proposals")
    op.drop_table("product_matches")
    op.drop_index("ix_requirements_latest", table_name="requirements")
    op.drop_table("requirements")
    op.drop_index("ix_opportunity_messages_opportunity", table_name="opportunity_messages")
    op.drop_table("opportunity_messages")
    op.drop_table("price_items")
    op.drop_index("ix_price_books_window", table_name="price_books")
    op.drop_table("price_books")
    op.drop_table("products")

    # 4. audit_events additions.
    op.drop_index("ix_audit_events_resource", table_name="audit_events")
    op.drop_constraint("ck_audit_details_object", "audit_events", type_="check")
    op.drop_column("audit_events", "details")

    # 5. idempotency_records: discard P2-scoped cache rows, restore P1 primary key.
    op.execute(sa.text("DELETE FROM idempotency_records WHERE route <> '' OR resource_id <> ''"))
    op.drop_constraint("pk_idempotency_records", "idempotency_records", type_="primary")
    op.create_primary_key(
        "idempotency_records_pkey",
        "idempotency_records",
        ["tenant_id", "actor_id", "operation", "key"],
    )
    op.drop_column("idempotency_records", "resource_id")
    op.drop_column("idempotency_records", "route")

    # 6. opportunities additions.
    op.drop_index("ix_opportunities_owner_updated", table_name="opportunities")
    op.drop_index("ix_opportunities_account_history", table_name="opportunities")
    op.drop_column("opportunities", "updated_at")
