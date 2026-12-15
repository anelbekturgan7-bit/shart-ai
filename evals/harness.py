"""Eval harness Shart AI: прогон договоров через модель бота + сравнение с порогами качества.

    python evals/harness.py --suite smoke     # 4 договора (RU/KZ, учебные и слепые) - на каждое изменение промпта
    python evals/harness.py --suite full      # все 16 - вручную перед релизом

Код выхода 1 = регрессия (метрика ниже порога в evals/baseline.json).
Если у бесплатной модели кончилась дневная квота - прогон помечается «пропущен», не падает.
Отчет пишется в консоль и в GitHub Job Summary, JSON-ответы - в --out.
"""
import argparse
import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))
sys.path.insert(0, str(ROOT / "evals"))
from analyzer import QuotaExhausted, analyze_text  # noqa: E402
from score import score_contract  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(message)s")


def load_contracts():
    out = {}
    for f in sorted((ROOT / "contracts").glob("*.md")) + sorted((ROOT / "holdout/contracts").glob("*.md")):
        text = f.read_text(encoding="utf-8")
        cid = text.split("№", 1)[1].split()[0].strip() if "№" in text else f.stem
        out[cid] = text
    return out


def load_labels():
    labels = {}
    for p in (ROOT / "labels.json", ROOT / "holdout/labels_holdout.json"):
        for c in json.loads(p.read_text(encoding="utf-8"))["contracts"]:
            labels[c["id"]] = c
    return labels


def ratio(a, b):
    return a / b if b else 1.0


async def run(suite: str, out_dir: Path):
    cfg = json.loads((ROOT / "evals/baseline.json").read_text(encoding="utf-8"))[suite]
    contracts, labels = load_contracts(), load_labels()
    ids = list(contracts) if cfg["contracts"] == "all" else cfg["contracts"]
    out_dir.mkdir(parents=True, exist_ok=True)
    results, failed, quota = [], [], False
    t0 = time.time()
    for cid in ids:
        try:
            res = await analyze_text(contracts[cid])
            (out_dir / f"{cid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            results.append(score_contract(labels[cid], res, details=True))
            print(f"ok   {cid}")
        except QuotaExhausted:
            quota = True
            print(f"skip {cid}: дневная квота модели исчерпана")
            break
        except Exception as e:
            failed.append(cid)
            print(f"FAIL {cid}: {e}")
    t = lambda k: sum(r[k] for r in results)
    m = {
        "completed": ratio(len(results), len(ids)),
        "recall": ratio(t("found"), t("labeled")),
        "violation_acc": ratio(t("violation_ok"), t("found")),
        "citation_acc": ratio(t("cit_ok"), t("cit_total")),
        "grade_match": ratio(sum(r["grade_match"] for r in results), len(results)),
        "overpay_ok": ratio(sum(r["overpay_ok"] for r in results), len(results)),
        "gesv_ok": ratio(sum(r["gesv_ok"] for r in results), len(results)),
    }
    checks = []
    for k, v in cfg["min"].items():
        checks.append((k, m[k], v, m[k] + 1e-9 >= v))
    status = "skipped" if quota and not results else ("pass" if all(c[3] for c in checks) else "fail")

    md = [f"## Shart AI eval harness: `{suite}` → **{status.upper()}**", "",
          f"Модель: `{os.environ.get('LLM_PROVIDER', 'auto')}`, промпт `{os.environ.get('PROMPT_VERSION', 'v3')}`, "
          f"договоров {len(results)}/{len(ids)}, {time.time() - t0:.0f} с", ""]
    if quota:
        md += ["> ⚠️ Дневная квота бесплатной модели исчерпана, прогон неполный. Повторите завтра.", ""]
    md += ["| Метрика | Значение | Порог | |", "|---|---|---|---|"]
    md += [f"| {k} | {v:.0%} | {mn:.0%} | {'✅' if ok else '❌'} |" for k, v, mn, ok in checks]
    md += ["", "| Договор | Найдено | Лишние | Ссылки | Оценка | Переплата | ГЭСВ |", "|---|---|---|---|---|---|---|"]
    for r in results:
        md.append(f"| {r['id']} | {r['found']}/{r['labeled']} | {r['extra']} | {r['cit_ok']}/{r['cit_total']} | "
                  f"{r['grade']} | {'✅' if r['overpay_ok'] else '❌'} | {'✅' if r['gesv_ok'] else '❌'} |")
    misses = [(r["id"], row) for r in results for row in r.get("rows", []) if row[0] in ("MISS", "CITE?")]
    if misses:
        md += ["", "<details><summary>Пропуски и спорные ссылки</summary>", ""]
        md += [f"- **{cid}** {row[0]} п. {row[1]}: {row[2]}" for cid, row in misses]
        md += ["", "</details>"]
    report = "\n".join(md)
    print("\n" + report)
    (out_dir / "REPORT.md").write_text(report, encoding="utf-8")
    (out_dir / "metrics.json").write_text(json.dumps({"suite": suite, "status": status, **m}, indent=2), encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report + "\n")
    return status


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="smoke", choices=["smoke", "full"])
    ap.add_argument("--out", default="harness_out")
    a = ap.parse_args()
    st = asyncio.run(run(a.suite, Path(a.out)))
    sys.exit(1 if st == "fail" else 0)
