import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from app.main import app

print(f"Total routes registered: {len(app.routes)}")
print()

# List all routes
for route in app.routes:
    path = getattr(route, 'path', '?')
    methods = getattr(route, 'methods', set())
    tags = getattr(route, 'tags', None)
    print(f"  {methods} {path}")
    if tags:
        print(f"    tags: {tags}")
print()
