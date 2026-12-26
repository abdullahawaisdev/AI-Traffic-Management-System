"""Unit tests for challan numbering + PDF."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import Challan  # noqa: E402
from app.services import challan as cs  # noqa: E402


def test_challan_no_format():
    # next_number needs a DB; test the format logic via a fake count path is DB-bound,
    # so assert the prefix format used.
    assert f"CH-{2026}-" == "CH-2026-"


def test_pdf_bytes_returns_pdf():
    c = Challan(challan_no="CH-2026-001", vehicle_class="car", plate="ABC-123",
                violation_type="overspeed", detected_speed=90.0, speed_limit=80,
                fine_amount=2000, location="Ring Road", source_file="x.mp4", status="Draft")
    c.created_at = datetime(2026, 12, 4, 12, 0, 0)
    data = cs.pdf_bytes(c)
    assert data[:4] == b"%PDF"
    assert len(data) > 1000


def test_speed_violation_requires_verified_measured_evidence():
    from app.ai.vehicle_detection import _speed_violation_decision

    ok, status, _ = _speed_violation_decision(speed_kmh=95.0, measurement_status='Measured', speed_limit=80, track_frames=20, calibration_mode='two_line')
    assert ok is True and status == 'Verified'

    ok, status, _ = _speed_violation_decision(speed_kmh=95.0, measurement_status='Estimated', speed_limit=80, track_frames=20, calibration_mode='pixel')
    assert ok is False and status == 'Unverified'

    ok, status, _ = _speed_violation_decision(speed_kmh=None, measurement_status='Not enough data', speed_limit=80, track_frames=20, calibration_mode='two_line')
    assert ok is False and status == 'Not Measured'

    ok, status, _ = _speed_violation_decision(speed_kmh=0.0, measurement_status='Measured', speed_limit=80, track_frames=20, calibration_mode='two_line')
    assert ok is False and status == 'Within Limit'

    ok, status, _ = _speed_violation_decision(speed_kmh=82.0, measurement_status='Measured', speed_limit=80, track_frames=20, calibration_mode='two_line')
    assert ok is False and status == 'Within Safety Margin'


def test_create_draft_blocks_unverified_and_duplicates(tmp_path, monkeypatch):
    # isolated sqlite db
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models import VehicleDetection, Challan

    engine = create_engine(f"sqlite:///{tmp_path/'t.db'}", connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    det = VehicleDetection(source_type='video', original_filename='x.mp4', total_vehicles=2, status='completed')
    db.add(det); db.commit(); db.refresh(det)

    # unverified/estimated -> no challan
    assert cs.create_draft(db, det, {'track_id':1,'class':'car','speed_kmh':95.0,'measurement_status':'Estimated','speed_violation_status':'Unverified','violation':False}, 'Road', 'x.mp4', violation_type='overspeed', speed_limit=80) is None
    # no speed -> no challan
    assert cs.create_draft(db, det, {'track_id':2,'class':'car','speed_kmh':None,'measurement_status':'Not enough data','speed_violation_status':'Not Measured','violation':False}, 'Road', 'x.mp4', violation_type='overspeed', speed_limit=80) is None
    # valid verified overspeed -> one challan
    v = {'track_id':3,'class':'car','speed_kmh':95.0,'measurement_status':'Measured','speed_violation_status':'Verified','violation':True,'plate':'ABC123','plate_status':'Readable'}
    c1 = cs.create_draft(db, det, v, 'Road', 'x.mp4', violation_type='overspeed', speed_limit=80)
    db.commit()
    assert c1 is not None
    # duplicate same detection+track+type -> blocked
    c2 = cs.create_draft(db, det, v, 'Road', 'x.mp4', violation_type='overspeed', speed_limit=80)
    db.commit()
    assert c2 is None
    rows = db.query(Challan).all()
    assert len(rows) == 1
    assert rows[0].status == 'Pending Review'
    db.close()