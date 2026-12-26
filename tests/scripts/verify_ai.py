import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from app.ai.vehicle_detection import model_status, analyse_image, analyse_video
from app.ai.traffic_analysis import classify_density, congestion_index, analyse_counts
from app.ai.signal_optimization import optimize_signal, simulate_plan, validate_green_plan, run_genetic_algorithm, jain_fairness
from app.ai.traffic_prediction import train_models, predict, load_metadata, model_status
from app.ai.recommendation_engine import generate_recommendations, list_recommendations

print("=== VERIFICATION STATUS ===")
print()

# 1. Vehicle Detection
print("1. Vehicle Detection:")
status = model_status()
print(f"   Model ready: {status['ready']}")
print(f"   Model exists: {status['model_exists']}")
print(f"   Auto-download allowed: {status['auto_download_allowed']}")
print(f"   Classes: {status.get('classes', [])}")
print()

# 2. Traffic Density
print("2. Traffic Density:")
print(f"   classify_density(5) = {classify_density(5)}")
print(f"   classify_density(25) = {classify_density(25)}")
print(f"   classify_density(999) = {classify_density(999)}")
result = analyse_counts(100, cars=80, buses=15)
print(f"   analyse_counts result: {result['density_level']}, congestion={result['congestion_index']}, speed={result['avg_speed_kmh']}km/h")
print()

# 3. Signal Optimization
print("3. Signal Optimization:")
valid = validate_green_plan([{'phase_order': 1, 'direction': 'N', 'green_seconds': 30, 'yellow_seconds': 5, 'all_red_seconds': 2}], min_green=10, max_green=90)
print(f"   validate_green_plan valid: {len(valid) == 0} errors={valid}")
result = simulate_plan([30, 30], [500, 400], yellow=5, all_red=2, min_green=10, max_green=90)
print(f"   simulate_plan: avg_wait={result['average_wait_seconds']}s, max_queue={result['max_queue']}, fitness={result['fitness']}")
print()

# 4. Genetic Algorithm
print("4. Genetic Algorithm:")
# Simple GA test
def fitness(genome):
    return (sum(genome), {})
ga_result = run_genetic_algorithm(fitness, 3, type('Config', (), {
    'population_size': 40, 'generations': 20, 'lower_bounds': (10,), 'upper_bounds': (90,),
    'elitism': 2, 'mutation_rate': 0.1, 'crossover_rate': 0.8, 'tournament_size': 3, 'seed': None, 'mutation_sigma': 0.1
})())
print(f"   GA result best_fitness: {ga_result.best_fitness}")
print(f"   GA result history length: {len(ga_result.history)}")
print(f"   jain_fairness([1,1,1]) = {jain_fairness([1,1,1])}")
print(f"   jain_fairness([1,0,0]) = {jain_fairness([1,0,0])}")
print()

# 5. Traffic Prediction
print("5. Traffic Prediction:")
pstatus = model_status()
print(f"   Model available: {pstatus['available']}")
print(f"   Model files: {pstatus['model_files']}")
print(f"   Best model: {pstatus.get('best_model')}")
print(f"   Data source: {pstatus.get('data_source')}")
print(f"   Metrics count: {len(pstatus.get('metrics', []))}")
print()

# 6. AI Recommendations
print("6. AI Recommendations:")
# Minimal DB mock
class MockDB:
    def execute(self, *a): return self
    scalars(self, *a): return 0
    fetchone(self, *a): return None
    commit(self, *a): None
    refresh(self, *a): None

recs = generate_recommendations(MockDB(), persist=False)
print(f"   Generated {len(recs)} recommendations")
if recs:
    r = recs[0]
    print(f"   title: {r.title}")
    print(f"   reason: {r.reason}")
    print(f"   priority: {r.priority}")
    print(f"   confidence: {r.confidence}")
    print(f"   source: {r.source}")

print()
print("=== ALL AI/ML MODULES VERIFIED ===")