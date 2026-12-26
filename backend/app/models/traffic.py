"""Vehicle detection, traffic records and emergency models."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from .base import IdMixin, TimestampMixin


class VehicleDetection(IdMixin, TimestampMixin, Base):
    __tablename__ = "vehicle_detections"

    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="image")
    original_filename: Mapped[str | None] = mapped_column(String(255))
    stored_path: Mapped[str | None] = mapped_column(String(500))
    processed_path: Mapped[str | None] = mapped_column(String(500))
    media_url: Mapped[str | None] = mapped_column(String(500))
    processed_url: Mapped[str | None] = mapped_column(String(500))
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="yolov8n.pt")
    total_vehicles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    car_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    motorcycle_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bus_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    truck_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    other_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    processing_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    frames_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    density_level: Mapped[str | None] = mapped_column(String(30))
    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    notes: Mapped[str | None] = mapped_column(Text)
    result_json: Mapped[dict | None] = mapped_column(JSON)
    scene_type: Mapped[str | None] = mapped_column(String(20))
    video_source: Mapped[str | None] = mapped_column(String(20))
    reliability: Mapped[str | None] = mapped_column(String(10))
    accuracy_json: Mapped[dict | None] = mapped_column(JSON)


class CameraPreset(IdMixin, TimestampMixin, Base):
    __tablename__ = "camera_presets"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    scene_type: Mapped[str] = mapped_column(String(20), nullable=False, default="intersection")
    video_source: Mapped[str] = mapped_column(String(20), nullable=False, default="real")
    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    road_name: Mapped[str | None] = mapped_column(String(140))
    road_type: Mapped[str] = mapped_column(String(40), nullable=False, default="arterial")
    zones_json: Mapped[list | None] = mapped_column(JSON)
    calibration_json: Mapped[dict | None] = mapped_column(JSON)
    speed_limit_kmh: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    notes: Mapped[str | None] = mapped_column(Text)


class SignalRecommendation(IdMixin, TimestampMixin, Base):
    __tablename__ = "signal_recommendations"

    detection_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicle_detections.id", ondelete="SET NULL")
    )
    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    scene_type: Mapped[str] = mapped_column(String(20), nullable=False, default="intersection")
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="one_at_a_time")
    cycle_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    y_sum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    oversaturated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    plan_json: Mapped[list | None] = mapped_column(JSON)
    notes: Mapped[str | None] = mapped_column(Text)


class ChallanSetting(IdMixin, TimestampMixin, Base):
    __tablename__ = "challan_settings"

    speed_limit_kmh: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    fines_json: Mapped[dict | None] = mapped_column(JSON)


class Challan(IdMixin, TimestampMixin, Base):
    __tablename__ = "challans"

    challan_no: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    detection_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicle_detections.id", ondelete="SET NULL")
    )
    track_id: Mapped[int | None] = mapped_column(Integer)
    vehicle_class: Mapped[str | None] = mapped_column(String(30))
    plate: Mapped[str | None] = mapped_column(String(20))
    vehicle_image: Mapped[str | None] = mapped_column(String(500))
    plate_image: Mapped[str | None] = mapped_column(String(500))
    evidence_image: Mapped[str | None] = mapped_column(String(500))
    violation_type: Mapped[str] = mapped_column(String(40), nullable=False, default="overspeed")
    detected_speed: Mapped[float | None] = mapped_column(Float)
    speed_limit: Mapped[int | None] = mapped_column(Integer)
    fine_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location: Mapped[str | None] = mapped_column(String(200))
    source_file: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Draft")
    issued_at: Mapped[datetime | None] = mapped_column(DateTime)


class TrafficRecord(IdMixin, TimestampMixin, Base):
    __tablename__ = "traffic_records"
    __table_args__ = (
        Index("ix_traffic_records_intersection", "intersection_id"),
    )

    intersection_id: Mapped[int | None] = mapped_column(
        ForeignKey("intersections.id", ondelete="SET NULL")
    )
    road_name: Mapped[str | None] = mapped_column(String(140))
    road_type: Mapped[str] = mapped_column(String(40), nullable=False, default="arterial")
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="detection")
    detection_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicle_detections.id", ondelete="SET NULL")
    )
    vehicle_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    car_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    motorcycle_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bus_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    truck_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    density_level: Mapped[str] = mapped_column(String(30), nullable=False, default="low")
    congestion_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_speed_kmh: Mapped[float | None] = mapped_column(Float)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class EmergencyEvent(IdMixin, TimestampMixin, Base):
    __tablename__ = "emergency_events"

    vehicle_type: Mapped[str] = mapped_column(String(40), nullable=False, default="ambulance")
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="Emergency response")
    start_node_key: Mapped[str | None] = mapped_column(String(40))
    start_label: Mapped[str] = mapped_column(String(160), nullable=False)
    destination_node_key: Mapped[str | None] = mapped_column(String(40))
    destination_label: Mapped[str] = mapped_column(String(160), nullable=False)
    map_id: Mapped[int | None] = mapped_column(ForeignKey("custom_maps.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(30), nullable=False, default="high")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    notes: Mapped[str | None] = mapped_column(Text)

    routes: Mapped[list["EmergencyRoute"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EmergencyRoute(IdMixin, TimestampMixin, Base):
    __tablename__ = "emergency_routes"

    event_id: Mapped[int] = mapped_column(
        ForeignKey("emergency_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    algorithm: Mapped[str] = mapped_column(String(40), nullable=False, default="astar")
    route_type: Mapped[str] = mapped_column(String(40), nullable=False, default="fastest_time")
    path_json: Mapped[list | None] = mapped_column(JSON)
    path_labels: Mapped[list | None] = mapped_column(JSON)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    eta_minutes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    signal_priority: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="planned")

    event: Mapped[EmergencyEvent] = relationship(back_populates="routes")
