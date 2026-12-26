import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.algorithms.registry import run_search, compare_algorithms
from app.services.maps import get_map_by_id, build_graph
from app.core.database import SessionLocal

db = SessionLocal()
try:
    custom_map = get_map_by_id(db, 1)  # default map
    graph, cm = build_graph(db, 1)
    
    print('=== Edge Case Tests ===')
    print()
    
    # Test 1: Same start and destination
    print('Test 1: Same start and destination (U01 -> U01)')
    result = run_search('dijkstra', graph, 'U01', 'U01', route_type='shortest_distance')
    print(f'  Result: {result["message"]}, path={result["path"]}')
    print()
    
    # Test 2: Invalid starting node
    print('Test 2: Invalid starting node')
    result = run_search('dijkstra', graph, 'INVALID', 'A01', route_type='shortest_distance')
    print(f'  Result: status={result["status"]}, message={result["message"]}')
    print()
    
    # Test 3: Invalid destination
    print('Test 3: Invalid destination')
    result = run_search('dijkstra', graph, 'U01', 'INVALID', route_type='shortest_distance')
    print(f'  Result: status={result["status"]}, message={result["message"]}')
    print()
    
    # Test 4: Disconnected graph test (use nodes that might be disconnected)
    # Check if University can reach Industrial Area
    print('Test 4: University to Industrial Area')
    result = run_search('astar', graph, 'U01', 'I01', route_type='shortest_distance')
    print(f'  Result: status={result["status"]}, distance={result["total_distance_km"]:.4f} km, path_len={len(result["path"])}')
    print()
    
    # Test 5: Traffic-aware routing
    print('Test 5: Traffic-aware routing (U01 -> A01)')
    result = run_search('dijkstra', graph, 'U01', 'A01', route_type='traffic_aware')
    print(f'  Result: status={result["status"]}, distance={result["total_distance_km"]:.4f} km, cost={result["total_cost"]:.4f}, optimal={result["is_optimal"]}')
    print()
    
    # Test 6: Fastest time routing
    print('Test 6: Fastest estimated time routing (U01 -> A01)')
    result = run_search('dijkstra', graph, 'U01', 'A01', route_type='fastest_time')
    print(f'  Result: status={result["status"]}, distance={result["total_distance_km"]:.4f} km, time={result["total_time_min"]:.2f} min, cost={result["total_cost"]:.4f}')
    print()
    
    # Test 7: Algorithm comparison
    print('Test 7: Full algorithm comparison (U01 -> A01, traffic_aware)')
    comparison = compare_algorithms(graph, 'U01', 'A01', route_type='traffic_aware')
    for row in comparison['rows']:
        print(f'  {row["algorithm"]:8s}: distance={row["total_distance_km"]:.4f} km, cost={row["total_cost"]:.4f}, '
              f'time={row["total_time_min"]:.2f} min, explored={row["explored_count"]}, '
              f'discovered={row["discovered_count"]}, optimal={row["is_optimal"]}')
    print(f'  Best cost: {comparison["best_cost"]}')
    print()
    
    # Test 8: Blocked roads (RD-42 is blocked in the default map)
    print('Test 8: Routing with blocked roads (Hill Hospital Road RD-42 is blocked)')
    # Build graph with blocked edge
    from app.algorithms.graph import Graph
    # We'll just check that the algorithm handles blocked edges
    result = run_search('dijkstra', graph, 'U01', 'A01', route_type='shortest_distance')
    print(f'  Normal routing: distance={result["total_distance_km"]:.4f} km, path exists={result["status"]=="success"}')
    
finally:
    db.close()