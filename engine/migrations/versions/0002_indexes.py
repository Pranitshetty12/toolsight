"""indexes for the two questions the app asks most: one tool's story, and the newest decision"""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_index("ix_prediction_story", "prediction", ["tool_id", "cut_number", "photo_cut"])
    op.create_index("ix_decision_tool_newest", "decision", ["tool_id", "id"])
    op.create_index("ix_review_tool_newest", "review", ["tool_id", "id"])
    op.create_index("ix_image_tool", "image", ["tool_id"])


def downgrade() -> None:
    op.drop_index("ix_image_tool", "image")
    op.drop_index("ix_review_tool_newest", "review")
    op.drop_index("ix_decision_tool_newest", "decision")
    op.drop_index("ix_prediction_story", "prediction")
