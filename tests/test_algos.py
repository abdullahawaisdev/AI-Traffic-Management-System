import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.algorithms.graph import Graph, GraphNode, GraphEdge
from app.algorithms.registry import run_search, compare_algorithms

# Build a simple test graph
nodes = [
    GraphNode(key='U01', name='University', x=150, y=120),
    GraphNode(key='H01', name='City Hospital', x=330, y=180),
    GraphNode(key='M01', name='Central Market', x=560, y=280),
    GraphNode(key='G01', name='Government Office', x=720, y=150),
    GraphNode(key='A01', name='Airport', x=1080, y=110),
    GraphNode(key='P01', name='Police Station', x=420, y=400),
    GraphNode(key='R01', name='Railway Station', x=640, y=450),
    GraphNode(key='B01', name='Bus Terminal', x=800, y=360),
    GraphNode(key='C01', name='City Center', x=600, y=330),
    GraphNode(key='J01', name='Oak Junction', x=250, y=300),
    GraphNode(key='J02', name='Cedar Junction', x=430, y=270),
    GraphNode(key='J03', name='Pine Junction', x=650, y=220),
    GraphNode(key='J04', name='Elm Junction', x=830, y=250),
    GraphNode(key='J05', name='Maple Junction', x=980, y=300),
    GraphNode(key='J06', name='River Junction', x=740, y=540),
    GraphNode(key='F01', name='Fire Station', x=340, y=540),
    GraphNode(key='D01', name='Residential Area', x=520, y=640),
    GraphNode(key='I01', name='Industrial Area', x=880, y=650),
]

