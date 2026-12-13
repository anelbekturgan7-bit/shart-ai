"""Превращает JSON-разбор в сообщения Telegram (HTML) на русском или казахском."""
from html import escape

T = {
    "ru": {
        "title": "Разбор договора",
        "grade": "Оценка договора",
        "amount": "Сумма займа",
        "received": "На руки",
        "term": "Срок",
        "months": "мес.",
        "rate": "Ставка",
        "gesv": "ГЭСВ в договоре / по расчету",
        "monthly": "Ежемесячный платеж",
        "overpay": "Переплата",
        "fees": "Скрытые платежи",
        "penalties": "Штрафы (только при условии)",
        "flags": "Красные флаги",
        "violation": "нарушение закона",
        "unfavorable": "невыгодное условие",
        "clause": "п.",
        "actions": "Что делать",
        "none": "не найдено",
        "risk": {"high": "🔴", "medium": "🟠", "low": "🟡"},
        "grades": {"A": "нарушений и флагов нет", "B": "есть мелкие замечания", "C": "есть невыгодные условия",
                   "D": "одно нарушение закона", "F": "несколько нарушений закона"},
    },
    "kk": {
        "title": "Шартты талдау",
        "grade": "Шарттың бағасы",
        "amount": "Қарыз сомасы",
        "received": "Қолға",
        "term": "Мерзімі",
        "months": "ай",
        "rate": "Мөлшерлеме",
        "gesv": "СЖТМ шартта / есеп бойынша",
        "monthly": "Ай сайынғы төлем",
        "overpay": "Артық төлем",
        "fees": "Жасырын төлемдер",
        "penalties": "Айыппұлдар (тек белгілі бір жағдайда)",
        "flags": "Қызыл жалаушалар",
        "violation": "заң бұзушылық",
        "unfavorable": "тиімсіз талап",
        "clause": "тармақ",
        "actions": "Не істеу керек",
        "none": "табылмады",
        "risk": {"high": "🔴", "medium": "🟠", "low": "🟡"},
        "grades": {"A": "бұзушылықтар мен ескертулер жоқ", "B": "шағын ескертулер бар", "C": "тиімсіз талаптар бар",
                   "D": "бір заң бұзушылық", "F": "бірнеше заң бұзушылық"},
    },
}


def _money(x) -> str:
    if x is None:
        return "-"
    return f"{int(round(x)):,}".replace(",", " ") + " ₸"


def _cl(t: dict, clause) -> str:
    c = escape(str(clause or ""))
    return f"{c}-{t['clause']}" if t["clause"] == "тармақ" else f"{t['clause']} {c}"


def _pct(x) -> str:
    return "-" if x is None else f"{x}%".replace(".", ",")


def format_report(r: dict) -> list[str]:
    lang = "kk" if r.get("language") == "kk" else "ru"
    t = T[lang]
    s = r.get("summary", {})
    grade = r.get("grade", "?")

    head = [
        f"<b>📄 {t['title']}</b>",
        f"<b>{t['grade']}: {escape(grade)}</b> - {t['grades'].get(grade, '')}",
        "",
        f"{t['amount']}: {_money(s.get('amount'))}",
        f"{t['received']}: {_money(s.get('received'))}",
        f"{t['term']}: {s.get('term_months', '-')} {t['months']}",
        f"{t['rate']}: {_pct(s.get('rate'))}",
        f"{t['gesv']}: {_pct(s.get('gesv_declared'))} / {_pct(s.get('gesv_calculated'))}",
        f"{t['monthly']}: {_money(s.get('monthly_payment'))}",
        f"<b>{t['overpay']}: {_money(s.get('overpay'))}</b>",
    ]
    if s.get("overpay_formula"):
        head.append(f"<i>{escape(s['overpay_formula'])}</i>")

    body = ["", f"<b>💸 {t['fees']}</b>"]
    fees = r.get("hidden_fees") or []
    body += [f"• {escape(f['name'])} - {_money(f.get('amount'))} ({_cl(t, f.get('clause'))})" for f in fees] or [t["none"]]

    pens = r.get("penalties") or []
    if pens:
        body += ["", f"<b>⚠️ {t['penalties']}</b>"]
        body += [f"• {escape(p['name'])} ({_cl(t, p.get('clause'))})" for p in pens]

    body += ["", f"<b>🚩 {t['flags']}</b>"]
    flags = r.get("red_flags") or []
    if not flags:
        body.append(t["none"])
    for f in flags:
        kind = t["violation"] if f.get("violation") else t["unfavorable"]
        line = f"{t['risk'].get(f.get('risk'), '•')} <b>{_cl(t, f.get('clause'))}</b> - {kind}\n{escape(f.get('text', ''))}"
        if f.get("law_ref"):
            line += f"\n<i>{escape(f['law_ref'])}</i>"
        body += [line, ""]

    tail = [f"<b>✅ {t['actions']}</b>"] + [f"{i}. {escape(a)}" for i, a in enumerate(r.get("actions") or [], 1)]
    tail += ["", f"<i>{escape(r.get('disclaimer', ''))}</i>"]

    return _split("\n".join(head + body + tail))


def _split(text: str, limit: int = 4000) -> list[str]:
    """Telegram ограничивает сообщение 4096 символами: режем по абзацам."""
    parts, cur = [], ""
    for block in text.split("\n\n"):
        if len(cur) + len(block) + 2 > limit and cur:
            parts.append(cur)
            cur = block
        else:
            cur = f"{cur}\n\n{block}" if cur else block
    if cur:
        parts.append(cur)
    return parts
