"""ORM model registry. Importing this package registers every table."""
from .algorithm import AlgorithmResult
from .custom_map import CustomMap, MapEdge, MapNode
from .incident import Incident
from .prediction import Recommendation, TrafficPrediction
from .road import Intersection, Road
from .signal import SignalOptimizationResult, SignalPhase, TrafficSignal
from .system import AdministratorNote, AppSetting, SystemLog
from .traffic import EmergencyEvent, EmergencyRoute, TrafficRecord, VehicleDetection, CameraPreset, SignalRecommendation, Challan, ChallanSetting
from .user import Role, User

__all__ = [
    "AlgorithmResult",
    "AdministratorNote",
    "AppSetting",
    "CameraPreset",
    "Challan",
    "ChallanSetting",
    "SignalRecommendation",
    "CustomMap",
    "EmergencyEvent",
    "EmergencyRoute",
    "Incident",
    "Intersection",
    "MapEdge",
    "MapNode",
    "Recommendation",
    "Road",
    "Role",
    "SignalOptimizationResult",
    "SignalPhase",
    "SystemLog",
    "TrafficPrediction",
    "TrafficRecord",
    "TrafficSignal",
    "User",
    "VehicleDetection",
]
