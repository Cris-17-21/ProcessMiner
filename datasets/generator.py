"""Reproducible 1,000-case synthetic procurement log."""
from __future__ import annotations
import argparse
import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 20261212
VARIANTS = [
    ("standard", 700, ["Registro", "Validación", "Aprobación", "Compra"], 8.0),
    ("rework", 250, ["Registro", "Validación", "Observación", "Corrección", "Validación", "Aprobación", "Compra"], 32.0),
    ("bypass", 50, ["Registro", "Aprobación", "Compra"], 5.0),
]

def generate_rows(seed: int = SEED) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    case_num = 0
    for variant, count, activities, target_hours in VARIANTS:
        for _ in range(count):
            case_num += 1
            # Positive, variable step durations, then scale to the per-variant target mean.
            steps = [rng.uniform(0.5, 3.0) for _ in range(len(activities) - 1)]
            scale = target_hours / sum(steps)
            steps = [step * scale for step in steps]
            start = base + timedelta(minutes=rng.randrange(0, 365 * 24 * 60))
            case_id = f"PUR-{case_num:04d}"
            stamp = start
            for idx, activity in enumerate(activities):
                if idx:
                    stamp += timedelta(hours=steps[idx - 1])
                rows.append({"case_id": case_id, "activity": activity, "timestamp": stamp.isoformat().replace("+00:00", "Z"),
                             "resource": ["Operaciones", "Logística", "Gerencia"][rng.randrange(3)], "variant": variant})
    return rows

def write_csv(path: str | Path, seed: int = SEED) -> None:
    rows = generate_rows(seed)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["case_id", "activity", "timestamp", "resource", "variant"])
        writer.writeheader()
        writer.writerows(rows)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="datasets/demo_purchases.csv")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    write_csv(args.output, args.seed)
    print(f"Wrote deterministic synthetic log: {args.output}")
