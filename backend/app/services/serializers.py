"""Consistent JSON serialisers for ORM objects."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..models import (
    EmergencyEvent,
    EmergencyRoute,
    Incident,
    Intersection,
    Recommendation,
    SignalOptimizationResult,
    SignalPhase,
    SystemLog,
    TrafficPrediction,
    TrafficRecord,
    TrafficSignal,
    User,
    VehicleDetection,
)


def iso(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value and value.tzinfo is None else (value.isoformat() if value else None)


def user_payload(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role_name,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "last_login": user.last_login,
    }


def intersection_payload(intersection: Intersection) -> dict[str, Any]:
    return {
        "id": intersection.id,
        "name": intersection.name,
        "lat": intersection.lat,
        "lon": intersection.lon,
        "map_id": intersection.map_id,
        "node_key": intersection.node_key,
        "description": intersection.description,
        "created_at": intersection.created_at,
    }


def phase_payload(phase: SignalPhase) -> dict[str, Any]:
    return {
        "id": phase.id,
        "phase_order": phase.phase_order,
        "direction": phase.direction,
        "green_duration": phase.green_duration,
        "yellow_duration": phase.yellow_duration,
        "all_red_duration": phase.all_red_duration,
        "min_green": phase.min_green,
        "max_green": phase.max_green,
    }


def signal_payload(signal: TrafficSignal, latest_density: str | None = None) -> dict[str, Any]:
    return {
        "id": signal.id,
        "name": signal.name,
        "intersection_id": signal.intersection_id,
        "intersection_name": signal.intersection.name if signal.intersection else None,
        "strategy": signal.strategy,
        "current_state": signal.current_state,
        "is_active": signal.is_active,
        "cycle_length_seconds": signal.cycle_length_seconds,
        "yellow_seconds": signal.yellow_seconds,
        "all_red_seconds": signal.all_red_seconds,
        "min_green_seconds": signal.min_green_seconds,
        "max_green_seconds": signal.max_green_seconds,
        "notes": signal.notes,
        "phases": [phase_payload(phase) for phase in sorted(signal.phases, key=lambda p: p.phase_order)],
        "latest_density": latest_density,
        "created_at": signal.created_at,
    }


def optimization_payload(result: SignalOptimizationResult) -> dict[str, Any]:
    return {
        "id": result.id,
        "signal_id": result.signal_id,
        "algorithm": result.algorithm,
        "fitness": result.fitness,
        "generations": result.generations,
        "baseline": result.baseline_metrics,
        "optimized": result.optimized_metrics,
        "green_plan": result.green_plan,
        "total_cycle_seconds": result.total_cycle_seconds,
        "simulation_only": result.simulation_only,
        "created_at": result.created_at,
    }


def detection_payload(detection: VehicleDetection, include_detections: bool = True) -> dict[str, Any]:
    result = detection.result_json or {}
    detections = result.get("detections", []) if include_detections else []
    return {
        "id": detection.id,
        "source_type": detection.source_type,
        "original_filename": detection.original_filename,
        "model_name": detection.model_name,
        "total_vehicles": detection.total_vehicles,
        "car_count": detection.car_count,
        "motorcycle_count": detection.motorcycle_count,
        "bus_count": detection.bus_count,
        "truck_count": detection.truck_count,
        "other_count": detection.other_count,
        "avg_confidence": detection.avg_confidence,
        "processing_ms": detection.processing_ms,
        "frames_processed": detection.frames_processed,
        "density_level": detection.density_level,
        "media_url": detection.media_url,
        "processed_url": detection.processed_url,
        "intersection_id": detection.intersection_id,
        "status": detection.status,
        "notes": detection.notes,
        "created_at": detection.created_at,
        "detections": detections,
        "scene_type": detection.scene_type,
        "video_source": detection.video_source,
        "reliability": detection.reliability,
        "accuracy_json": detection.accuracy_json,
        "result_json": detection.result_json,
    }


def traffic_record_payload(record: TrafficRecord, intersection_name: str | None = None) -> dict[str, Any]:
    return {
        "id": record.id,
        "intersection_id": record.intersection_id,
        "intersection_name": intersection_name,
        "road_name": record.road_name,
        "road_type": record.road_type,
        "source_type": record.source_type,
        "vehicle_count": record.vehicle_count,
        "car_count": record.car_count,
        "motorcycle_count": record.motorcycle_count,
        "bus_count": record.bus_count,
        "truck_count": record.truck_count,
        "density_level": record.density_level,
        "congestion_index": record.congestion_index,
        "avg_speed_kmh": record.avg_speed_kmh,
        "avg_speed_source": "density_estimate" if record.avg_speed_kmh is not None else None,
        "is_simulated": record.is_simulated,
        "recorded_at": record.recorded_at,
        "notes": record.notes,
    }


def incident_payload(incident: Incident) -> dict[str, Any]:
    return {
        "id": incident.id,
        "incident_type": incident.incident_type,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity,
        "status": incident.status,
        "lat": incident.lat,
        "lon": incident.lon,
        "location_label": incident.location_label,
        "map_id": incident.map_id,
        "node_key": incident.node_key,
        "edge_key": incident.edge_key,
        "road_name": incident.road_name,
        "blocks_road": incident.blocks_road,
        "reported_by": incident.reported_by,
        "created_at": incident.created_at,
        "updated_at": incident.updated_at,
        "resolved_at": incident.resolved_at,
    }


def recommendation_payload(item: Recommendation) -> dict[str, Any]:
    return {
        "id": item.id,
        "category": item.category,
        "title": item.title,
        "description": item.description,
        "location": item.location,
        "reason": item.reason,
        "priority": item.priority,
        "status": item.status,
        "confidence": item.confidence,
        "source": item.source,
        "decided_by": item.decided_by,
        "decision_note": item.decision_note,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def emergency_route_payload(route: EmergencyRoute) -> dict[str, Any]:
    return {
        "id": route.id,
        "event_id": route.event_id,
        "algorithm": route.algorithm,
        "route_type": route.route_type,
        "path": route.path_json or [],
        "path_labels": route.path_labels or [],
        "distance_km": route.distance_km,
        "eta_minutes": route.eta_minutes,
        "cost": route.cost,
        "signal_priority": route.signal_priority or [],
        "status": route.status,
        "created_at": route.created_at,
    }


def emergency_event_payload(
    event: EmergencyEvent, latest_route: EmergencyRoute | None = None
) -> dict[str, Any]:
    return {
        "id": event.id,
        "vehicle_type": event.vehicle_type,
        "title": event.title,
        "start_node_key": event.start_node_key,
        "start_label": event.start_label,
        "destination_node_key": event.destination_node_key,
        "destination_label": event.destination_label,
        "map_id": event.map_id,
        "severity": event.severity,
        "status": event.status,
        "notes": event.notes,
        "created_at": event.created_at,
        "latest_route": emergency_route_payload(latest_route) if latest_route else None,
    }


def prediction_payload(prediction: TrafficPrediction) -> dict[str, Any]:
    return {
        "id": prediction.id,
        "model_name": prediction.model_name,
        "target": prediction.target,
        "intersection_id": prediction.intersection_id,
        "predicted_value": prediction.predicted_value,
        "predicted_density": prediction.predicted_density,
        "data_source": prediction.data_source,
        "created_at": prediction.created_at,
    }


def log_payload(log: SystemLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "level": log.level,
        "logger": log.logger,
        "message": log.message,
        "module": log.module,
        "context": log.context_json,
        "created_at": log.created_at,
    }
