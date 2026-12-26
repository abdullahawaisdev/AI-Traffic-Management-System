"""Algorithm run history model."""
from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class AlgorithmResult(IdMixin, TimestampMixin, Base):
    __tablename__ = "algorithm_results"
    __table_args__ = (
        Index("ix_algorithm_results_algorithm", "algorithm"),
        Index("ix_algorithm_results_map", "map_id"),
    )

    map_id: Mapped[int | None] = mapped_column(
        ForeignKey("custom_maps.id", ondelete="SET NULL")
    )
    algorithm: Mapped[str] = mapped_column(String(40), nullable=False)
    route_type: Mapped[str] = mapped_column(String(40), nullable=False, default="shortest_distance")
    start_node_key: Mapped[str] = mapped_column(String(40), nullable=False)
    end_node_key: Mapped[str] = mapped_column(String(40), nullable=False)
    path_json: Mapped[list | None] = mapped_column(JSON)
    path_labels: Mapped[list | None] = mapped_column(JSON)
    total_distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explored_nodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discovered_nodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_optimal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="success")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
