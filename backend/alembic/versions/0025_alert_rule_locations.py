"""Add ``alert_rules.locations``, a location criterion for alert rules.

Alert rules could filter by keyword, company, tag, remote flag and years of
experience, but had no way to say "only São Paulo" or "only São José dos
Campos": location terms had to be smuggled in as keywords, where they were
matched against the description instead of the posting's detected location and
silently missed every board that reports one ("Remote - Brazil").

The column reuses the same accent/case-insensitive gate as the source-level
``locations`` config, so a rule matches exactly what the feed shows. Existing
rules default to an empty list, which keeps every job: no behaviour change
until a rule opts in.

Revision ID: 0025
Revises: 0024
Create Date: 2026-01-12
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alert_rules",
        sa.Column(
            "locations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("alert_rules", "locations")
