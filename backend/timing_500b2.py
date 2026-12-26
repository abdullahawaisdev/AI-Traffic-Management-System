import sys
sys.path.insert(0, r'C:\Projects\AI-Traffic-Management-System\backend')
from app.ai import vehicle_detection as vd
from pathlib import Path
p = Path(r'C:\Projects\AI-Traffic-Management-System\data\uploads\c76a364028c049f0b82ebe5cf57cbd04.mp4')
data = p.read_bytes()
res = vd.analyse_video(data, p.name, max_frames=500)
print('DONE', res.frames_processed)