edges = [
    GraphEdge(key='RD-01', source='U01', target='J01', name='University Avenue', distance_km=1.4, speed_limit_kmh=50, road_type='arterial', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-02', source='U01', target='J02', name='Campus Link Road', distance_km=2.08, speed_limit_kmh=40, road_type='collector', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-03', source='U01', target='J07', name='Hill Approach', distance_km=2.76, speed_limit_kmh=30, road_type='local', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-04', source='J01', target='J02', name='Oak-Cedar Link', distance_km=1.04, speed_limit_kmh=50, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-05', source='J01', target='H01', name='Hospital Road', distance_km=1.0, speed_limit_kmh=40, road_type='arterial', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-06', source='U01', target='J07', name='Hill Valley Road', distance_km=1.42, speed_limit_kmh=40, road_type='collector', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-07', source='J02', target='H01', name='Cedar Hospital Street', distance_km=0.88, speed_limit_kmh=30, road_type='local', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-08', source='J02', target='M01', name='Market Approach', distance_km=0.75, speed_limit_kmh=40, road_type='arterial', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-09', source='J02', target='J03', name='Cedar-Pine Boulevard', distance_km=1.27, speed_limit_kmh=60, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-10', source='J02', target='P01', name='Police Link Road', distance_km=0.96, speed_limit_kmh=40, road_type='collector', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-11', source='H01', target='P01', name='Hospital-Police Street', distance_km=1.71, speed_limit_kmh=30, road_type='local', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-12', source='M01', target='C01', name='Market Street', distance_km=0.4, speed_limit_kmh=30, road_type='local', traffic_condition='jammed', congestion_level='critical'),
    GraphEdge(key='RD-13', source='M01', target='P01', name='Market-Police Road', distance_km=1.17, speed_limit_kmh=40, road_type='collector', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-14', source='M01', target='J03', name='Pine Market Road', distance_km=0.65, speed_limit_kmh=50, road_type='arterial', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-15', source='M01', target='R01', name='Station Approach', distance_km=1.37, speed_limit_kmh=40, road_type='collector', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-16', source='C01', target='J03', name='City Centre North', distance_km=0.8, speed_limit_kmh=50, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-17', source='C01', target='R01', name='Station Road', distance_km=0.86, speed_limit_kmh=40, road_type='arterial', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-18', source='C01', target='P01', name='Civic Avenue', distance_km=1.19, speed_limit_kmh=50, road_type='arterial', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-19', source='J03', target='G01', name='Government Boulevard', distance_km=0.61, speed_limit_kmh=60, road_type='arterial', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-20', source='J03', target='J04', name='Pine-Elm Corridor', distance_km=1.02, speed_limit_kmh=60, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-21', source='G01', target='A01', name='Airport Expressway', distance_km=1.99, speed_limit_kmh=100, road_type='highway', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-22', source='G01', target='J04', name='Government Link', distance_km=0.96, speed_limit_kmh=50, road_type='collector', traffic_condition='light', congestion_level='low'),
    GraphEdge(key='RD-23', source='J04', target='A01', name='Elm Airport Road', distance_km=1.64, speed_limit_kmh=90, road_type='highway', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-24', source='J04', target='J05', name='Elm-Maple Avenue', distance_km=0.91, speed_limit_kmh=60, road_type='arterial', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-25', source='J04', target='B01', name='Bus Terminal Link', distance_km=0.78, speed_limit_kmh=50, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-26', source='J05', target='A01', name='Maple Airport Link', distance_km=1.39, speed_limit_kmh=80, road_type='highway', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-27', source='J05', target='S01', name='Maple Mall Road', distance_km=1.05, speed_limit_kmh=50, road_type='arterial', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-28', source='S01', target='B01', name='Mall-Bus Street', distance_km=1.03, speed_limit_kmh=40, road_type='collector', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-29', source='S01', target='I01', name='Industrial Access Road', distance_km=1.5, speed_limit_kmh=50, road_type='arterial', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-30', source='B01', target='R01', name='Terminal-Station Road', distance_km=1.12, speed_limit_kmh=50, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-31', source='B01', target='J06', name='River Terminal Road', distance_km=1.38, speed_limit_kmh=40, road_type='collector', traffic_condition='light', congestion_level='low'),
    GraphEdge(key='RD-32', source='R01', target='P01', name='Station-Police Street', distance_km=1.35, speed_limit_kmh=30, road_type='local', traffic_condition='heavy', congestion_level='high'),
    GraphEdge(key='RD-33', source='R01', target='J06', name='River Station Road', distance_km=0.84, speed_limit_kmh=50, road_type='arterial', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-34', source='J06', target='S01', name='Riverside Boulevard', distance_km=1.33, speed_limit_kmh=60, road_type='arterial', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-35', source='J06', target='I01', name='Industrial River Road', distance_km=1.11, speed_limit_kmh=60, road_type='arterial', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-36', source='J06', target='D01', name='Riverside Residential Link', distance_km=1.53, speed_limit_kmh=40, road_type='collector', traffic_condition='light', congestion_level='low'),
    GraphEdge(key='RD-37', source='P01', target='F01', name='Fire Station Road', distance_km=1.08, speed_limit_kmh=40, road_type='collector', traffic_condition='light', congestion_level='moderate'),
    GraphEdge(key='RD-38', source='F01', target='D01', name='Fire-Residential Street', distance_km=1.29, speed_limit_kmh=30, road_type='local', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-39', source='F01', target='J07', name='Hill Fire Road', distance_km=0.9, speed_limit_kmh=40, road_type='collector', traffic_condition='free', congestion_level='low'),
    GraphEdge(key='RD-40', source='D01', target='M01', name='Residential Market Road', distance_km=2.76, speed_limit_kmh=40, road_type='collector', traffic_condition='moderate', congestion_level='moderate'),
    GraphEdge(key='RD-41', source='D01', target='I01', name='Industrial Bypass', distance_km=2.05, speed_limit_kmh=70, road_type='highway', traffic_condition='light', congestion_level='low'),
    GraphEdge(key='RD-42', source='J07', target='H01', name='Hill Hospital Road', distance_km=2.52, speed_limit_kmh=40, road_type='collector', traffic_condition='heavy', congestion_level='high', status='blocked'),
]

graph = Graph(nodes, edges)

# Test all six algorithms
algorithms = ['bfs', 'dfs', 'ucs', 'dijkstra', 'greedy', 'astar']
start = 'U01'
goal = 'A01'

print('=== Testing Six Search Algorithms ===')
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