"""Traffic, detection and density schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DensityLevel = Literal["low", "moderate", "high", "critical"]


class DetectionOut(BaseModel):
    id: int
    source_type: str
    original_filename: str | None = None
    model_name: str
    total_vehicles: int
    car_count: int
    motorcycle_count: int
    bus_count: int
    truck_count: int
    other_count: int
    avg_confidence: float
    processing_ms: float
    frames_processed: int
    density_level: str | None = None
    media_url: str | None = None
    processed_url: str | None = None
    intersection_id: int | None = None
    status: str
    notes: str | None = None
    created_at: datetime
    detections: list[dict] = Field(default_factory=list)
    scene_type: str | None = None
    video_source: str | None = None
    reliability: str | None = None
    accuracy_json: dict | None = None
    result_json: dict | None = None


class DetectionUploadMeta(BaseModel):
    intersection_id: int | None = None
    road_name: str | None = Field(default=None, max_length=140)
    road_type: str = Field(default="arterial", max_length=40)
    save_traffic_record: bool = True
    confidence: float | None = Field(default=None, ge=0.05, le=0.95)


class AnalyzeIn(BaseModel):
    vehicle_count: int = Field(ge=0, le=100000)
    car_count: int = Field(default=0, ge=0)
    motorcycle_count: int = Field(default=0, ge=0)
    bus_count: int = Field(default=0, ge=0)
    truck_count: int = Field(default=0, ge=0)
    intersection_id: int | None = None
    road_name: str | None = Field(default=None, max_length=140)
    road_type: str = Field(default="arterial", max_length=40)
    recorded_at: datetime | None = None
    notes: str | None = None


class TrafficRecordOut(BaseModel):
    id: int
    intersection_id: int | None
    intersection_name: str | None = None
    road_name: str | None
    road_type: str = "arterial"
    source_type: str
    vehicle_count: int
    car_count: int
    motorcycle_count: int
    bus_count: int
    truck_count: int
    density_level: str
    congestion_index: float
    avg_speed_kmh: float | None
    avg_speed_source: str | None = None  # "density_estimate" only; never measured vehicle speed
    is_simulated: bool
    recorded_at: datetime
    notes: str | None = None


class DensityBucket(BaseModel):
    level: str
    count: int
    percentage: float


class DensityOut(BaseModel):
    total_records: int
    total_vehicles: int
    average_vehicles: float
    current_level: str
    thresholds: dict
    buckets: list[DensityBucket]
    by_intersection: list[dict]
    latest_record_at: datetime | None = None
    data_source_note: str
