import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from app.algorithms.registry import run_search, compare_algorithms
from app.services.maps import get_map_by_id, build_graph
from app.core.database import SessionLocal

db = SessionLocal()
try:
    graph, cm = build_graph(db, 1)
    
    print('=== Blocked Road Test ===')
    # Dijkstra from U01 to A01
    result = run_search('dijkstra', graph, 'U01', 'A01', route_type='shortest_distance')
    status = result['status']
    dist = result['total_distance_km']
    path_len = len(result['path'])
    print(f'Dijkstra U01->A01: status={status}, distance={dist:.4f}km, path_len={path_len}')
    
    # Traffic-aware routing
    result2 = run_search('dijkstra', graph, 'U01', 'A01', route_type='traffic_aware')
    status2 = result2['status']
    dist2 = result2['total_distance_km']
    cost2 = result2['total_cost']
    print(f'Traffic-aware U01->A01: status={status2}, distance={dist2:.4f}km, cost={cost2:.4f}')
    
    # Compare algorithms
    comparison = compare_algorithms(graph, 'U01', 'A01', route_type='shortest_distance')
    print(f'\n=== Algorithm Comparison ===')
    for row in comparison['rows']:
        alg = row['algorithm']
        d = row['total_distance_km']
        c = row['total_cost']
        e = row['explored_count']
        opt = row['is_optimal']
        print(f'  {alg:8s}: distance={d:.4f}km, cost={c:.4f}, explored={e}, optimal={opt}')
    print(f'Best cost: {comparison["best_cost"]}')
    
    # Fastest time
    result3 = run_search('dijkstra', graph, 'U01', 'A01', route_type='fastest_time')
    status3 = result3['status']
    dist3 = result3['total_distance_km']
    time3 = result3['total_time_min']
    print(f'\n=== Fastest Time Routing ===')
    print(f'Dijkstra fastest: status={status3}, distance={dist3:.4f}km, time={time3:.2f}min')
    
finally:
    db.close()
print('\n=== Map and routing verification complete ===')