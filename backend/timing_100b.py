import time
from pathlib import Path
from app.ai import vehicle_detection as vd

p = Path('../data/uploads/c76a364028c049f0b82ebe5cf57cbd04.mp4')
data = p.read_bytes()
try:
    res = vd.analyse_video(data, p.name, max_frames=100)
    print('DONE', res.frames_processed)
except Exception as e:
    print('ERR', e)
