"""Прогон evals через ту же модель и тот же код, что у бота (Claude API).

Запуск: python evals/run_api_eval.py <папка_для_результатов>
Нужна переменная окружения ANTHROPIC_API_KEY.
Договоры из contracts/ и holdout/contracts/ отправляются как текст.
"""
import asyncio
import logging
logging.basicConfig(level=logging.INFO, format="%(message)s")
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))
from analyzer import analyze_text  # noqa: E402


async def main(out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted((ROOT / "contracts").glob("*.md")) + sorted((ROOT / "holdout" / "contracts").glob("*.md"))
    for f in files:
        text = f.read_text(encoding="utf-8")
        cid = text.split("№", 1)[1].split()[0].strip() if "№" in text else f.stem
        try:
            result = await analyze_text(text)
            result["contract_id"] = cid
            (out_dir / f"{cid}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"OK   {cid}: grade {result.get('grade')}, flags {len(result.get('red_flags', []))}")
        except Exception as e:  # продолжаем остальные договоры
            print(f"FAIL {cid}: {e}")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
