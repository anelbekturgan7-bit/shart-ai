"""Shart AI eval scorer.

Сравнивает ответы модели (JSON) с эталонной разметкой labels.json.

Использование:
    python evals/score.py evals/run_003/            # папка с файлами TEST-00N.json
    python evals/score.py evals/run_003/ --details  # с разбором по флагам
    python evals/score.py holdout/run_001/ --labels=holdout/labels_holdout.json

Метрики:
    recall        - доля размеченных флагов, найденных моделью (сопоставление по пунктам договора)
    extra_flags   - флаги модели, которых нет в разметке (кандидаты в ложные срабатывания или в дополнение разметки)
    violation_acc - доля найденных флагов, где модель верно определила «нарушение / не нарушение»
    citation_acc  - доля нарушений, где модель указала ту же норму, что и разметка
    grade_match   - совпадение итоговой оценки A-F
    overpay_ok    - переплата в пределах 1% от эталона
    gesv_ok       - пересчитанная ГЭСВ в пределах 1 п.п. от эталона
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def clauses(text):
    """Номера пунктов из строки: '2.1, 7.1' -> {'2.1', '7.1'}; 'Приложение 2' -> {'прил2'}."""
    text = (text or "").lower()
    found = set(re.findall(r"\d+\.\d+", text))
    if "прил" in text:
        found.add("прил")
    return found


def norms(text):
    """Нормы из law_ref: {'ст53п7', 'пр44п14', ...}."""
    text = (text or "").lower().replace(" ", " ")
    out = set()
    for art, pts in re.findall(r"ст\.?\s*(\d+)\s*(?:п\.?\s*([\d,\s\-и]+))?", text):
        for p in re.findall(r"\d+", pts or "") or [""]:
            out.add(f"ст{art}п{p}")
    # казахские ссылки: «53-бап 6-тармақ», «53-бабы 6-тармағы»
    for art, p in re.findall(r"(\d+)-ба[пб]\S*\s*(\d+)-тармақ", text):
        out.add(f"ст{art}п{p}")
    if "44" in text and "правил" in text:
        for p in re.findall(r"п\.?\s*([\d,\s]+)", text.split("44", 1)[1]):
            for n in re.findall(r"\d+", p):
                out.add(f"пр44п{n}")
    if "84" in text or "потолок" in text or "предельн" in text:
        out.add("пост84")
    return out


def match(label_flag, model_flags, used):
    lc = clauses(label_flag["clause"])
    # сначала ищем еще не использованный флаг модели, затем допускаем повтор:
    # один флаг модели может закрывать два связанных флага разметки (например, 2.1 и 7.1)
    for allow_reuse in (False, True):
        for i, mf in enumerate(model_flags):
            if i in used and not allow_reuse:
                continue
            if lc & clauses(mf.get("clause")):
                return i
    return None


def score_contract(label, out, details=False):
    lflags, mflags = label["red_flags"], out.get("red_flags", [])
    used, rows = set(), []
    found = viol_ok = cit_total = cit_ok = 0
    for lf in lflags:
        i = match(lf, mflags, used)
        if i is None:
            rows.append(("MISS", lf["clause"], lf["text"][:70]))
            continue
        used.add(i)
        found += 1
        mf = mflags[i]
        if bool(mf.get("violation")) == bool(lf["violation"]):
            viol_ok += 1
        if lf["violation"]:
            cit_total += 1
            if norms(lf.get("law_ref")) & norms(mf.get("law_ref")):
                cit_ok += 1
                rows.append(("OK", lf["clause"], mf.get("law_ref")))
            else:
                rows.append(("CITE?", lf["clause"], f"модель: {mf.get('law_ref')} | эталон: {lf.get('law_ref')}"))
        else:
            rows.append(("OK", lf["clause"], lf["text"][:70]))
    extra = [mflags[i] for i in range(len(mflags)) if i not in used]
    for e in extra:
        rows.append(("EXTRA", e.get("clause"), e.get("text", "")[:70]))

    ls, ms = label["summary"], out.get("summary", {})
    overpay_ok = ms.get("overpay") is not None and abs(ms["overpay"] - ls["overpay"]) <= 0.01 * ls["overpay"]
    g = ms.get("gesv_calculated")
    gesv_ok = g is not None and abs(g - ls["gesv_actual"]) <= 1.0
    res = {
        "id": label["id"],
        "labeled": len(lflags),
        "found": found,
        "extra": len(extra),
        "violation_ok": viol_ok,
        "cit_ok": cit_ok,
        "cit_total": cit_total,
        "grade": f"{out.get('grade')}/{label['grade']}",
        "grade_match": out.get("grade") == label["grade"],
        "overpay_ok": overpay_ok,
        "gesv_ok": gesv_ok,
    }
    if details:
        res["rows"] = rows
    return res


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    run_dir = Path(sys.argv[1])
    details = "--details" in sys.argv
    lab_arg = [a for a in sys.argv if a.startswith("--labels=")]
    lab_path = Path(lab_arg[0].split("=", 1)[1]) if lab_arg else ROOT / "labels.json"
    labels = {c["id"]: c for c in json.load(open(lab_path, encoding="utf-8"))["contracts"]}
    results = []
    for f in sorted(list(run_dir.glob("TEST-*.json")) + list(run_dir.glob("H-*.json"))):
        out = json.load(open(f, encoding="utf-8"))
        cid = out.get("contract_id") or f.stem
        if cid not in labels:
            print(f"skip {f.name}: нет разметки для {cid}")
            continue
        results.append(score_contract(labels[cid], out, details))

    print(f"{'Договор':<9} {'Recall':<12} {'Лишние':<7} {'Наруш.':<10} {'Ссылки':<12} {'Оценка':<7} {'Перепл.':<8} ГЭСВ")
    for r in results:
        print(f"{r['id']:<9} {pct(r['found'], r['labeled']):<12} {r['extra']:<7} {pct(r['violation_ok'], r['found']):<10} "
              f"{pct(r['cit_ok'], r['cit_total']):<12} {r['grade']:<7} {'да' if r['overpay_ok'] else 'нет':<8} {'да' if r['gesv_ok'] else 'нет'}")
        for row in r.get("rows", []):
            print("    ", *row)
    t = lambda k: sum(r[k] for r in results)
    print("\nИТОГО")
    print("recall        ", pct(t("found"), t("labeled")))
    print("extra_flags   ", t("extra"))
    print("violation_acc ", pct(t("violation_ok"), t("found")))
    print("citation_acc  ", pct(t("cit_ok"), t("cit_total")))
    print("grade_match   ", pct(sum(r["grade_match"] for r in results), len(results)))
    print("overpay_ok    ", pct(sum(r["overpay_ok"] for r in results), len(results)))
    print("gesv_ok       ", pct(sum(r["gesv_ok"] for r in results), len(results)))


if __name__ == "__main__":
    main()
