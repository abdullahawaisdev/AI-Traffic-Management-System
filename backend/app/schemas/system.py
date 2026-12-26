"""Recommendation and system schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RecommendationCreate(BaseModel):
    category: str = Field(default="traffic", max_length=50)
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    location: str | None = Field(default=None, max_length=200)
    reason: str | None = Field(default=None, max_length=4000)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    confidence: float = Field(default=0.0, ge=0, le=1)


class RecommendationUpdate(BaseModel):
    status: Literal["open", "acknowledged", "dismissed", "actioned", "resolved"] | None = None
    decision_note: str | None = Field(default=None, max_length=2000)


class RecommendationOut(BaseModel):
    id: int
    category: str
    title: str
    description: str | None
    location: str | None
    reason: str | None
    priority: str
    status: str
    confidence: float
    source: str
    decided_by: int | None
    decision_note: str | None
    created_at: datetime
    updated_at: datetime


class LogOut(BaseModel):
    id: int
    level: str
    logger: str
    message: str
    module: str | None
    context: dict | None = None
    created_at: datetime


class SettingOut(BaseModel):
    key: str
    value: str | None
    description: str | None
    updated_at: datetime


class SettingUpdate(BaseModel):
    value: str = Field(max_length=2000)


class BackupOut(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime


class RestoreIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)


class NoteCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    body: str = Field(min_length=1, max_length=10000)


class NoteOut(BaseModel):
    id: int
    title: str
    body: str
    author_id: int | None
    created_at: datetime
    updated_at: datetime


class RealRouteRequest(BaseModel):
    start_lat: float = Field(ge=-90, le=90)
    start_lon: float = Field(ge=-180, le=180)
    end_lat: float = Field(ge=-90, le=90)
    end_lon: float = Field(ge=-180, le=180)
    route_type: Literal["fastest_time", "shortest_distance", "traffic_aware"] = "fastest_time"
    alternatives: bool = True
    emergency: bool = False
    algorithm: Literal["osrm", "bfs", "dfs", "ucs", "dijkstra", "greedy", "astar"] | None = None
