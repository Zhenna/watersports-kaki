"""Thunder record: thunder_forecasts and lightning_hours

A quiet record, shown to nobody, to check how often MET Norway's hourly thunder symbol is right for Singapore.

thunder_forecasts: once an hour, for each public spot, what MET Norway said about the hours 1, 3, 6, 12 and 24 hours ahead
(sky: "thunder", "showers" or empty), and whether NEA's 24-hour forecast named thunder for that half-day, when it covered it.
lightning_hours: every 10 minutes, NEA's lightning strikes within 20 km of each public spot, kept per hour. polls says how
many checks the hour had, so an hour the feed was down is never read as "no lightning".

No personal data. Rows go with the spot (ON DELETE CASCADE). Row-level security is on, like every other table.

Revision ID: c2f7a9d4e816
Revises: a7c4e9b2d613
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c2f7a9d4e816"
down_revision = "a7c4e9b2d613"
branch_labels = None
depends_on = None

FORECASTS = "thunder_forecasts"
LIGHTNING = "lightning_hours"


def _rls(table: str) -> None:
    op.get_bind().execute(sa.text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))


def upgrade():
    op.create_table(
        FORECASTS,
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("spot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("spots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default="met_norway"),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_hour", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lead_hours", sa.SmallInteger, nullable=False),
        sa.Column("sky", sa.String(10), nullable=True),
        sa.Column("model_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nea_thundery", sa.Boolean, nullable=True),
        sa.CheckConstraint("sky IS NULL OR sky IN ('thunder', 'showers')", name="ck_thunder_forecasts_sky"),
        sa.UniqueConstraint("spot_id", "source", "target_hour", "lead_hours", name="uq_thunder_forecasts_target"),
    )
    op.create_index("ix_thunder_forecasts_target_hour", FORECASTS, ["target_hour"])
    _rls(FORECASTS)

    op.create_table(
        LIGHTNING,
        sa.Column("spot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("spots.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("hour_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("polls", sa.Integer, nullable=False, server_default="0"),
        sa.Column("strikes", sa.Integer, nullable=False, server_default="0"),
        sa.Column("nearest_km", sa.Float, nullable=True),
    )
    _rls(LIGHTNING)


def downgrade():
    op.drop_table(LIGHTNING)
    op.drop_index("ix_thunder_forecasts_target_hour", table_name=FORECASTS)
    op.drop_table(FORECASTS)
