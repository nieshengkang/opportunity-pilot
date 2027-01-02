"""Tenant-scoped SQLAlchemy Core tables for the P1 foundation and P2 sales loop."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
identifier = sa.String(128)
content_hash_type = sa.CHAR(64)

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
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(["tenant_id", "account_id"], ["accounts.tenant_id", "accounts.id"]),
    _member_reference("owner_id"),
    sa.CheckConstraint("budget_incl_tax >= 0", name="ck_opportunity_budget"),
    sa.CheckConstraint("row_version >= 1", name="ck_opportunity_version"),
    sa.Index("ix_opportunities_owner", "tenant_id", "owner_id", "status", "created_at"),
)

products = sa.Table(
    "products",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("sku", sa.String(64), primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("unit", sa.String(32), nullable=False),
    sa.Column("capacity_per_controller", sa.Integer, nullable=True),
    sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.CheckConstraint(
        "capacity_per_controller IS NULL OR capacity_per_controller > 0",
        name="ck_products_capacity",
    ),
)

price_books = sa.Table(
    "price_books",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("currency", sa.String(3), nullable=False, server_default="CNY"),
    sa.Column("tax_rate", sa.Numeric(9, 6), nullable=False),
    sa.Column("rounding", sa.String(16), nullable=False, server_default="ROUND_HALF_UP"),
    sa.Column("quantum", sa.Numeric(9, 6), nullable=False, server_default=sa.text("0.010000")),
    sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
    sa.Column("effective_to", sa.DateTime(timezone=True), nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.CheckConstraint("currency = 'CNY'", name="ck_price_books_currency"),
    sa.CheckConstraint("tax_rate >= 0 AND tax_rate <= 1", name="ck_price_books_tax"),
    sa.CheckConstraint("rounding = 'ROUND_HALF_UP'", name="ck_price_books_rounding"),
    sa.CheckConstraint("quantum > 0", name="ck_price_books_quantum"),
    sa.CheckConstraint("effective_to > effective_from", name="ck_price_books_window"),
    sa.Index("ix_price_books_window", "tenant_id", "effective_from", "effective_to"),
)

price_items = sa.Table(
    "price_items",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("price_book_id", identifier, primary_key=True),
    sa.Column("sku", sa.String(64), primary_key=True),
    sa.Column("unit_price_excl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "price_book_id"], ["price_books.tenant_id", "price_books.id"]
    ),
    sa.ForeignKeyConstraint(["tenant_id", "sku"], ["products.tenant_id", "products.sku"]),
    sa.CheckConstraint("unit_price_excl_tax >= 0", name="ck_price_items_price"),
)

opportunity_messages = sa.Table(
    "opportunity_messages",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("body", sa.Text, nullable=False),
    sa.Column("created_by", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
    ),
    _member_reference("created_by"),
    sa.UniqueConstraint(
        "tenant_id", "opportunity_id", "id", name="uq_opportunity_messages_opportunity_id"
    ),
    sa.CheckConstraint(
        "char_length(body) BETWEEN 1 AND 4000", name="ck_opportunity_messages_body_length"
    ),
    sa.Index("ix_opportunity_messages_opportunity", "tenant_id", "opportunity_id", "created_at"),
)

requirements = sa.Table(
    "requirements",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("rev", sa.Integer, nullable=False),
    sa.Column("base_rev", sa.Integer, nullable=True),
    sa.Column("status", sa.String(16), nullable=False, server_default="DRAFT"),
    sa.Column("fields", JSONB(none_as_null=True), nullable=False),
    sa.Column(
        "missing", JSONB(none_as_null=True), nullable=False, server_default=sa.text("'[]'::jsonb")
    ),
    sa.Column(
        "source_refs",
        JSONB(none_as_null=True),
        nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    ),
    sa.Column("confirmed_by", identifier, nullable=True),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("created_by", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
    ),
    _member_reference("created_by"),
    _member_reference("confirmed_by"),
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
)

product_matches = sa.Table(
    "product_matches",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("requirement_rev", sa.Integer, nullable=False),
    sa.Column("release_id", sa.String(64), nullable=False),
    sa.Column("capacity_result", JSONB(none_as_null=True), nullable=False),
    sa.Column("dependency_path", JSONB(none_as_null=True), nullable=False),
    sa.Column(
        "unknowns", JSONB(none_as_null=True), nullable=False, server_default=sa.text("'[]'::jsonb")
    ),
    sa.Column("created_by", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id", "requirement_rev"],
        ["requirements.tenant_id", "requirements.opportunity_id", "requirements.rev"],
    ),
    _member_reference("created_by"),
    sa.UniqueConstraint(
        "tenant_id",
        "opportunity_id",
        "requirement_rev",
        name="uq_product_matches_requirement",
    ),
    sa.CheckConstraint(
        "jsonb_typeof(capacity_result) = 'object' AND jsonb_typeof(dependency_path) = 'array' "
        "AND jsonb_typeof(unknowns) = 'array'",
        name="ck_product_matches_json",
    ),
    sa.CheckConstraint("release_id = 'K1'", name="ck_product_matches_release"),
)

proposals = sa.Table(
    "proposals",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("rev", sa.Integer, nullable=False, server_default="1"),
    sa.Column("match_id", identifier, nullable=False),
    sa.Column("requirement_rev", sa.Integer, nullable=False),
    sa.Column("release_id", sa.String(64), nullable=False),
    sa.Column("lines", JSONB(none_as_null=True), nullable=False),
    sa.Column("citations", JSONB(none_as_null=True), nullable=False),
    sa.Column("created_by", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "match_id"], ["product_matches.tenant_id", "product_matches.id"]
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id", "requirement_rev"],
        ["requirements.tenant_id", "requirements.opportunity_id", "requirements.rev"],
    ),
    _member_reference("created_by"),
    sa.UniqueConstraint(
        "tenant_id", "opportunity_id", "requirement_rev", name="uq_proposals_requirement"
    ),
    sa.UniqueConstraint("tenant_id", "opportunity_id", "rev", name="uq_proposals_rev"),
    sa.CheckConstraint("rev = 1", name="ck_proposals_rev"),
    sa.CheckConstraint(
        "jsonb_typeof(lines) = 'array' AND jsonb_typeof(citations) = 'array'",
        name="ck_proposals_json",
    ),
)

quotes = sa.Table(
    "quotes",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("rev", sa.Integer, primary_key=True),
    sa.Column("base_rev", sa.Integer, nullable=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="DRAFT"),
    sa.Column("requirement_rev", sa.Integer, nullable=False),
    sa.Column("proposal_rev", sa.Integer, nullable=False),
    sa.Column("match_id", identifier, nullable=False),
    sa.Column("price_book_id", identifier, nullable=False),
    sa.Column("release_id", sa.String(64), nullable=False),
    sa.Column("approval_policy_version", sa.String(64), nullable=False, server_default="P2-AP-1"),
    sa.Column("template_version", sa.String(64), nullable=False, server_default="P2-TPL-1"),
    sa.Column("currency", sa.String(3), nullable=False, server_default="CNY"),
    sa.Column("budget_incl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("discount_rate", sa.Numeric(9, 6), nullable=False),
    sa.Column("tax_rate", sa.Numeric(9, 6), nullable=False),
    sa.Column("rounding", sa.String(16), nullable=False, server_default="ROUND_HALF_UP"),
    sa.Column("quantum", sa.Numeric(9, 6), nullable=False, server_default=sa.text("0.010000")),
    sa.Column("subtotal_excl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("net_total", sa.Numeric(18, 2), nullable=False),
    sa.Column("tax_total", sa.Numeric(18, 2), nullable=False),
    sa.Column("gross_total", sa.Numeric(18, 2), nullable=False),
    sa.Column("over_budget_by", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0.00")),
    sa.Column("can_submit", sa.Boolean, nullable=False),
    sa.Column(
        "blockers", JSONB(none_as_null=True), nullable=False, server_default=sa.text("'[]'::jsonb")
    ),
    sa.Column("required_roles", JSONB(none_as_null=True), nullable=False),
    sa.Column("content_hash", content_hash_type, nullable=False),
    sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
    sa.Column("change_reason", sa.Text, nullable=True),
    sa.Column("submitted_by", identifier, nullable=True),
    sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("superseded_by_rev", sa.Integer, nullable=True),
    sa.Column("created_by", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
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
    _member_reference("created_by"),
    _member_reference("submitted_by"),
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
        "superseded_by_rev IS NULL OR superseded_by_rev = rev + 1", name="ck_quotes_superseded"
    ),
    sa.CheckConstraint("valid_until > created_at", name="ck_quotes_validity"),
    sa.CheckConstraint("row_version >= 1", name="ck_quotes_row_version"),
    sa.Index("ix_quotes_status_validity", "tenant_id", "status", "valid_until"),
    sa.Index("ix_quotes_content_hash", "tenant_id", "content_hash"),
    sa.Index(
        "uq_quotes_one_active_per_opportunity",
        "tenant_id",
        "opportunity_id",
        unique=True,
        postgresql_where=sa.text("status IN ('DRAFT','IN_REVIEW','APPROVED')"),
    ),
)

quote_lines = sa.Table(
    "quote_lines",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("quote_id", identifier, primary_key=True),
    sa.Column("quote_rev", sa.Integer, primary_key=True),
    sa.Column("line_no", sa.Integer, primary_key=True),
    sa.Column("sku", sa.String(64), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("qty", sa.Integer, nullable=False),
    sa.Column("unit_price_excl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("line_subtotal_excl_tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("net", sa.Numeric(18, 2), nullable=False),
    sa.Column("tax", sa.Numeric(18, 2), nullable=False),
    sa.Column("gross", sa.Numeric(18, 2), nullable=False),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"], ["quotes.tenant_id", "quotes.id", "quotes.rev"]
    ),
    sa.UniqueConstraint("tenant_id", "quote_id", "quote_rev", "sku", name="uq_quote_lines_sku"),
    sa.CheckConstraint("qty > 0", name="ck_quote_lines_qty"),
    sa.CheckConstraint(
        "unit_price_excl_tax >= 0 AND line_subtotal_excl_tax = unit_price_excl_tax * qty "
        "AND net >= 0 AND tax >= 0 AND gross = net + tax",
        name="ck_quote_lines_amounts",
    ),
    sa.CheckConstraint("line_no >= 1", name="ck_quote_lines_line_no"),
)

review_rounds = sa.Table(
    "review_rounds",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("quote_id", identifier, nullable=False),
    sa.Column("quote_rev", sa.Integer, nullable=False),
    sa.Column("round_no", sa.Integer, nullable=False),
    sa.Column("subject_type", sa.String(16), nullable=False, server_default="QUOTE"),
    sa.Column("subject_id", identifier, nullable=False),
    sa.Column("subject_rev", sa.Integer, nullable=False),
    sa.Column("content_hash", content_hash_type, nullable=False),
    sa.Column("approval_policy_version", sa.String(64), nullable=False),
    sa.Column("required_roles", JSONB(none_as_null=True), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
    sa.Column("submitted_by", identifier, nullable=False),
    sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"], ["quotes.tenant_id", "quotes.id", "quotes.rev"]
    ),
    _member_reference("submitted_by"),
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
    sa.Index("ix_review_rounds_pending_deadline", "tenant_id", "status", "deadline_at"),
    sa.Index(
        "uq_review_rounds_one_pending",
        "tenant_id",
        "quote_id",
        "quote_rev",
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    ),
)

review_tasks = sa.Table(
    "review_tasks",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("opportunity_id", identifier, nullable=False),
    sa.Column("assignee_id", identifier, nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
    sa.Column("round_id", identifier, nullable=True),
    sa.Column("quote_id", identifier, nullable=True),
    sa.Column("quote_rev", sa.Integer, nullable=True),
    sa.Column("required_role", sa.String(32), nullable=True),
    sa.Column("content_hash", content_hash_type, nullable=True),
    sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
    sa.ForeignKeyConstraint(
        ["tenant_id", "opportunity_id"], ["opportunities.tenant_id", "opportunities.id"]
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "round_id"],
        ["review_rounds.tenant_id", "review_rounds.id"],
        name="fk_review_tasks_round",
        ondelete="RESTRICT",
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"],
        ["quotes.tenant_id", "quotes.id", "quotes.rev"],
        name="fk_review_tasks_quote",
        ondelete="RESTRICT",
    ),
    _member_reference("assignee_id"),
    sa.CheckConstraint(
        "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')",
        name="ck_review_tasks_status",
    ),
    sa.CheckConstraint(
        "round_id IS NULL OR (quote_id IS NOT NULL AND quote_rev IS NOT NULL AND "
        "required_role IN ('technical','finance') AND content_hash IS NOT NULL AND "
        "deadline_at IS NOT NULL)",
        name="ck_review_tasks_p2_fields",
    ),
    sa.CheckConstraint(
        "required_role IS NULL OR required_role IN ('technical','finance')",
        name="ck_review_tasks_role",
    ),
    sa.CheckConstraint("row_version >= 1", name="ck_review_tasks_row_version"),
    sa.Index("ix_review_tasks_assignee", "tenant_id", "assignee_id", "status"),
    sa.Index("ix_review_tasks_round", "tenant_id", "round_id"),
    sa.Index("ix_review_tasks_deadline", "tenant_id", "status", "deadline_at"),
    sa.Index(
        "uq_review_tasks_round_role",
        "tenant_id",
        "round_id",
        "required_role",
        unique=True,
        postgresql_where=sa.text("round_id IS NOT NULL"),
    ),
)

review_decisions = sa.Table(
    "review_decisions",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("round_id", identifier, nullable=False),
    sa.Column("task_id", identifier, nullable=False),
    sa.Column("quote_id", identifier, nullable=False),
    sa.Column("quote_rev", sa.Integer, nullable=False),
    sa.Column("actor_id", identifier, nullable=False),
    sa.Column("role", sa.String(32), nullable=False),
    sa.Column("verdict", sa.String(8), nullable=False),
    sa.Column("reason", sa.Text, nullable=True),
    sa.Column("content_hash", content_hash_type, nullable=False),
    sa.Column("event_key", identifier, nullable=True),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "round_id"], ["review_rounds.tenant_id", "review_rounds.id"]
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "task_id"], ["review_tasks.tenant_id", "review_tasks.id"]
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"], ["quotes.tenant_id", "quotes.id", "quotes.rev"]
    ),
    _member_reference("actor_id"),
    sa.UniqueConstraint("tenant_id", "task_id", name="uq_review_decisions_task"),
    sa.UniqueConstraint("tenant_id", "round_id", "role", name="uq_review_decisions_round_role"),
    sa.Index(
        "uq_review_decisions_event_key",
        "tenant_id",
        "event_key",
        unique=True,
        postgresql_where=sa.text("event_key IS NOT NULL"),
    ),
    sa.CheckConstraint("role IN ('technical','finance')", name="ck_review_decisions_role"),
    sa.CheckConstraint("verdict IN ('APPROVE','REJECT')", name="ck_review_decisions_verdict"),
    sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_review_decisions_hash"),
    sa.CheckConstraint(
        "verdict <> 'REJECT' OR (reason IS NOT NULL AND "
        "char_length(btrim(reason)) BETWEEN 1 AND 100)",
        name="ck_review_decisions_reject_reason",
    ),
    sa.CheckConstraint(
        "reason IS NULL OR char_length(reason) <= 100", name="ck_review_decisions_reason_length"
    ),
    sa.Index("ix_review_decisions_round", "tenant_id", "round_id", "decided_at"),
)

delivery_packages = sa.Table(
    "delivery_packages",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("quote_id", identifier, nullable=False),
    sa.Column("quote_rev", sa.Integer, nullable=False),
    sa.Column("content_hash", content_hash_type, nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="FORMAL"),
    sa.Column("manifest", JSONB(none_as_null=True), nullable=False),
    sa.Column("requested_by", identifier, nullable=False),
    sa.Column("generated_by", identifier, nullable=False),
    sa.Column(
        "generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"], ["quotes.tenant_id", "quotes.id", "quotes.rev"]
    ),
    _member_reference("requested_by"),
    _member_reference("generated_by"),
    sa.UniqueConstraint(
        "tenant_id", "quote_id", "quote_rev", name="uq_delivery_packages_quote_rev"
    ),
    sa.CheckConstraint(
        "status IN ('STAGING','FORMAL','FAILED')", name="ck_delivery_packages_status"
    ),
    sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_delivery_packages_hash"),
    sa.CheckConstraint("jsonb_typeof(manifest) = 'object'", name="ck_delivery_packages_manifest"),
)

artifacts = sa.Table(
    "artifacts",
    metadata,
    sa.Column("tenant_id", identifier, primary_key=True),
    sa.Column("id", identifier, primary_key=True),
    sa.Column("package_id", identifier, nullable=False),
    sa.Column("quote_id", identifier, nullable=False),
    sa.Column("quote_rev", sa.Integer, nullable=False),
    sa.Column("kind", sa.String(16), nullable=False),
    sa.Column("format", sa.String(8), nullable=False),
    sa.Column("filename", sa.String(128), nullable=False),
    sa.Column("object_key", sa.Text, nullable=False),
    sa.Column("digest", content_hash_type, nullable=False),
    sa.Column("size_bytes", sa.BigInteger, nullable=False),
    sa.Column("content_type", sa.String(128), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="FORMAL"),
    sa.Column("generated_by", identifier, nullable=False),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "package_id"], ["delivery_packages.tenant_id", "delivery_packages.id"]
    ),
    sa.ForeignKeyConstraint(
        ["tenant_id", "quote_id", "quote_rev"], ["quotes.tenant_id", "quotes.id", "quotes.rev"]
    ),
    _member_reference("generated_by"),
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
    sa.Index("ix_artifacts_package", "tenant_id", "package_id"),
)

idempotency_records = sa.Table(
    "idempotency_records",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("actor_id", identifier, nullable=False),
    sa.Column("operation", identifier, nullable=False),
    sa.Column("route", sa.String(256), nullable=False, server_default=""),
    sa.Column("resource_id", identifier, nullable=False, server_default=""),
    sa.Column("key", identifier, nullable=False),
    sa.Column("request_hash", sa.String(128), nullable=False),
    sa.Column("response_json", JSONB(none_as_null=True)),
    sa.Column("status_code", sa.Integer),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    _member_reference("actor_id"),
    sa.PrimaryKeyConstraint(
        "tenant_id",
        "actor_id",
        "operation",
        "route",
        "resource_id",
        "key",
        name="pk_idempotency_records",
    ),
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
    sa.Column(
        "details",
        JSONB(none_as_null=True),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    ),
    _member_reference("actor_id"),
    sa.CheckConstraint("jsonb_typeof(details) = 'object'", name="ck_audit_details_object"),
    sa.Index("ix_audit_events_trace", "tenant_id", "trace_id"),
    sa.Index("ix_audit_events_resource", "tenant_id", "resource_id", "created_at"),
)

# Descending-order indexes are declared after their tables so metadata carries the same
# expressions that PostgreSQL reflects during `alembic check`.
sa.Index(
    "ix_opportunities_account_history",
    opportunities.c.tenant_id,
    opportunities.c.account_id,
    opportunities.c.updated_at.desc(),
    opportunities.c.id,
)
sa.Index(
    "ix_opportunities_owner_updated",
    opportunities.c.tenant_id,
    opportunities.c.owner_id,
    opportunities.c.status,
    opportunities.c.updated_at.desc(),
)
sa.Index(
    "ix_requirements_latest",
    requirements.c.tenant_id,
    requirements.c.opportunity_id,
    requirements.c.rev.desc(),
)
sa.Index(
    "ix_quotes_opportunity_latest",
    quotes.c.tenant_id,
    quotes.c.opportunity_id,
    quotes.c.rev.desc(),
)
sa.Index(
    "ix_review_rounds_quote",
    review_rounds.c.tenant_id,
    review_rounds.c.quote_id,
    review_rounds.c.quote_rev,
    review_rounds.c.round_no.desc(),
)

# P3 workflow reliability & recovery tables (migration 0004).
workflow_runs = sa.Table(
    "workflow_runs",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("id", identifier, nullable=False),
    sa.Column("thread_id", identifier, nullable=False),
    sa.Column("attempt_no", sa.Integer, nullable=False, server_default="1"),
    sa.Column("graph_name", sa.String(64), nullable=False, server_default="sales_review"),
    sa.Column("graph_version", sa.String(32), nullable=False, server_default="p3.v1"),
    sa.Column("subject_type", sa.String(32), nullable=False, server_default="QUOTE"),
    sa.Column("quote_id", identifier, nullable=False),
    sa.Column("quote_rev", sa.Integer, nullable=False),
    sa.Column("round_id", identifier, nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="QUEUED"),
    sa.Column("outcome", sa.String(32), nullable=True),
    sa.Column("checkpoint_ref", sa.String(256), nullable=True),
    sa.Column("live_interrupt_id", identifier, nullable=True),
    sa.Column("last_seq", sa.Integer, nullable=False, server_default="0"),
    sa.Column("error_code", sa.String(64), nullable=True),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("waiting_since", sa.DateTime(timezone=True), nullable=True),
    sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("row_version", sa.Integer, nullable=False, server_default="1"),
    sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_workflow_runs"),
    sa.UniqueConstraint("tenant_id", "thread_id", name="uq_workflow_runs_thread"),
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
    sa.Index(
        "uq_workflow_runs_active_round",
        "tenant_id",
        "round_id",
        unique=True,
        postgresql_where=sa.text("status IN ('QUEUED','RUNNING','WAITING','RETRYABLE')"),
    ),
    sa.Index("ix_workflow_runs_round", "tenant_id", "round_id", "created_at"),
    sa.Index("ix_workflow_runs_status", "tenant_id", "status", "updated_at"),
)

run_events = sa.Table(
    "run_events",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("run_id", identifier, nullable=False),
    sa.Column("seq", sa.Integer, nullable=False),
    sa.Column("event_type", sa.String(64), nullable=False),
    sa.Column("node_name", sa.String(64), nullable=True),
    sa.Column(
        "payload",
        JSONB(none_as_null=True),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    ),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.PrimaryKeyConstraint("id", name="pk_run_events"),
    sa.UniqueConstraint("tenant_id", "run_id", "seq", name="uq_run_events_run_seq"),
    sa.ForeignKeyConstraint(
        ["tenant_id", "run_id"],
        ["workflow_runs.tenant_id", "workflow_runs.id"],
        name="fk_run_events_run",
        ondelete="CASCADE",
    ),
    sa.CheckConstraint("seq >= 1", name="ck_run_events_seq"),
    sa.CheckConstraint("jsonb_typeof(payload) = 'object'", name="ck_run_events_payload"),
    sa.Index("ix_run_events_stream", "tenant_id", "run_id", "seq"),
)

jobs = sa.Table(
    "jobs",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("id", identifier, nullable=False),
    sa.Column("kind", sa.String(64), nullable=False),
    sa.Column("run_id", identifier, nullable=True),
    sa.Column("round_id", identifier, nullable=True),
    sa.Column("dedupe_key", sa.String(256), nullable=False),
    sa.Column(
        "payload_ref",
        JSONB(none_as_null=True),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    ),
    sa.Column("status", sa.String(32), nullable=False, server_default="QUEUED"),
    sa.Column("attempt", sa.Integer, nullable=False, server_default="0"),
    sa.Column("max_attempts", sa.Integer, nullable=False, server_default="3"),
    sa.Column("claim_epoch", sa.BigInteger, nullable=False, server_default="0"),
    sa.Column("claimed_by", identifier, nullable=True),
    sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    sa.Column(
        "available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("last_error_code", sa.String(64), nullable=True),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_jobs"),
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
    sa.Index(
        "uq_jobs_active_dedupe",
        "tenant_id",
        "dedupe_key",
        unique=True,
        postgresql_where=sa.text("status IN ('QUEUED','CLAIMED','RETRYABLE')"),
    ),
    sa.Index(
        "ix_jobs_claimable",
        "status",
        "available_at",
        postgresql_where=sa.text("status IN ('QUEUED','RETRYABLE')"),
    ),
    sa.Index(
        "ix_jobs_expired_lease",
        "lease_until",
        postgresql_where=sa.text("status = 'CLAIMED'"),
    ),
)

inbox = sa.Table(
    "inbox",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("event_key", sa.String(320), nullable=False),
    sa.Column("source", sa.String(32), nullable=False),
    sa.Column("kind", sa.String(64), nullable=False, server_default="REVIEW_DECISION"),
    sa.Column("target_type", sa.String(32), nullable=False, server_default="REVIEW_TASK"),
    sa.Column("target_id", identifier, nullable=False),
    sa.Column("actor_id", identifier, nullable=False),
    sa.Column("payload_hash", content_hash_type, nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("ignore_reason", sa.String(64), nullable=True),
    sa.Column("duplicate_count", sa.Integer, nullable=False, server_default="0"),
    sa.Column("cached_status", sa.Integer, nullable=True),
    sa.Column("cached_response", JSONB(none_as_null=True), nullable=True),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "processed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.PrimaryKeyConstraint("tenant_id", "event_key", name="pk_inbox"),
    sa.ForeignKeyConstraint(
        ["tenant_id"],
        ["tenants.id"],
        name="fk_inbox_tenant",
        ondelete="CASCADE",
    ),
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
    sa.Index("ix_inbox_target", "tenant_id", "target_id", "received_at"),
)

outbox = sa.Table(
    "outbox",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("id", identifier, nullable=False),
    sa.Column("event_key", sa.String(256), nullable=False),
    sa.Column("kind", sa.String(64), nullable=False),
    sa.Column("run_id", identifier, nullable=False),
    sa.Column("round_id", identifier, nullable=False),
    sa.Column(
        "payload",
        JSONB(none_as_null=True),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    ),
    sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
    sa.Column("attempt", sa.Integer, nullable=False, server_default="0"),
    sa.Column(
        "available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("last_error_code", sa.String(64), nullable=True),
    sa.Column("trace_id", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_outbox"),
    sa.UniqueConstraint("tenant_id", "event_key", name="uq_outbox_event_key"),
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
    sa.Index(
        "ix_outbox_pending",
        "status",
        "available_at",
        postgresql_where=sa.text("status = 'PENDING'"),
    ),
)

review_task_forms = sa.Table(
    "review_task_forms",
    metadata,
    sa.Column("tenant_id", identifier, nullable=False),
    sa.Column("task_id", identifier, nullable=False),
    sa.Column("round_id", identifier, nullable=False),
    sa.Column("required_role", sa.String(32), nullable=False),
    sa.Column("form_schema_version", sa.String(32), nullable=False, server_default="p3.form.v1"),
    sa.Column("form_payload", JSONB(none_as_null=True), nullable=False),
    sa.Column("prepared_by_run_id", identifier, nullable=False),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column(
        "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.PrimaryKeyConstraint("tenant_id", "task_id", name="pk_review_task_forms"),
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
    sa.CheckConstraint(
        "required_role IN ('technical','finance')",
        name="ck_review_task_forms_role",
    ),
    sa.CheckConstraint(
        "jsonb_typeof(form_payload) = 'object'",
        name="ck_review_task_forms_payload",
    ),
)
