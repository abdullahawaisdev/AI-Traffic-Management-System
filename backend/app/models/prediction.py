"""Traffic prediction and recommendation models."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class TrafficPrediction(IdMixin, TimestampMixin, Base):
    __tablename__ = "traffic_predictions"
    __table_args__ = (
        Index("ix_predictions_model", "model_name"),
        Index("ix_predictions_created", "created_at"),
    )

    model_name: Mapped[str] = mapped_column(String(60), nullable=False, default="random_forest")
    target: Mapped[str] = mapped_column(String(60), nullable=False, default="vehicle_count")
    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    predicted_for: Mapped[datetime | None] = mapped_column(DateTime)
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    predicted_density: Mapped[str | None] = mapped_column(String(30))
    features_json: Mapped[dict | None] = mapped_column(JSON)
    metrics_json: Mapped[dict | None] = mapped_column(JSON)
    data_source: Mapped[str] = mapped_column(String(60), nullable=False, default="synthetic")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Recommendation(IdMixin, TimestampMixin, Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        Index("ix_recommendations_status", "status"),
        Index("ix_recommendations_priority", "priority"),
    )

    category: Mapped[str] = mapped_column(String(50), nullable=False, default="traffic")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="rule_engine")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_note: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
