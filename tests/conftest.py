import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))
sys.path.insert(0, str(ROOT / "evals"))
os.environ.setdefault("STATS_FILE", "/tmp/shart_test_stats/stats.json")
