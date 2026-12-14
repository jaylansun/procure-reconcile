"""物料、换算版本、订单行、收货及履约历史。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_fulfilment"
down_revision = "0005_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "materials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("specification", sa.String(length=200), nullable=True),
        sa.Column("version", sa.BigInteger(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_material_name_nonblank"),
        sa.CheckConstraint("version >= 1", name="ck_material_version_positive"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "conversions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("from_unit_id", sa.Uuid(), nullable=False),
        sa.Column("to_unit_id", sa.Uuid(), nullable=False),
        sa.Column("factor", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("factor > 0 AND version > 0", name="ck_conversion_positive"),
        sa.CheckConstraint("from_unit_id <> to_unit_id", name="ck_conversion_direction"),
        sa.ForeignKeyConstraint(
            ["from_unit_id"],
            ["units.id"],
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
        ),
        sa.ForeignKeyConstraint(
            ["to_unit_id"],
            ["units.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "material_id", "from_unit_id", "to_unit_id", "version", name="uq_conversion_version"
        ),
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_no", sa.String(length=80), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_name", sa.String(length=200), nullable=False),
        sa.Column("supplier_version", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('draft','active')", name="ck_order_status"),
        sa.CheckConstraint("version > 0", name="ck_order_version"),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_no"),
    )
    op.create_table(
        "order_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("material_name", sa.String(length=200), nullable=False),
        sa.Column("material_version", sa.BigInteger(), nullable=False),
        sa.Column("specification", sa.String(length=200), nullable=True),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("unit_name", sa.String(length=50), nullable=False),
        sa.Column("unit_version", sa.BigInteger(), nullable=False),
        sa.Column("original_quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("basis", sa.String(length=16), nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("net", sa.Numeric(precision=36, scale=2), nullable=False),
        sa.Column("tax", sa.Numeric(precision=36, scale=2), nullable=False),
        sa.Column("gross", sa.Numeric(precision=36, scale=2), nullable=False),
        sa.Column("calculation_version", sa.String(length=32), nullable=False),
        sa.Column("price_version", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "basis IN ('tax_inclusive','tax_exclusive')", name="ck_order_line_basis"
        ),
        sa.CheckConstraint("gross = net + tax", name="ck_order_line_amounts"),
        sa.CheckConstraint(
            "quantity > 0 AND original_quantity > 0 AND unit_price >= 0 AND tax_rate >= 0",
            name="ck_order_line_numbers",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_order_lines_order_id"), "order_lines", ["order_id"], unique=False)
    op.create_table(
        "receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_line_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=True),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("source", postgresql.JSONB(), nullable=False),
        sa.Column("arrived", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("initial_accepted", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("initial_problem", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("initial_excess", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("accepted", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("pending", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("reserved", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("excess", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("reversed", sa.Boolean(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "arrived > 0 AND arrived = initial_accepted + initial_problem "
            "AND initial_accepted >= 0 AND initial_problem >= initial_excess "
            "AND initial_excess >= 0",
            name="ck_receipt_arrival",
        ),
        sa.CheckConstraint(
            "reserved >= 0 AND excess >= 0 AND pending >= reserved + excess AND accepted >= 0 "
            "AND pending + accepted <= arrived AND version > 0",
            name="ck_receipt_balance",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["stored_files.file_id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_line_id"],
            ["order_lines.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_receipts_order_line_id"), "receipts", ["order_line_id"], unique=False)
    op.create_table(
        "fulfilment_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("order_line_id", sa.Uuid(), nullable=True),
        sa.Column("receipt_id", sa.Uuid(), nullable=True),
        sa.Column("related_id", sa.Uuid(), nullable=True),
        sa.Column("corrects_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column("remaining", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("reversed", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "version > 0 AND remaining >= 0 AND remaining <= COALESCE(quantity,0)",
            name="ck_fulfilment_remaining",
        ),
        sa.ForeignKeyConstraint(
            ["corrects_id"],
            ["fulfilment_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_line_id"],
            ["order_lines.id"],
        ),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["related_id"],
            ["fulfilment_events.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("corrects_id"),
        sa.UniqueConstraint("order_id", "version", name="uq_fulfilment_version"),
    )


def downgrade() -> None:
    op.drop_table("fulfilment_events")
    op.drop_index(op.f("ix_receipts_order_line_id"), table_name="receipts")
    op.drop_table("receipts")
    op.drop_index(op.f("ix_order_lines_order_id"), table_name="order_lines")
    op.drop_table("order_lines")
    op.drop_table("orders")
    op.drop_table("conversions")
    op.drop_table("materials")
