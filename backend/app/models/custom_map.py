"""Custom graph map, node and edge (road) models."""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class CustomMap(IdMixin, TimestampMixin, Base):
    __tablename__ = "custom_maps"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    canvas_width: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    canvas_height: Mapped[int] = mapped_column(Integer, default=760, nullable=False)

    nodes: Mapped[list["MapNode"]] = relationship(
        back_populates="map", cascade="all, delete-orphan", passive_deletes=True
    )
    edges: Mapped[list["MapEdge"]] = relationship(
        back_populates="map", cascade="all, delete-orphan", passive_deletes=True
    )


class MapNode(IdMixin, TimestampMixin, Base):
    __tablename__ = "map_nodes"
    __table_args__ = (
        UniqueConstraint("map_id", "key", name="uq_map_nodes_map_key"),
        Index("ix_map_nodes_map_id", "map_id"),
    )

    map_id: Mapped[int] = mapped_column(
        ForeignKey("custom_maps.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    y: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    node_type: Mapped[str] = mapped_column(String(40), nullable=False, default="junction")

    map: Mapped[CustomMap] = relationship(back_populates="nodes")


class MapEdge(IdMixin, TimestampMixin, Base):
    __tablename__ = "map_edges"
    __table_args__ = (
        UniqueConstraint("map_id", "key", name="uq_map_edges_map_key"),
        Index("ix_map_edges_map_id", "map_id"),
        Index("ix_map_edges_source", "source_node_id"),
        Index("ix_map_edges_target", "target_node_id"),
    )

    map_id: Mapped[int] = mapped_column(
        ForeignKey("custom_maps.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str | None] = mapped_column(String(140))
    source_node_id: Mapped[int] = mapped_column(
        ForeignKey("map_nodes.id", ondelete="CASCADE"), nullable=False
    )
    target_node_id: Mapped[int] = mapped_column(
        ForeignKey("map_nodes.id", ondelete="CASCADE"), nullable=False
    )
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    speed_limit_kmh: Mapped[float] = mapped_column(Float, nullable=False, default=50)
    road_type: Mapped[str] = mapped_column(String(40), nullable=False, default="arterial")
    traffic_condition: Mapped[str] = mapped_column(String(30), nullable=False, default="free")
    congestion_level: Mapped[str] = mapped_column(String(30), nullable=False, default="low")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open")
    is_bidirectional: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    lanes: Mapped[int] = mapped_column(Integer, default=2, nullable=False)

    map: Mapped[CustomMap] = relationship(back_populates="edges")
    source_node: Mapped[MapNode] = relationship(foreign_keys=[source_node_id])
    target_node: Mapped[MapNode] = relationship(foreign_keys=[target_node_id])
