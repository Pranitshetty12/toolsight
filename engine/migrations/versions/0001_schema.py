"""schema"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "machine",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("source_doi", sa.String(length=80), nullable=False),
        sa.Column("license", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_machine")),
        sa.UniqueConstraint("name", name=op.f("uq_machine_name")),
    )
    op.create_table(
        "model_version",
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "status in ('candidate','live','retired','refused')", name=op.f("ck_model_version_status")
        ),
        sa.PrimaryKeyConstraint("sha256", name=op.f("pk_model_version")),
    )
    op.create_table(
        "quarantine",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("reason", sa.String(length=240), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quarantine")),
        sa.UniqueConstraint("source", "name", name=op.f("uq_quarantine_source_name")),
    )
    op.create_table(
        "sensor_file",
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("path", sa.String(length=120), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("dt_us", sa.Double(), nullable=False),
        sa.Column("health", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("rows > 0 and dt_us > 0", name=op.f("ck_sensor_file_shape")),
        sa.PrimaryKeyConstraint("sha256", name=op.f("pk_sensor_file")),
    )
    op.create_table(
        "tool",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("material", sa.String(length=20), nullable=False),
        sa.Column("teeth", sa.Integer(), nullable=False),
        sa.Column("vc", sa.Double(), nullable=True),
        sa.Column("rpm", sa.Double(), nullable=True),
        sa.Column("fz", sa.Double(), nullable=True),
        sa.Column("ap", sa.Double(), nullable=True),
        sa.Column("role", sa.String(length=12), nullable=False),
        sa.Column("role_reason", sa.String(length=200), nullable=False),
        sa.CheckConstraint("role in ('development', 'final', 'excluded')", name=op.f("ck_tool_role")),
        sa.CheckConstraint("teeth > 0", name=op.f("ck_tool_teeth")),
        sa.ForeignKeyConstraint(["machine_id"], ["machine.id"], name=op.f("fk_tool_machine_id_machine")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tool")),
        sa.UniqueConstraint("machine_id", "number", name=op.f("uq_tool_machine_id_number")),
    )
    op.create_table(
        "cut",
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("sensor_sha256", sa.String(length=64), nullable=True),
        sa.CheckConstraint("number >= 0", name=op.f("ck_cut_number")),
        sa.ForeignKeyConstraint(
            ["sensor_sha256"], ["sensor_file.sha256"], name=op.f("fk_cut_sensor_sha256_sensor_file")
        ),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_cut_tool_id_tool")),
        sa.PrimaryKeyConstraint("tool_id", "number", name=op.f("pk_cut")),
        sa.UniqueConstraint("sensor_sha256", name=op.f("uq_cut_sensor_sha256")),
    )
    op.create_table(
        "image",
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("path", sa.String(length=120), nullable=False),
        sa.Column("taken_at", sa.DateTime(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("usable", sa.Boolean(), nullable=False),
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
        sa.CheckConstraint("width > 0 and height > 0", name=op.f("ck_image_size")),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_image_tool_id_tool")),
        sa.PrimaryKeyConstraint("sha256", name=op.f("pk_image")),
    )
    op.create_table(
        "decision",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("cut_number", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=14), nullable=False),
        sa.Column("sentence", sa.String(length=400), nullable=False),
        sa.Column("costs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "action in ('KEEP CUTTING','TAKE A PHOTO','CHANGE TOOL','CAN''T TELL')",
            name=op.f("ck_decision_action"),
        ),
        sa.ForeignKeyConstraint(
            ["tool_id", "cut_number"],
            ["cut.tool_id", "cut.number"],
            name=op.f("fk_decision_tool_id_cut_number_cut"),
        ),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_decision_tool_id_tool")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_decision")),
        sa.UniqueConstraint("request_id", name=op.f("uq_decision_request_id")),
    )
    op.create_table(
        "pair",
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("cut_number", sa.Integer(), nullable=True),
        sa.Column("gap_s", sa.Double(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("published_agrees", sa.Boolean(), nullable=True),
        sa.CheckConstraint("(cut_number is null) or (gap_s > 0)", name=op.f("ck_pair_photo_after_cut")),
        sa.ForeignKeyConstraint(["image_sha256"], ["image.sha256"], name=op.f("fk_pair_image_sha256_image")),
        sa.ForeignKeyConstraint(
            ["tool_id", "cut_number"],
            ["cut.tool_id", "cut.number"],
            name=op.f("fk_pair_tool_id_cut_number_cut"),
        ),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_pair_tool_id_tool")),
        sa.PrimaryKeyConstraint("image_sha256", name=op.f("pk_pair")),
        sa.UniqueConstraint("tool_id", "cut_number", name=op.f("uq_pair_tool_id_cut_number")),
    )
    op.create_table(
        "prediction",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("model_sha256", sa.String(length=64), nullable=False),
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("cut_number", sa.Integer(), nullable=False),
        sa.Column("photo_cut", sa.Integer(), nullable=True),
        sa.Column("wear", sa.Double(), nullable=False),
        sa.Column("low", sa.Double(), nullable=False),
        sa.Column("high", sa.Double(), nullable=False),
        sa.Column("p_worn", sa.Double(), nullable=False),
        sa.CheckConstraint("low <= wear and wear <= high", name=op.f("ck_prediction_range_order")),
        sa.CheckConstraint("p_worn between 0 and 1", name=op.f("ck_prediction_p_worn")),
        sa.CheckConstraint(
            "photo_cut is null or photo_cut <= cut_number", name=op.f("ck_prediction_no_future_photo")
        ),
        sa.ForeignKeyConstraint(
            ["model_sha256"], ["model_version.sha256"], name=op.f("fk_prediction_model_sha256_model_version")
        ),
        sa.ForeignKeyConstraint(
            ["tool_id", "cut_number"],
            ["cut.tool_id", "cut.number"],
            name=op.f("fk_prediction_tool_id_cut_number_cut"),
        ),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_prediction_tool_id_tool")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prediction")),
    )
    op.create_table(
        "review",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("tool_id", sa.Integer(), nullable=False),
        sa.Column("cut_number", sa.Integer(), nullable=False),
        sa.Column("verdict", sa.String(length=5), nullable=True),
        sa.Column("wear_um", sa.Double(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("verdict in ('right','wrong') or verdict is null", name=op.f("ck_review_verdict")),
        sa.CheckConstraint(
            "verdict is not null or wear_um is not null", name=op.f("ck_review_says_something")
        ),
        sa.CheckConstraint(
            "wear_um is null or (wear_um >= 0 and wear_um < 5000)", name=op.f("ck_review_wear")
        ),
        sa.ForeignKeyConstraint(
            ["tool_id", "cut_number"],
            ["cut.tool_id", "cut.number"],
            name=op.f("fk_review_tool_id_cut_number_cut"),
        ),
        sa.ForeignKeyConstraint(["tool_id"], ["tool.id"], name=op.f("fk_review_tool_id_tool")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review")),
        sa.UniqueConstraint("request_id", name=op.f("uq_review_request_id")),
    )
    op.create_table(
        "wear_label",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column("wear_um", sa.Double(), nullable=False),
        sa.Column("wear_type", sa.String(length=30), nullable=True),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.CheckConstraint("source in ('expert', 'person')", name=op.f("ck_wear_label_source")),
        sa.CheckConstraint("wear_um >= 0 and wear_um < 5000", name=op.f("ck_wear_label_wear")),
        sa.ForeignKeyConstraint(
            ["image_sha256"], ["image.sha256"], name=op.f("fk_wear_label_image_sha256_image")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wear_label")),
        sa.UniqueConstraint("image_sha256", "source", name=op.f("uq_wear_label_image_sha256_source")),
    )


def downgrade() -> None:
    op.drop_table("wear_label")
    op.drop_table("review")
    op.drop_table("prediction")
    op.drop_table("pair")
    op.drop_table("decision")
    op.drop_table("image")
    op.drop_table("cut")
    op.drop_table("tool")
    op.drop_table("sensor_file")
    op.drop_table("quarantine")
    op.drop_table("model_version")
    op.drop_table("machine")
