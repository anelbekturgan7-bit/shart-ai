import re
"""Превращает JSON-разбор в сообщения Telegram (HTML) на русском или казахском."""
from html import escape

T = {
    "ru": {
        "title": "Разбор договора",
        "grade": "Оценка договора",
        "amount": "Сумма займа",
        "received": "Вы получите на руки",
        "term": "Срок",
        "months": "мес.",
        "rate": "Ставка",
        "gesv": "Реальная стоимость кредита (ГЭСВ)",
        "per_year": "в год",
        "gesv_low": "в договоре указано {d} - это меньше реальной",
        "summary": "Вы вернете банку на {o} больше, чем получите.",
        "sum_ok": "Договор выглядит честным ✅",
        "sum_fix": "Есть пункты, которые стоит обсудить с банком до подписания: {n}. Это обычная ситуация - банк может их поправить.",
        "monthly": "Ежемесячный платеж",
        "overpay": "Переплата",
        "fees": "Дополнительные платежи",
        "penalties": "Штрафы (только если платить не вовремя или досрочно)",
        "flags": "На что обратить внимание",
        "violation": "расходится с законом - попросите поправить",
        "unfavorable": "можно обсудить с банком",
        "clause": "п.",
        "actions": "Что можно сделать до подписания",
        "none": "нет",
        "risk": {"high": "🔸", "medium": "🔹", "low": "▫️"},
        "grades": {"A": "все в порядке", "B": "есть мелкие замечания", "C": "есть условия, которые можно обсудить",
                   "D": "один пункт стоит поправить", "F": "несколько пунктов стоит поправить"},
    },
    "kk": {
        "title": "Шартты талдау",
        "grade": "Шарттың бағасы",
        "amount": "Қарыз сомасы",
        "received": "Қолыңызға тиетін сома",
        "term": "Мерзімі",
        "months": "ай",
        "rate": "Мөлшерлеме",
        "gesv": "Кредиттің нақты құны (СЖТМ)",
        "per_year": "жылына",
        "gesv_low": "шартта {d} деп көрсетілген - бұл нақтыдан аз",
        "summary": "Банкке алған сомаңыздан {o} артық қайтарасыз.",
        "sum_ok": "Шарт адал көрінеді ✅",
        "sum_fix": "Қол қоймас бұрын банкпен талқылауға тұрарлық тармақтар: {n}. Бұл қалыпты жағдай - банк оларды түзете алады.",
        "monthly": "Ай сайынғы төлем",
        "overpay": "Артық төлем",
        "fees": "Қосымша төлемдер",
        "penalties": "Айыппұлдар (тек төлемді кешіктірсеңіз немесе мерзімінен бұрын өтесеңіз)",
        "flags": "Назар аударыңыз",
        "violation": "заңмен сәйкес емес - түзетуді сұраңыз",
        "unfavorable": "банкпен талқылауға болады",
        "clause": "тармақ",
        "actions": "Қол қоймас бұрын не істеуге болады",
        "none": "жоқ",
        "risk": {"high": "🔸", "medium": "🔹", "low": "▫️"},
        "grades": {"A": "бәрі дұрыс", "B": "шағын ескертулер бар", "C": "талқылауға болатын талаптар бар",
                   "D": "бір тармақты түзеткен жөн", "F": "бірнеше тармақты түзеткен жөн"},
    },
}


def _money(x) -> str:
    if x is None:
        return "-"
    return f"{int(round(x)):,}".replace(",", " ") + " ₸"


def _cl(t: dict, clause) -> str:
    raw = str(clause or "").strip()
    # модель иногда сама пишет «п. 5.1» или «5.1-тармақ» - убираем, чтобы не было «п. п. 5.1»
    raw = re.sub(r"^(пп?\.|пункты?|пункт)\s*", "", raw, flags=re.I)
    raw = re.sub(r"\s*-?\s*тармақ(тар)?(ы)?$", "", raw, flags=re.I)
    raw = re.sub(r"\((и|және)\s+(п\.\s*)?", r"(\1 ", raw)
    c = escape(raw)
    return f"{c}-{t['clause']}" if t["clause"] == "тармақ" else f"{t['clause']} {c}"


def _pct(x) -> str:
    return "-" if x is None else f"{x}%".replace(".", ",")


def format_report(r: dict) -> list[str]:
    lang = "kk" if r.get("language") == "kk" else "ru"
    t = T[lang]
    s = r.get("summary", {})
    grade = r.get("grade", "?")

    flags_n = len(r.get("red_flags") or [])
    gesv = s.get("gesv_calculated") or s.get("gesv_declared")
    gesv_line = f"{t['gesv']}: <b>{_pct(gesv)}</b> {t['per_year']}"
    d = s.get("gesv_declared")
    if d is not None and gesv is not None and gesv - d > 1:
        gesv_line += f" ({t['gesv_low'].format(d=_pct(d))})"

    head = [
        f"<b>📄 {t['title']}</b>",
        "",
        f"<b>{t['sum_ok'] if not flags_n else t['sum_fix'].format(n=flags_n)}</b>",
        t['summary'].format(o=_money(s.get('overpay'))),
        f"{t['grade']}: {t['grades'].get(grade, '')}",
        "",
        f"{t['amount']}: {_money(s.get('amount'))}",
        f"{t['received']}: {_money(s.get('received'))}",
        f"{t['term']}: {s.get('term_months', '-')} {t['months']}",
        f"{t['monthly']}: {_money(s.get('monthly_payment'))}",
        gesv_line,
    ]

    body = ["", f"<b>💸 {t['fees']}</b>"]
    fees = r.get("hidden_fees") or []
    body += [f"• {escape(f['name'])} - {_money(f.get('amount'))} ({_cl(t, f.get('clause'))})" for f in fees] or [t["none"]]

    pens = r.get("penalties") or []
    if pens:
        body += ["", f"<b>📌 {t['penalties']}</b>"]
        body += [f"• {escape(p['name'])} ({_cl(t, p.get('clause'))})" for p in pens]

    body += ["", f"<b>🔍 {t['flags']}</b>"]
    flags = r.get("red_flags") or []
    if not flags:
        body.append(t["none"])
    for f in flags:
        kind = t["violation"] if f.get("violation") else t["unfavorable"]
        line = f"{t['risk'].get(f.get('risk'), '•')} <b>{_cl(t, f.get('clause'))}</b> - {kind}\n{escape(f.get('text', ''))}"
        if f.get("law_ref"):
            line += f"\n<i>{escape(f['law_ref'])}</i>"
        body += [line, ""]

    if not flags:
        body.append("")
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
