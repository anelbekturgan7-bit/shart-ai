import re
"""Превращает JSON-разбор в сообщения Telegram (HTML) на русском или казахском."""
from html import escape

from early import early_repayment

T = {
    "ru": {
        "title": "Разбор договора",
        "cost_h": "Сколько на самом деле стоит этот кредит",
        "balloon": "⚠️ <b>Крупный платеж в конце срока: около {b}</b>\n   Все месяцы, кроме последнего, вы платите {p}, а последний платеж намного больше. Так бывает, когда часть долга гасится одной суммой в конце. Сверьте с графиком погашения и заранее планируйте эту сумму.",
        "e_balloon": "Точную экономию при досрочном погашении здесь не считаю: из-за крупного платежа в конце обычная формула даст неверную цифру. Спросите в банке новый график после частичного погашения.",
        "k_over": "Переплата",
        "k_over_d": "вернете {tot} за {rec}",
        "k_rate": "Реальная ставка (ГЭСВ)",
        "k_rate_low": "в договоре указано {d} - занижено",
        "k_rate_ok": "совпадает с договором",
        "k_hidden": "Скрытые платежи",
        "k_hidden_d": "{n} на сумму {s}",
        "details": "Условия",
        "more": "Что еще важно знать",
        "early_h": "Как закрыть досрочно и сэкономить",
        "e_extra": "Если вносить сверх графика {x} в месяц, кредит закроется на {m} мес. раньше, а проценты уменьшатся примерно на {s}.",
        "e_half": "Если закрыть весь долг через {m} мес., сэкономите около {s} процентов.",
        "tips": [
            "Банк не вправе брать штраф или комиссию за досрочное погашение (ст. 53 п. 7 Закона № 258-VIII). Даже если такой пункт есть в договоре.",
            "При частичном погашении выбирайте «уменьшить срок», а не «уменьшить платеж» - так экономия на процентах больше.",
            "Проценты считаются только за фактические дни пользования деньгами (ст. 57 п. 2 пп. 5), поэтому чем раньше гасите, тем больше экономите.",
        ],
        "tip_ins": "Если была страховка: после полного погашения банк за 3 рабочих дня обязан сообщить о праве расторгнуть ее и вернуть часть премии (ст. 57 п. 3).",
        "e_note": "Расчет примерный, по ставке из договора.",
        "cmp": "Для сравнения: по закону ГЭСВ {kind} не может быть выше {cap}.",
        "cmp_ok": "Ваша ставка ниже этого предела.",
        "cmp_bad": "Ваша ставка выше предела - это нарушение закона.",
        "kinds": {"unsecured": "беззалогового займа", "secured": "займа с залогом", "mortgage": "ипотеки"},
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
        "sum_fix": "Пунктов, о которых важно знать до подписания: {n}.",
        "monthly": "Ежемесячный платеж",
        "overpay": "Переплата",
        "fees": "Из чего состоят скрытые платежи",
        "penalties": "Штрафы (только если платить не вовремя или досрочно)",
        "flags": "На что обратить внимание",
        "violation": "расходится с законом",
        "unfavorable": "важно знать",
        "clause": "п.",
        "actions": "Что можно сделать",
        "none": "нет",
        "risk": {"high": "🔸", "medium": "🔹", "low": "▫️"},
        "grades": {"A": "все в порядке", "B": "есть мелкие замечания", "C": "есть невыгодные условия",
                   "D": "один пункт расходится с законом", "F": "несколько пунктов расходятся с законом"},
    },
    "kk": {
        "title": "Шартты талдау",
        "cost_h": "Бұл кредит шын мәнінде қаншаға түседі",
        "balloon": "⚠️ <b>Мерзім соңында үлкен төлем: шамамен {b}</b>\n   Соңғысынан басқа айларда {p} төлейсіз, ал соңғы төлем әлдеқайда көп. Өтеу кестесімен салыстырып, бұл соманы алдын ала жоспарлаңыз.",
        "e_balloon": "Соңында үлкен төлем болғандықтан, мерзімінен бұрын өтеудің нақты үнемін мұнда есептемеймін. Ішінара өтегеннен кейін банктен жаңа кесте сұраңыз.",
        "k_over": "Артық төлем",
        "k_over_d": "{rec} алып, {tot} қайтарасыз",
        "k_rate": "Нақты мөлшерлеме (СЖТМ)",
        "k_rate_low": "шартта {d} деп көрсетілген - кемітілген",
        "k_rate_ok": "шартпен сәйкес",
        "k_hidden": "Жасырын төлемдер",
        "k_hidden_d": "{n}, сомасы {s}",
        "details": "Шарттары",
        "more": "Тағы білу маңызды",
        "early_h": "Мерзімінен бұрын жауып, қалай үнемдеуге болады",
        "e_extra": "Кестеден тыс ай сайын {x} салсаңыз, кредит {m} ай ерте жабылады, ал сыйақы шамамен {s} азаяды.",
        "e_half": "Бүкіл қарызды {m} айдан кейін жапсаңыз, сыйақыдан шамамен {s} үнемдейсіз.",
        "tips": [
            "Банк мерзімінен бұрын өтегені үшін айыппұл немесе комиссия алуға құқылы емес (258-VIII Заңның 53-бабы 7-тармағы). Шартта мұндай тармақ болса да.",
            "Қарыздың бір бөлігін өтегенде «төлемді азайту» емес, «мерзімді қысқарту» тәсілін таңдаңыз - сыйақыдан үнемдеу көбірек болады.",
            "Сыйақы ақшаны пайдаланған нақты күндер үшін ғана есептеледі (57-бап 2-тармақ 5-тармақша), сондықтан неғұрлым ерте өтесеңіз, соғұрлым көп үнемдейсіз.",
        ],
        "tip_ins": "Сақтандыру болса: толық өтегеннен кейін банк 3 жұмыс күні ішінде оны бұзу және сыйлықақының бір бөлігін қайтару құқығы туралы хабарлауға міндетті (57-бап 3-тармақ).",
        "e_note": "Есеп шамамен, шарттағы мөлшерлеме бойынша.",
        "cmp": "Салыстыру үшін: заң бойынша {kind} СЖТМ {cap} жоғары болмауы керек.",
        "cmp_ok": "Сіздің мөлшерлемеңіз бұл шектен төмен.",
        "cmp_bad": "Сіздің мөлшерлемеңіз шектен жоғары - бұл заң бұзушылық.",
        "kinds": {"unsecured": "кепілсіз қарыздың", "secured": "кепілдегі қарыздың", "mortgage": "ипотеканың"},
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
        "sum_fix": "Қол қоймас бұрын білу маңызды тармақтар: {n}.",
        "monthly": "Ай сайынғы төлем",
        "overpay": "Артық төлем",
        "fees": "Жасырын төлемдер неден тұрады",
        "penalties": "Айыппұлдар (тек төлемді кешіктірсеңіз немесе мерзімінен бұрын өтесеңіз)",
        "flags": "Назар аударыңыз",
        "violation": "заңмен сәйкес емес",
        "unfavorable": "білу маңызды",
        "clause": "тармақ",
        "actions": "Не істеуге болады",
        "none": "жоқ",
        "risk": {"high": "🔸", "medium": "🔹", "low": "▫️"},
        "grades": {"A": "бәрі дұрыс", "B": "шағын ескертулер бар", "C": "тиімсіз талаптар бар",
                   "D": "бір тармақ заңмен сәйкес емес", "F": "бірнеше тармақ заңмен сәйкес емес"},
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

    flags = r.get("red_flags") or []
    fees = r.get("hidden_fees") or []
    gesv = s.get("gesv_calculated") or s.get("gesv_declared")
    d = s.get("gesv_declared")
    rate_note = ""
    if d is not None and gesv is not None:
        rate_note = t["k_rate_low"].format(d=_pct(d)) if gesv - d > 1 else t["k_rate_ok"]
    rec = s.get("received")
    over = s.get("overpay")
    tot = (rec or 0) + (over or 0) if rec is not None and over is not None else None
    fee_sum = sum((x.get("amount") or 0) for x in fees)
    caps = {"unsecured": 46, "secured": 35, "mortgage": 20}  # пост. АРРФР № 84 / НБ РК № 51
    lt = s.get("loan_type")
    cmp_line = None
    if lt in caps and gesv is not None:
        cmp_line = "   " + t["cmp"].format(kind=t["kinds"][lt], cap=_pct(caps[lt])) + " " + (t["cmp_ok"] if gesv <= caps[lt] else t["cmp_bad"])

    # Крупный последний платеж (balloon): итого больше, чем платеж x срок. Считает код, не модель.
    balloon = None
    mp, n = s.get("monthly_payment"), s.get("term_months")
    if tot and mp and n and n > 1:
        last = tot - mp * (n - 1)
        if last > 3 * mp:
            balloon = last

    head = [
        f"<b>📄 {t['title']}</b>",
        "",
        f"<b>{t['cost_h']}</b>",
        "",
        f"💰 {t['k_over']}: <b>{_money(over)}</b>",
        (f"   {t['k_over_d'].format(tot=_money(tot), rec=_money(rec))}" if tot is not None else None),
        f"📈 {t['k_rate']}: <b>{_pct(gesv)}</b> {t['per_year']}",
        (f"   {rate_note}" if rate_note else None),
        cmp_line,
        (t["balloon"].format(b=_money(balloon), p=_money(mp)) if balloon else None),
        f"🔍 {t['k_hidden']}: <b>{t['k_hidden_d'].format(n=len(fees), s=_money(fee_sum)) if fees else t['none']}</b>",
        "",
        f"<b>{t['details']}</b>",
        f"{t['amount']}: {_money(s.get('amount'))}",
        f"{t['received']}: {_money(rec)}",
        f"{t['term']}: {s.get('term_months', '-')} {t['months']}",
        f"{t['monthly']}: {_money(s.get('monthly_payment'))}",
    ]
    head = [h for h in head if h is not None]

    body = []
    if fees:
        body += ["", f"<b>💸 {t['fees']}</b>"]
        body += [f"• {escape(f['name'])} - {_money(f.get('amount'))} ({_cl(t, f.get('clause'))})" for f in fees]

    pens = r.get("penalties") or []
    if pens:
        body += ["", f"<b>📌 {t['penalties']}</b>"]
        body += [f"• {escape(p['name'])} ({_cl(t, p.get('clause'))})" for p in pens]

    body += ["", f"<b>⚖️ {t['more']}</b>"]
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

    e = None if balloon else early_repayment(s)
    body += [f"<b>💡 {t['early_h']}</b>"]
    if e:
        if e["months_saved"] > 0:
            body.append("• " + t["e_extra"].format(x=_money(e["extra"]), m=e["months_saved"], s=_money(e["saved_extra"])))
        body.append("• " + t["e_half"].format(m=e["half_months"], s=_money(e["saved_half"])))
    if balloon:
        body.append("• " + t["e_balloon"])
    body += ["• " + x for x in t["tips"]]
    names = " ".join((x.get("name") or "").lower() for x in fees + (r.get("red_flags") or []))
    if "страх" in names or "сақтандыр" in names:
        body.append("• " + t["tip_ins"])
    if e:
        body.append(f"<i>{t['e_note']}</i>")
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
