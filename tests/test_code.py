"""Детерминированные тесты: все, что считает код, а не модель. Бесплатно, запускаются на каждое изменение."""
import json
from pathlib import Path

import pytest

import early
import formatter
import insurance
import limits
import multiloan
import score
import voice

ROOT = Path(__file__).resolve().parent.parent


# ---------- Отчет: balloon (крупный последний платеж) ----------
def _mortgage(total, payment=376_148, n=180):
    return {"language": "ru", "summary": {"amount": 33_000_000, "received": 33_000_000, "total_paid": total,
            "overpay": total - 33_000_000, "term_months": n, "monthly_payment": payment, "rate": 12,
            "gesv_declared": 12.7, "gesv_calculated": 12.7, "loan_type": "mortgage"},
            "hidden_fees": [], "red_flags": [], "actions": [], "disclaimer": "d"}


def test_balloon_detected_and_computed_by_code():
    out = "\n".join(formatter.format_report(_mortgage(77_590_254)))
    assert "Крупный платеж в конце срока" in out
    assert "10 259 762" in out            # 77 590 254 - 376 148 x 179
    assert "Если вносить" not in out      # аннуитетная формула досрочки отключена


def test_no_balloon_for_regular_annuity():
    out = "\n".join(formatter.format_report(_mortgage(376_148 * 180)))
    assert "Крупный платеж" not in out and "Если вносить" in out


def test_demo_report_renders_without_balloon():
    rep = json.loads((ROOT / "bot/demo/report.json").read_text(encoding="utf-8"))
    out = "\n".join(formatter.format_report(rep))
    assert "916 036" in out and "Крупный платеж" not in out


# ---------- Досрочное погашение ----------
def test_early_repayment_saves_money_and_months():
    e = early.early_repayment({"amount": 2_000_000, "rate": 21, "term_months": 36})
    assert e["extra"] > 0 and e["months_saved"] >= 1 and e["saved_extra"] > 0
    assert e["saved_half"] > e["saved_extra"] * 0.5


def test_early_repayment_needs_inputs():
    assert early.early_repayment({"amount": 1_000_000}) is None


# ---------- Несколько кредитов ----------
LOANS = "Kaspi / 500000 / 34 / 40000\nHalyk / 900000 / 19 / 50000\nBCC / 700000 / 31 / 45000"


def test_parse_loans():
    loans, bad = multiloan.parse_loans(LOANS + "\nмусор")
    assert [l["name"] for l in loans] == ["Kaspi", "Halyk", "BCC"] and bad == ["мусор"]


def test_avalanche_pays_highest_rate_first():
    loans, _ = multiloan.parse_loans(LOANS)
    lumps = multiloan.plan(loans, 100_000)
    assert list(lumps) == ["Kaspi"] and lumps["Kaspi"] == 100_000


def test_avalanche_beats_lowest_rate():
    loans, _ = multiloan.parse_loans(LOANS)
    base = multiloan.simulate(loans, {})
    best = multiloan.simulate(loans, {"Kaspi": 100_000})
    worst = multiloan.simulate(loans, {"Halyk": 100_000})
    assert best[0] < worst[0] < base[0]


# ---------- Страховка ----------
def test_insurance_pro_rata():
    unused, money = insurance.refund(60_000, 24, 8)
    assert unused == 16 and money == pytest.approx(40_000)


# ---------- Язык и маршрут голосовых ----------
@pytest.mark.parametrize("text,lang,intent", [
    ("У меня несколько кредитов, куда гасить?", "ru", "multi"),
    ("Как вернуть страховку?", "ru", "ins"),
    ("Менде бірнеше несие бар, қайсысын бірінші өтеу керек?", "kk", "multi"),
    ("Сақтандыруды қалай қайтаруға болады?", "kk", "ins"),
    ("Покажи пример", "ru", "demo"),
    ("Привет", "ru", "other"),
    ("С карты списали деньги, хочу пожаловаться", "ru", "complaint"),
    ("Банкке шағым жазғым келеді", "kk", "complaint"),
])
def test_voice_lang_and_intent(text, lang, intent):
    assert voice.detect_lang(text) == lang and voice.intent(text) == intent


# ---------- Лимиты ----------
def test_daily_limit():
    uid = 999_000_111
    assert [limits.take(uid, "analyze") for _ in range(4)] == [True, True, True, False]
    limits.give_back(uid, "analyze")
    assert limits.take(uid, "analyze")


# ---------- Оценщик evals ----------
def test_score_parses_norms_and_clauses():
    assert score.clauses("п. 2.1, 7.1") == {"2.1", "7.1"}
    assert "ст53п7" in score.norms("ст. 53 п. 7 Закона")
    assert "ст53п6" in score.norms("53-бап 6-тармақ")


# ---------- Устойчивость к сломанному JSON модели (найдено harness, H-03, 15.12.2026) ----------
def test_broken_json_is_repaired():
    import analyzer
    out = analyzer._parse_json('```json\n{"summary": {"overpay": 1} "red_flags": [{"clause": "2.1"}], "grade": "C"}\n```')
    assert out["summary"]["overpay"] == 1 and out["red_flags"][0]["clause"] == "2.1"


def test_repair_rejects_answer_without_findings():
    import json as _j
    import analyzer
    with pytest.raises(_j.JSONDecodeError):
        analyzer._parse_json('{"summary": {"overpay": 1} "red_flags": ')


def test_complaint_ticket_format():
    import complaints
    t = complaints._ticket()
    assert t.startswith("SH-") and len(t) == 8
