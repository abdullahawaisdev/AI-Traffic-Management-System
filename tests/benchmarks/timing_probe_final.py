import time
from pathlib import Path
from backend.app.ai import vehicle_detection as vd

p = Path(r'data/uploads/c76a364028c049f0b82ebe5cf57cbd04.mp4')
data = p.read_bytes()
print('loaded', len(data), flush=True)
t0 = time.perf_counter()
res = vd.analyse_video(data, p.name, confidence=None, scene_type='intersection', video_source='real', zones=None, calibration=None, speed_limit=80, seatbelt=False)
print('ok', round(time.perf_counter()-t0,2), 'frames', res.frames_processed, 'tracks', len(res.tracks or []), flush=True)

