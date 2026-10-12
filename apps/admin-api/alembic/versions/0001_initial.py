"""initial schema: state, audit, proposals + seeded defaults

Creates the same three tables as the SQLite store's SCHEMA constant and seeds
the default policy and frozen flag inside the migration transaction, so a
fresh database is deploy-consistent with the legacy single-file prototype.

Revision ID: 0001_initial
Revises:
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

# canonical(asdict(Policy())) — keys sorted, separators(',', ':').
DEFAULT_POLICY_JSON = (
    '{"assets":["USDC"],"automation_enabled":false,"chains":[84532],'
    '"daily_minor":50000,"per_transaction_minor":10000,"recipients":[],'
    '"reserve_minor":100000,"version":1}'
)


def upgrade():
    state = op.create_table(
        "state",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
    )
    op.create_table(
        "audit",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("previous", sa.String(64), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
    )
    op.create_table(
        "proposals",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("idem", sa.String(128), nullable=False),
        sa.Column("request", sa.Text(), nullable=False),
        sa.Column("decision", sa.String(40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.UniqueConstraint("actor", "idem", name="uq_proposals_actor_idem"),
    )
    op.bulk_insert(
        state,
        [
            {"key": "policy", "value": DEFAULT_POLICY_JSON},
            {"key": "frozen", "value": "false"},
        ],
    )


def downgrade():
    op.drop_table("proposals")
    op.drop_table("audit")
    op.drop_table("state")
