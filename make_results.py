"""Считает оценки по файлу организаторов и пишет results.csv в корень репозитория."""
from pathlib import Path

from trace.loader import load_csv
from trace.scoring import results_table, score_all

ROOT = Path(__file__).parent

if __name__ == "__main__":
    loaded = load_csv((ROOT / "data" / "transactions.csv").read_bytes())
    operations, _ = score_all(loaded.data)
    results = results_table(operations)
    results.to_csv(ROOT / "results.csv", index=False)
    print(f"Операций: {len(results)}, с оценкой 70 и выше: {(results.risk_score >= 70).sum()}")
