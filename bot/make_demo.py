"""Один раз разбирает пример договора и сохраняет ответ в bot/demo/report.json.
Кнопка «Пример разбора» показывает этот готовый ответ мгновенно и не тратит лимит модели."""
import asyncio
import json
from pathlib import Path

from analyzer import analyze, extract_loan
from formatter import format_report

DEMO = Path(__file__).resolve().parent / "demo"


async def main():
    report = await analyze((DEMO / "primer_dogovora.pdf").read_bytes(), "application/pdf")
    (DEMO / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for part in format_report(report):
        print(part)
        print("-" * 40)
    # Проверка сценария «Несколько кредитов»: распознавание параметров кредита из того же файла
    loan = await extract_loan((DEMO / "primer_dogovora.pdf").read_bytes(), "application/pdf")
    print("extract_loan:", json.dumps(loan, ensure_ascii=False))


asyncio.run(main())
