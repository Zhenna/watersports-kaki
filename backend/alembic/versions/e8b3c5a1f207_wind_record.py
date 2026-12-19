"""Wind record: forecast wind beside the thunder forecast, and measured wind

thunder_forecasts gains kn and from_deg: MET Norway's wind for each recorded hour, now also for the current hour (lead 0).
wind_observations: measured wind per spot. source "nea_station" is written every 10 minutes from the station the card uses;
source "sensor" is for readings taken now and then with a handheld or fixed sensor, at any time. Shown to nobody: kept to
compare the forecast with the measured wind before building a short-term correction.

No personal data. Rows go with the spot (ON DELETE CASCADE). Row-level security is on, like every other table.

Revision ID: e8b3c5a1f207
Revises: c2f7a9d4e816
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e8b3c5a1f207"
down_revision = "c2f7a9d4e816"
branch_labels = None
depends_on = None

TABLE = "wind_observations"


def upgrade():
    op.add_column("thunder_forecasts", sa.Column("kn", sa.Float, nullable=True))
    op.add_column("thunder_forecasts", sa.Column("from_deg", sa.Float, nullable=True))
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("spot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("spots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("station_id", sa.String(40), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kn", sa.Float, nullable=False),
        sa.Column("from_deg", sa.Float, nullable=True),
        sa.Column("note", sa.String(200), nullable=True),
        sa.CheckConstraint("source IN ('nea_station', 'sensor')", name="ck_wind_observations_source"),
        sa.CheckConstraint("kn >= 0", name="ck_wind_observations_kn"),
        sa.UniqueConstraint("spot_id", "source", "observed_at", name="uq_wind_observations_reading"),
    )
    op.create_index("ix_wind_observations_observed_at", TABLE, ["observed_at"])
    op.get_bind().execute(sa.text(f'ALTER TABLE public."{TABLE}" ENABLE ROW LEVEL SECURITY'))


def downgrade():
    op.drop_index("ix_wind_observations_observed_at", table_name=TABLE)
    op.drop_table(TABLE)
    op.drop_column("thunder_forecasts", "from_deg")
    op.drop_column("thunder_forecasts", "kn")
