"""fixture workbench

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fixture_schemas",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fixture_schemas_updated_at", "fixture_schemas", ["updated_at"])

    op.create_table(
        "fixture_scenarios",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("schema_id", sa.String(24), nullable=False),
        sa.Column("field", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("expected_code", sa.String(40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_fixture_scenarios_schema_id", "fixture_scenarios", ["schema_id"])

    op.create_table(
        "fixture_runs",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("schema_id", sa.String(24), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("scenario_count", sa.Integer(), nullable=False),
        sa.Column("test_goal", sa.String(300), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fixture_runs_schema_id", "fixture_runs", ["schema_id"])
    op.create_index("ix_fixture_runs_created_at", "fixture_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_fixture_runs_created_at", table_name="fixture_runs")
    op.drop_index("ix_fixture_runs_schema_id", table_name="fixture_runs")
    op.drop_table("fixture_runs")
    op.drop_index("ix_fixture_scenarios_schema_id", table_name="fixture_scenarios")
    op.drop_table("fixture_scenarios")
    op.drop_index("ix_fixture_schemas_updated_at", table_name="fixture_schemas")
    op.drop_table("fixture_schemas")
