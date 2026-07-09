"""university documents schema

Revision ID: a1b2c3d4e5f6
Revises: 0c0951b4dfd3
Create Date: 2026-07-10 01:10:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "0c0951b4dfd3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PoC DB is disposable — clear SEC-shaped rows before reshaping columns.
    op.execute("DELETE FROM message_citations")
    op.execute("DELETE FROM document_chunks")
    op.execute("DELETE FROM document_tables")
    op.execute("DELETE FROM source_documents")

    op.drop_index("ix_document_tables_document_id", table_name="document_tables")
    op.drop_table("document_tables")

    op.drop_index("ix_source_documents_ticker_fiscal_year", table_name="source_documents")
    op.drop_constraint(
        "uq_source_documents_accession_number",
        "source_documents",
        type_="unique",
    )

    op.drop_column("source_documents", "ticker")
    op.drop_column("source_documents", "cik")
    op.drop_column("source_documents", "company_name")
    op.drop_column("source_documents", "form")
    op.drop_column("source_documents", "filing_date")
    op.drop_column("source_documents", "report_date")
    op.drop_column("source_documents", "fiscal_year")
    op.drop_column("source_documents", "accession_number")
    op.drop_column("source_documents", "primary_document")
    op.drop_column("source_documents", "source_url")

    op.add_column(
        "source_documents",
        sa.Column("title", sa.String(length=512), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("slug", sa.String(length=255), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("category", sa.String(length=64), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("institution", sa.String(length=255), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("document_number", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "source_documents",
        sa.Column("published_at", sa.Date(), nullable=True),
    )
    op.add_column(
        "source_documents",
        sa.Column("source_path", sa.String(length=512), nullable=False),
    )
    op.create_unique_constraint(
        "uq_source_documents_slug",
        "source_documents",
        ["slug"],
    )

    op.drop_column("message_citations", "ticker")
    op.drop_column("message_citations", "company_name")
    op.drop_column("message_citations", "form")
    op.drop_column("message_citations", "filing_date")
    op.drop_column("message_citations", "page")

    op.add_column(
        "message_citations",
        sa.Column("document_title", sa.String(length=512), nullable=False),
    )
    op.add_column(
        "message_citations",
        sa.Column("category", sa.String(length=64), nullable=False),
    )
    op.add_column(
        "message_citations",
        sa.Column("published_at", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("message_citations", "published_at")
    op.drop_column("message_citations", "category")
    op.drop_column("message_citations", "document_title")

    op.add_column(
        "message_citations",
        sa.Column("page", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "message_citations",
        sa.Column("filing_date", sa.Date(), nullable=False),
    )
    op.add_column(
        "message_citations",
        sa.Column("form", sa.String(length=16), nullable=False),
    )
    op.add_column(
        "message_citations",
        sa.Column("company_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "message_citations",
        sa.Column("ticker", sa.String(length=16), nullable=False),
    )

    op.drop_constraint("uq_source_documents_slug", "source_documents", type_="unique")
    op.drop_column("source_documents", "source_path")
    op.drop_column("source_documents", "published_at")
    op.drop_column("source_documents", "document_number")
    op.drop_column("source_documents", "institution")
    op.drop_column("source_documents", "category")
    op.drop_column("source_documents", "slug")
    op.drop_column("source_documents", "title")

    op.add_column(
        "source_documents",
        sa.Column("source_url", sa.Text(), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("primary_document", sa.String(length=255), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("accession_number", sa.String(length=32), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("fiscal_year", sa.Integer(), nullable=True),
    )
    op.add_column(
        "source_documents",
        sa.Column("report_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "source_documents",
        sa.Column("filing_date", sa.Date(), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("form", sa.String(length=16), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("company_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "source_documents",
        sa.Column("cik", sa.String(length=10), nullable=False),
    )
    op.add_column(
        "source_documents",
        sa.Column("ticker", sa.String(length=16), nullable=False),
    )
    op.create_unique_constraint(
        "uq_source_documents_accession_number",
        "source_documents",
        ["accession_number"],
    )
    op.create_index(
        "ix_source_documents_ticker_fiscal_year",
        "source_documents",
        ["ticker", "fiscal_year"],
        unique=False,
    )

    op.create_table(
        "document_tables",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("table_index", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("units", sa.String(length=255), nullable=True),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column(
            "table_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("source_html_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"], ["source_documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id",
            "table_index",
            name="uq_document_tables_document_table",
        ),
    )
    op.create_index(
        "ix_document_tables_document_id",
        "document_tables",
        ["document_id"],
        unique=False,
    )
