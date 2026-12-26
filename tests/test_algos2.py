import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.algorithms.registry import run_search, compare_algorithms
from app.services.maps import get_map_by_id, build_graph
from app.core.database import SessionLocal

# Use the default city map from the database
db = SessionLocal()
try:
    custom_map = get_map_by_id(db, 1)  # default map
    graph, cm = build_graph(db, 1)
    print(f'Loaded map: {cm.name} with {len(graph.nodes)} nodes and {len(graph.edges)} edges')
    
    # Test all six algorithms
    algorithms = ['bfs', 'dfs', 'ucs', 'dijkstra', 'greedy', 'astar']
    start = 'U01'
    goal = 'A01'
    
    print('\n=== Testing Six Search Algorithms ===')
    print(f'Start: {start}, Goal: {goal}')
    print()
    
    for algo in algorithms:
        result = run_search(algo, graph, start, goal, route_type='shortest_distance')
        print(f'{algo.upper():8s}: status={result["status"]:8s}, path_len={len(result["path"]):2d}, '
              f'distance={result["total_distance_km"]:.4f} km, cost={result["total_cost"]:.4f}, '
              f'explored={result["explored_count"]}, discovered={result["discovered_count"]}, '
              f'time={result["execution_ms"]:.1f}ms, optimal={result["is_optimal"]}')
    
    print()
    print('=== Algorithm Comparison ===')
    comparison = compare_algorithms(graph, start, goal, route_type='shortest_distance')
    for row in comparison['rows']:
        print(f'{row["algorithm"]:8s}: distance={row["total_distance_km"]:.4f} km, cost={row["total_cost"]:.4f}, '
              f'explored={row["explored_count"]}, discovered={row["discovered_count"]}, '
              f'time={row["execution_ms"]:.1f}ms, optimal={row["is_optimal"]}')
    print(f'Best cost: {comparison["best_cost"]}')
    print(f'Optimal algorithms: {comparison["optimal_algorithms"]}')
finally:
    db.close()