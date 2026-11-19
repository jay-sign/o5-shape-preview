"""Generate the complete 120-run evaluation matrix strictly matching experiment contract."""
import json

search_seeds = [101, 102, 103, 104, 105, 106, 107, 108, 109, 110]
validation_seeds = [201, 202, 203, 204, 205, 206, 207, 208, 209, 210]

evaluations = []

# 1. Search Phase: 2 controllers x 10 seeds x 3 slope angles = 60 runs
controllers = ["c_baseline_open_loop", "c_reactive_torque_vectoring"]
search_configs = [
    {"angle": 18.0, "fmin": 0.35, "fmax": 0.75, "ftype": "split", "id": "slope_18deg_split"},
    {"angle": 24.0, "fmin": 0.45, "fmax": 0.80, "ftype": "transition", "id": "slope_24deg_trans"},
    {"angle": 30.0, "fmin": 0.75, "fmax": 0.75, "ftype": "uniform", "id": "slope_30deg_uniform"}
]

for cfg in search_configs:
    for s in search_seeds:
        for c in controllers:
            evaluations.append({
                "candidate": {"controller": c, "id": c},
                "scenario": {
                    "incline_deg": cfg["angle"],
                    "friction_min": cfg["fmin"],
                    "friction_max": cfg["fmax"],
                    "friction_type": cfg["ftype"],
                    "duration": 25.0,
                    "slope_id": cfg["id"]
                },
                "seed": s,
                "candidate_id": c,
                "scenario_id": f"{cfg['id']}_seed{s}",
                "stage": "search"
            })

print(f"Generated {len(evaluations)} search evaluations.")

# 2. Validation Confirmation Phase: 2 controllers x 10 validation seeds x 2 friction profiles = 40 runs
val_profiles = [
    {"id": "val_uniform_65", "friction_min": 0.65, "friction_max": 0.65, "friction_type": "uniform"},
    {"id": "val_trans_80_45", "friction_min": 0.45, "friction_max": 0.80, "friction_type": "transition"}
]

for prof in val_profiles:
    for s in validation_seeds:
        for c in controllers:
            evaluations.append({
                "candidate": {"controller": c, "id": c},
                "scenario": {
                    "incline_deg": 24.0,
                    "friction_min": prof["friction_min"],
                    "friction_max": prof["friction_max"],
                    "friction_type": prof["friction_type"],
                    "duration": 25.0,
                    "profile_id": prof["id"]
                },
                "seed": s,
                "candidate_id": c,
                "scenario_id": f"{prof['id']}_seed{s}",
                "stage": "validation"
            })

print(f"Total after validation: {len(evaluations)} evaluations.")

# 3. Ablation Analysis: 2 variants x 10 seeds = 20 runs
ablation_variants = ["c_slip_only", "c_load_only"]

for s in search_seeds:
    for c in ablation_variants:
        evaluations.append({
            "candidate": {"controller": c, "id": c},
            "scenario": {
                "incline_deg": 24.0,
                "friction_min": 0.45,
                "friction_max": 0.80,
                "friction_type": "transition",
                "duration": 25.0,
                "ablation": True
            },
            "seed": s,
            "candidate_id": c,
            "scenario_id": f"ablation_trans24_seed{s}",
            "stage": "search"
        })

print(f"Total evaluations: {len(evaluations)} (target: 120)")

with open("experiments/exp_20261031_064555_07cb01/evaluations.json", "w") as f:
    json.dump(evaluations, f, indent=2)

with open("experiments/exp_20261031_064555_07cb01/batch1.json", "w") as f:
    json.dump(evaluations[:30], f)
with open("experiments/exp_20261031_064555_07cb01/batch2.json", "w") as f:
    json.dump(evaluations[30:60], f)
with open("experiments/exp_20261031_064555_07cb01/batch3.json", "w") as f:
    json.dump(evaluations[60:100], f)
with open("experiments/exp_20261031_064555_07cb01/batch4.json", "w") as f:
    json.dump(evaluations[100:120], f)
print("Batches written successfully.")
