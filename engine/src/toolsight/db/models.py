"""The schema. Large files stay on disk, named by hash; tables hold facts about them."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ACTIONS = ("KEEP CUTTING", "TAKE A PHOTO", "CHANGE TOOL", "CAN'T TELL")


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Machine(Base):
    __tablename__ = "machine"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    source_doi: Mapped[str] = mapped_column(String(80))
    license: Mapped[str] = mapped_column(String(40))


class Tool(Base):
    __tablename__ = "tool"
    __table_args__ = (
        UniqueConstraint("machine_id", "number"),
        CheckConstraint("role in ('development', 'final', 'excluded')", name="role"),
        CheckConstraint("teeth > 0", name="teeth"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machine.id"))
    number: Mapped[int]
    material: Mapped[str] = mapped_column(String(20))
    teeth: Mapped[int]
    vc: Mapped[float | None]
    rpm: Mapped[float | None]
    fz: Mapped[float | None]
    ap: Mapped[float | None]
    role: Mapped[str] = mapped_column(String(12))
    role_reason: Mapped[str] = mapped_column(String(200))


class SensorFile(Base):
    __tablename__ = "sensor_file"
    __table_args__ = (CheckConstraint("rows > 0 and dt_us > 0", name="shape"),)
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    path: Mapped[str] = mapped_column(String(120))
    rows: Mapped[int]
    dt_us: Mapped[float]
    health: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Cut(Base):
    __tablename__ = "cut"
    __table_args__ = (CheckConstraint("number >= 0", name="number"),)
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime]
    sensor_sha256: Mapped[str | None] = mapped_column(ForeignKey("sensor_file.sha256"), unique=True)


class Image(Base):
    __tablename__ = "image"
    __table_args__ = (CheckConstraint("width > 0 and height > 0", name="size"),)
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"))
    name: Mapped[str] = mapped_column(String(120))
    path: Mapped[str] = mapped_column(String(120))
    taken_at: Mapped[datetime]
    width: Mapped[int]
    height: Mapped[int]
    usable: Mapped[bool] = mapped_column(default=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200))


class Pair(Base):
    """Why a photo is, or is not, joined to a cut."""

    __tablename__ = "pair"
    __table_args__ = (
        ForeignKeyConstraint(["tool_id", "cut_number"], ["cut.tool_id", "cut.number"]),
        UniqueConstraint("tool_id", "cut_number"),
        CheckConstraint("(cut_number is null) or (gap_s > 0)", name="photo_after_cut"),
    )
    image_sha256: Mapped[str] = mapped_column(ForeignKey("image.sha256"), primary_key=True)
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"))
    cut_number: Mapped[int | None]
    gap_s: Mapped[float | None]
    reason: Mapped[str] = mapped_column(String(200))
    published_agrees: Mapped[bool | None]


class WearLabel(Base):
    __tablename__ = "wear_label"
    __table_args__ = (
        UniqueConstraint("image_sha256", "source"),
        CheckConstraint("wear_um >= 0 and wear_um < 5000", name="wear"),
        CheckConstraint("source in ('expert', 'person')", name="source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    image_sha256: Mapped[str] = mapped_column(ForeignKey("image.sha256"))
    wear_um: Mapped[float]
    wear_type: Mapped[str | None] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(10))


class ModelVersion(Base):
    __tablename__ = "model_version"
    __table_args__ = (CheckConstraint("status in ('candidate','live','retired','refused')", name="status"),)
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(12))
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Prediction(Base):
    """One estimate: this cut, seen with the photo of ``photo_cut`` (null = no photo yet)."""

    __tablename__ = "prediction"
    __table_args__ = (
        ForeignKeyConstraint(["tool_id", "cut_number"], ["cut.tool_id", "cut.number"]),
        CheckConstraint("low <= wear and wear <= high", name="range_order"),
        CheckConstraint("photo_cut is null or photo_cut <= cut_number", name="no_future_photo"),
        CheckConstraint("p_worn between 0 and 1", name="p_worn"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    model_sha256: Mapped[str] = mapped_column(ForeignKey("model_version.sha256"))
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"))
    cut_number: Mapped[int]
    photo_cut: Mapped[int | None]
    wear: Mapped[float]
    low: Mapped[float]
    high: Mapped[float]
    p_worn: Mapped[float]


class Decision(Base):
    __tablename__ = "decision"
    __table_args__ = (
        ForeignKeyConstraint(["tool_id", "cut_number"], ["cut.tool_id", "cut.number"]),
        CheckConstraint(
            "action in ('KEEP CUTTING','TAKE A PHOTO','CHANGE TOOL','CAN''T TELL')", name="action"
        ),
        UniqueConstraint("request_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64))
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"))
    cut_number: Mapped[int]
    action: Mapped[str] = mapped_column(String(14))
    sentence: Mapped[str] = mapped_column(String(400))
    costs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Review(Base):
    """A person's answer: the wear they measured, or whether an alert was right."""

    __tablename__ = "review"
    __table_args__ = (
        ForeignKeyConstraint(["tool_id", "cut_number"], ["cut.tool_id", "cut.number"]),
        CheckConstraint("verdict in ('right','wrong') or verdict is null", name="verdict"),
        CheckConstraint("wear_um is null or (wear_um >= 0 and wear_um < 5000)", name="wear"),
        CheckConstraint("verdict is not null or wear_um is not null", name="says_something"),
        UniqueConstraint("request_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64))
    tool_id: Mapped[int] = mapped_column(ForeignKey("tool.id"))
    cut_number: Mapped[int]
    verdict: Mapped[str | None] = mapped_column(String(5))
    wear_um: Mapped[float | None]
    note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Quarantine(Base):
    __tablename__ = "quarantine"
    __table_args__ = (UniqueConstraint("source", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    reason: Mapped[str] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
