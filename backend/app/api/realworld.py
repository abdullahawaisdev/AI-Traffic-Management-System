"""Real-world OpenStreetMap / OSRM proxy endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..core.deps import get_current_user
from ..models import User
from ..schemas.system import RealRouteRequest
from ..services import realworld
from ..services.logging_service import log_info

router = APIRouter(prefix="/api/realworld", tags=["Real-World Map"])


@router.get("/config")
def config(_: User = Depends(get_current_user)) -> dict:
    return {
        "map_provider": "openstreetmap",
        "tile_url": "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors",
        "nominatim_url": settings.nominatim_url,
        "osrm_base_url": settings.osrm_base_url,
        "google_maps_key_configured": bool(settings.google_maps_api_key),
        "note": (
            "Real-world routing requires internet access and is proxied through this backend. "
            "The Local Graph Map works fully offline."
        ),
    }


@router.get("/status")
def status(_: User = Depends(get_current_user)) -> dict:
    result = realworld.provider_status()
    result["note"] = (
        "Provider checks make real network requests. OSRM/Nominatim are public demo services "
        "with no availability guarantee."
    )
    return result


@router.get("/geocode")
def geocode(
    q: str = Query(min_length=2, max_length=200),
    limit: int = Query(default=6, ge=1, le=10),
    _: User = Depends(get_current_user),
) -> dict:
    return {"query": q, "results": realworld.geocode(q, limit)}


@router.get("/reverse")
def reverse(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_user),
) -> dict:
    return realworld.reverse_geocode(lat, lon)


@router.post("/route")
def route(
    payload: RealRouteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    result = realworld.route_realworld(db, payload)
    log_info(
        "Real-world route calculated",
        route_type=payload.route_type,
        emergency=payload.emergency,
        routes=len(result.get("routes", [])),
        actor=user.username,
    )
    return result
