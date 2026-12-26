"""Physical road inventory used by the real-world / operations side."""
from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class Intersection(IdMixin, TimestampMixin, Base):
    __tablename__ = "intersections"
    __table_args__ = (Index("ix_intersections_map_id", "map_id"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    map_id: Mapped[int | None] = mapped_column(ForeignKey("custom_maps.id", ondelete="SET NULL"))
    node_key: Mapped[str | None] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)

    signals: Mapped[list["TrafficSignal"]] = relationship(back_populates="intersection")


class Road(IdMixin, TimestampMixin, Base):
    __tablename__ = "roads"
    __table_args__ = (
        Index("ix_roads_name", "name"),
        Index("ix_roads_intersection_a", "intersection_a_id"),
        Index("ix_roads_intersection_b", "intersection_b_id"),
    )

    name: Mapped[str] = mapped_column(String(140), nullable=False)
    road_type: Mapped[str] = mapped_column(String(40), nullable=False, default="arterial")
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    speed_limit_kmh: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    lanes: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open")
    intersection_a_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    intersection_b_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    map_edge_id: Mapped[int | None] = mapped_column(
        ForeignKey("map_edges.id", ondelete="SET NULL")
    )
