"""What should we try next? Ideas people tap "I'd go" on, and notes to WSK

Phase 2A Discover, agreed on 27 Dec 2026.

ideas: what WSK lists (you choose them; people suggest more by note). Where, when and group size are optional:
whoever organises decides. women_only and abroad are labels. sport is a sport slug; spot_slug, when set, is where a
kayak idea's group starts by default.
idea_interest: who tapped I'd go (one row per person and idea). Never shown as names; counts only from 3.
idea_notes: "I'll organise this" for a sport without groups yet, and "Suggest an idea". Emailed to WSK_REPORTS_TO by
the background job, Reply-To the person, like reports.

Seeded with the first five ideas. Row-level security on, no policies, as for every other table.

Revision ID: c4f8a2e6d913
Revises: b2e6a9d4c731
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "c4f8a2e6d913"
down_revision = "b2e6a9d4c731"
branch_labels = None
depends_on = None

SEED = [
    # slug, title, emoji, sport, spot_slug, place, when_text, group_size, women_only, abroad, level_tag, sort
    ("efoil-taster", "eFoil taster", "\U0001F3C4", "efoil", None, None, None, 4, False, None, "First-timers welcome", 10),
    ("surf-desaru", "Surf trip to Desaru", "\U0001F3C4\u200d\u2640\ufe0f", "surf", None, None, "A weekend", 4, True, "Malaysia", None, 20),
    ("sup-yoga", "SUP yoga", "\U0001F9D8\u200d\u2640\ufe0f", "sup", None, None, None, None, True, None, None, 30),
    ("paddle-clean-up", "Paddle and beach clean-up", "\U0001F6F6", "kayak", "pasir-ris-beach-carpark-e", "Pasir Ris",
     None, None, False, None, "All levels", 40),
    ("learn-keelboat", "Learn keelboat sailing together", "\u26f5", "sailing", None, "Operator to be decided", None, 4,
     False, None, "Beginners", 50),
]


def upgrade():
    op.create_table(
        "ideas",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False, unique=True),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("emoji", sa.String(16), nullable=True),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("spot_slug", sa.String(80), nullable=True),
        sa.Column("place", sa.String(80), nullable=True),
        sa.Column("when_text", sa.String(60), nullable=True),
        sa.Column("group_size", sa.Integer, nullable=True),
        sa.Column("women_only", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("abroad", sa.String(40), nullable=True),
        sa.Column("level_tag", sa.String(40), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="live"),
        sa.Column("sort", sa.Integer, nullable=False, server_default="100"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('live', 'hidden')", name="ck_ideas_status"),
        sa.CheckConstraint("group_size IS NULL OR group_size BETWEEN 2 AND 30", name="ck_ideas_group_size"),
    )
    op.create_table(
        "idea_interest",
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "idea_notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("ideas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('organise', 'suggest')", name="ck_idea_notes_kind"),
    )
    for t in ("ideas", "idea_interest", "idea_notes"):
        op.execute(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY')
    ideas = sa.table("ideas", *(sa.column(c) for c in ("slug", "title", "emoji", "sport", "spot_slug", "place", "when_text",
                                                         "group_size", "women_only", "abroad", "level_tag", "sort")))
    op.bulk_insert(ideas, [dict(zip(("slug", "title", "emoji", "sport", "spot_slug", "place", "when_text", "group_size",
                                     "women_only", "abroad", "level_tag", "sort"), row)) for row in SEED])


def downgrade():
    op.drop_table("idea_notes")
    op.drop_table("idea_interest")
    op.drop_table("ideas")
