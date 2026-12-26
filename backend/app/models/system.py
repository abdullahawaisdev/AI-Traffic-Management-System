"""System log, administrator note and application settings models."""
from __future__ import annotations

from sqlalchemy import ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class SystemLog(IdMixin, TimestampMixin, Base):
    __tablename__ = "system_logs"
    __table_args__ = (
        Index("ix_system_logs_level", "level"),
        Index("ix_system_logs_created", "created_at"),
    )

    level: Mapped[str] = mapped_column(String(20), nullable=False, default="INFO")
    logger: Mapped[str] = mapped_column(String(120), nullable=False, default="aitms")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str | None] = mapped_column(String(160))
    context_json: Mapped[dict | None] = mapped_column(JSON)


class AdministratorNote(IdMixin, TimestampMixin, Base):
    __tablename__ = "administrator_notes"

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AppSetting(IdMixin, TimestampMixin, Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    value: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(String(300))
