"""Создаёт results.csv из демо-файла: python make_results.py [путь к CSV]"""
import sys
from pathlib import Path

from trace_lite.loader import load_csv
from trace_lite.scoring import analyze, results_csv

ROOT = Path(__file__).parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "transactions.csv"
data, warnings = load_csv(source.read_bytes())
analysis = analyze(data)
(ROOT / "results.csv").write_text(results_csv(analysis), encoding="utf-8")
print(*warnings, sep="\n", end="")
print(f"results.csv: {len(data)} операций, с риском 70+: {(analysis.transactions.risk_score >= 70).sum()}")
