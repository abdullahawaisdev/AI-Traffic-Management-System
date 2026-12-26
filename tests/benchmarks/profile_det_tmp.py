import time
from pathlib import Path
from app.ai import vehicle_detection as vd

p = Path('../data/uploads/c76a364028c049f0b82ebe5cf57cbd04.mp4')
data = p.read_bytes()
print('loaded', len(data), flush=True)
t0 = time.time()
try:
    res = vd.analyse_video(data, p.name, confidence=None, scene_type='intersection', video_source='real', zones=None, calibration=None, speed_limit=80, seatbelt=False)
    print('ok', time.time()-t0, 'frames', res.frames_processed, 'tracks', len(res.tracks or []), flush=True)
except Exception as e:
    print('ERR', type(e).__name__, str(e)[:500], flush=True)
    import traceback
    traceback.print_exc()
