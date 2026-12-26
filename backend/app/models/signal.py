"""Traffic signal and phased-plan models."""
from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class TrafficSignal(IdMixin, TimestampMixin, Base):
    __tablename__ = "traffic_signals"
    __table_args__ = (
        Index("ix_traffic_signals_intersection", "intersection_id"),
        Index("ix_traffic_signals_name", "name"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    strategy: Mapped[str] = mapped_column(String(30), nullable=False, default="fixed")
    current_state: Mapped[str] = mapped_column(String(30), nullable=False, default="green")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cycle_length_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    yellow_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    all_red_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    min_green_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    max_green_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    notes: Mapped[str | None] = mapped_column(String(400))

    intersection: Mapped["Intersection"] = relationship(back_populates="signals")  # noqa: F821
    phases: Mapped[list["SignalPhase"]] = relationship(
        back_populates="signal", cascade="all, delete-orphan", order_by="SignalPhase.phase_order"
    )


class SignalPhase(IdMixin, TimestampMixin, Base):
    __tablename__ = "signal_phases"

    signal_id: Mapped[int] = mapped_column(
        ForeignKey("traffic_signals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    direction: Mapped[str] = mapped_column(String(40), nullable=False, default="North-South")
    green_duration: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    yellow_duration: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    all_red_duration: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    min_green: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    max_green: Mapped[int] = mapped_column(Integer, nullable=False, default=90)

    signal: Mapped[TrafficSignal] = relationship(back_populates="phases")


class SignalOptimizationResult(IdMixin, TimestampMixin, Base):
    __tablename__ = "signal_optimization_results"
    __table_args__ = (Index("ix_signal_opt_signal", "signal_id"),)

    signal_id: Mapped[int | None] = mapped_column(
        ForeignKey("traffic_signals.id", ondelete="SET NULL")
    )
    algorithm: Mapped[str] = mapped_column(String(40), nullable=False, default="genetic_algorithm")
    fitness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    generations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    baseline_metrics: Mapped[dict | None] = mapped_column(JSON)
    optimized_metrics: Mapped[dict | None] = mapped_column(JSON)
    green_plan: Mapped[list | None] = mapped_column(JSON)
    total_cycle_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    simulation_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
