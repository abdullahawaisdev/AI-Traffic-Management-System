"""Map, node and road schemas."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .common import ORMModel

NodeType = Literal[
    "junction", "university", "hospital", "market", "government", "airport",
    "police", "railway", "bus_terminal", "mall", "center", "fire_station",
    "residential", "industrial", "other",
]
RoadType = Literal["highway", "arterial", "collector", "local", "service"]
TrafficCondition = Literal["free", "light", "moderate", "heavy", "jammed"]
CongestionLevel = Literal["low", "moderate", "high", "critical"]
RoadStatus = Literal["open", "blocked", "under_construction", "restricted"]

_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


class NodeBase(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    x: float = Field(ge=0, le=20000)
    y: float = Field(ge=0, le=20000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    node_type: NodeType = "junction"

    @field_validator("key")
    @classmethod
    def key_format(cls, value: str) -> str:
        if not _KEY_RE.match(value):
            raise ValueError("Node key may contain letters, digits, underscore and hyphen")
        return value


class NodeIn(NodeBase):
    pass


class NodeOut(NodeBase, ORMModel):
    id: int


class EdgeBase(BaseModel):
    key: str | None = Field(default=None, max_length=40)
    name: str | None = Field(default=None, max_length=140)
    source_key: str = Field(min_length=1, max_length=40)
    target_key: str = Field(min_length=1, max_length=40)
    distance_km: float = Field(gt=0, le=1000)
    speed_limit_kmh: float = Field(gt=0, le=250)
    road_type: RoadType = "arterial"
    traffic_condition: TrafficCondition = "free"
    congestion_level: CongestionLevel = "low"
    status: RoadStatus = "open"
    is_bidirectional: bool = True
    lanes: int = Field(default=2, ge=1, le=12)

    @model_validator(mode="after")
    def endpoints_differ(self) -> "EdgeBase":
        if self.source_key == self.target_key:
            raise ValueError("A road cannot connect a node to itself")
        if self.is_bidirectional and self.road_type == "highway" and self.lanes < 2:
            raise ValueError("Highways require at least two lanes")
        return self


class EdgeIn(EdgeBase):
    pass


class EdgeOut(EdgeBase, ORMModel):
    id: int
    key: str
    source_key: str
    target_key: str


class MapCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    canvas_width: int = Field(default=1200, ge=400, le=4000)
    canvas_height: int = Field(default=760, ge=300, le=3000)
    is_default: bool = False


class MapUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    canvas_width: int | None = Field(default=None, ge=400, le=4000)
    canvas_height: int | None = Field(default=None, ge=300, le=3000)


class MapSummary(ORMModel):
    id: int
    name: str
    description: str | None = None
    is_default: bool
    canvas_width: int
    canvas_height: int
    node_count: int = 0
    edge_count: int = 0


class MapDetail(BaseModel):
    id: int
    name: str
    description: str | None = None
    is_default: bool
    canvas_width: int
    canvas_height: int
    nodes: list[NodeOut]
    edges: list[EdgeOut]
    stats: dict


class GraphPayload(BaseModel):
    """Full graph replacement used by the map builder save operation."""

    nodes: list[NodeIn] = Field(default_factory=list, max_length=500)
    edges: list[EdgeIn] = Field(default_factory=list, max_length=2000)

    @model_validator(mode="after")
    def validate_graph(self) -> "GraphPayload":
        keys = [n.key for n in self.nodes]
        if len(keys) != len(set(keys)):
            raise ValueError("Node keys must be unique")
        known = set(keys)
        for edge in self.edges:
            if edge.source_key not in known or edge.target_key not in known:
                raise ValueError(
                    f"Road {edge.key or '(new)'} references an unknown node "
                    f"({edge.source_key} -> {edge.target_key})"
                )
        return self


class MapExport(BaseModel):
    format: str = "aitms-map"
    version: int = 1
    name: str
    description: str | None = None
    canvas_width: int
    canvas_height: int
    nodes: list[NodeIn]
    edges: list[EdgeIn]


class MapImport(BaseModel):
    format: str = "aitms-map"
    version: int = 1
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    canvas_width: int = Field(default=1200, ge=400, le=4000)
    canvas_height: int = Field(default=760, ge=300, le=3000)
    nodes: list[NodeIn]
    edges: list[EdgeIn]

    @model_validator(mode="after")
    def validate_graph(self) -> "MapImport":
        keys = [n.key for n in self.nodes]
        if len(keys) != len(set(keys)):
            raise ValueError("Node keys must be unique")
        known = set(keys)
        for edge in self.edges:
            if edge.source_key not in known or edge.target_key not in known:
                raise ValueError(f"Road references unknown node: {edge.source_key} -> {edge.target_key}")
        return self


class MapValidationOut(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
    connected: bool = False
