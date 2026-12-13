"""«У меня несколько кредитов, куда гасить?» - расчет в коде, без ИИ.

Метод «лавина»: свободные деньги выгоднее всего вносить в кредит с самой высокой ставкой.
Экономия считается симуляцией аннуитетного графика: остаток, ставка, ежемесячный платеж.
"""
import re

from aiogram import Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message


class Multi(StatesGroup):
    loans = State()
    amount = State()


T = {
    "ru": {
        "button": "💳 У меня несколько кредитов - куда гасить?",
        "ask_loans": (
            "<b>Куда выгоднее внести деньги досрочно</b>\n\n"
            "Напишите каждый кредит с новой строки: <b>название / остаток долга / ставка % / платеж в месяц</b>.\n\n"
            "Например:\n<code>Kaspi / 450000 / 26 / 30000\nHalyk / 1200000 / 19 / 52000\nBCC / 300000 / 31 / 18000</code>\n\n"
            "Ставку лучше брать реальную (ГЭСВ) из договора или приложения банка. Остаток и платеж есть в приложении банка.\n"
            "Отменить: /cancel"
        ),
        "bad_line": "Не поняла строку: «{l}». Формат: название / остаток / ставка % / платеж. Попробуйте еще раз.",
        "need_two": "Нужно хотя бы 2 кредита, чтобы было из чего выбирать. Добавьте еще один.",
        "ask_amount": "Сколько вы можете внести досрочно сейчас? Напишите сумму в тенге, например <code>100000</code>.",
        "bad_amount": "Напишите сумму числом, например <code>100000</code>.",
        "no_cover": "⚠️ {n}: платеж {p} не покрывает проценты. Проверьте цифры.",
        "title": "💡 <b>Куда внести {x}</b>",
        "plan": "<b>План:</b>",
        "row": "• {n} (ставка {r}): внесите <b>{a}</b>{close}",
        "closed": " - кредит закрыт полностью",
        "total": "Итого вы сэкономите ~<b>{s}</b> процентов и закроете все кредиты на {m} мес. раньше, если после закрытия кредита направлять его платеж в следующий кредит с самой высокой ставкой.",
        "cmp": "Для сравнения: если внести эти деньги в {n} (ставка {r}), экономия была бы только ~{s}. Разница - <b>{d}</b>.",
        "why": "Почему так: каждый тенге, внесенный в кредит с самой высокой ставкой, экономит больше процентов (метод «лавина»).",
        "tips": [
            "В банке выбирайте «уменьшить срок», а не «уменьшить платеж» - так экономия больше.",
            "Банк не вправе брать штраф или комиссию за досрочное погашение (ст. 53 п. 7 Закона № 258-VIII).",
            "Закрыли кредит полностью и была страховка? Банк обязан за 3 рабочих дня сообщить о праве вернуть часть премии (ст. 57 п. 3).",
            "Сначала оставьте себе запас на 2-3 месяца платежей, а потом гасите досрочно.",
        ],
        "note": "Расчет примерный: по остатку, ставке и платежу, которые вы указали. Это не финансовая консультация.",
        "cancel": "Отменено. Можно отправить договор PDF-файлом или фото.",
    },
    "kk": {
        "button": "💳 Менде бірнеше кредит бар - қайсысын өтеу керек?",
        "ask_loans": (
            "<b>Ақшаны мерзімінен бұрын қай кредитке салған тиімді</b>\n\n"
            "Әр кредитті жаңа жолдан жазыңыз: <b>атауы / қарыз қалдығы / мөлшерлеме % / айлық төлем</b>.\n\n"
            "Мысалы:\n<code>Kaspi / 450000 / 26 / 30000\nHalyk / 1200000 / 19 / 52000</code>\n\n"
            "Мөлшерлемені шарттан немесе банк қосымшасынан нақты (СЖТМ) алған дұрыс.\n"
            "Болдырмау: /cancel"
        ),
        "bad_line": "Жолды түсінбедім: «{l}». Формат: атауы / қалдық / мөлшерлеме % / төлем. Қайта көріңіз.",
        "need_two": "Таңдау үшін кемінде 2 кредит керек. Тағы біреуін қосыңыз.",
        "ask_amount": "Қазір мерзімінен бұрын қанша сала аласыз? Соманы теңгемен жазыңыз, мысалы <code>100000</code>.",
        "bad_amount": "Соманы санмен жазыңыз, мысалы <code>100000</code>.",
        "no_cover": "⚠️ {n}: {p} төлем сыйақыны жаппайды. Сандарды тексеріңіз.",
        "title": "💡 <b>{x} қайда салу керек</b>",
        "plan": "<b>Жоспар:</b>",
        "row": "• {n} (мөлшерлеме {r}): <b>{a}</b> салыңыз{close}",
        "closed": " - кредит толық жабылады",
        "total": "Барлығы ~<b>{s}</b> сыйақы үнемдейсіз және барлық кредитті {m} ай ерте жабасыз, егер жабылған кредиттің төлемін келесі ең жоғары мөлшерлемелі кредитке бағыттасаңыз.",
        "cmp": "Салыстыру үшін: бұл ақшаны {n} кредитіне (мөлшерлеме {r}) салсаңыз, үнемдеу тек ~{s} болар еді. Айырмасы - <b>{d}</b>.",
        "why": "Себебі: ең жоғары мөлшерлемелі кредитке салынған әр теңге көбірек сыйақы үнемдейді («көшкін» әдісі).",
        "tips": [
            "Банкте «төлемді азайту» емес, «мерзімді қысқарту» тәсілін таңдаңыз - үнемдеу көбірек.",
            "Банк мерзімінен бұрын өтегені үшін айыппұл немесе комиссия алуға құқылы емес (258-VIII Заңның 53-бабы 7-тармағы).",
            "Кредитті толық жапқанда сақтандыру болса, банк 3 жұмыс күні ішінде сыйлықақының бір бөлігін қайтару құқығы туралы хабарлауға міндетті (57-бап 3-тармақ).",
            "Алдымен 2-3 айлық төлемге қор қалдырыңыз, содан кейін мерзімінен бұрын өтеңіз.",
        ],
        "note": "Есеп шамамен: сіз көрсеткен қалдық, мөлшерлеме және төлем бойынша. Бұл қаржылық кеңес емес.",
        "cancel": "Болдырылмады. Шартты PDF немесе фото түрінде жіберуге болады.",
    },
}


def lang_of(message_or_cb) -> str:
    code = (getattr(message_or_cb.from_user, "language_code", "") or "").lower()
    return "kk" if code.startswith("kk") else "ru"


def button(lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=T[lang]["button"], callback_data="multi")]])


def _money(x: float) -> str:
    return f"{int(round(x)):,}".replace(",", " ") + " ₸"


def _pct(x: float) -> str:
    return (f"{x:.1f}".rstrip("0").rstrip(".") + "%").replace(".", ",")


def _num(s: str) -> float | None:
    s = s.lower().replace("₸", "").replace("тг", "").replace("тенге", "").replace("%", "").strip()
    mult = 1
    if s.endswith("тыс") or s.endswith("k") or s.endswith("к"):
        mult = 1000
        s = re.sub(r"(тыс|k|к)$", "", s).strip()
    s = s.replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return float(s) * mult
    except ValueError:
        return None


def parse_loans(text: str):
    loans, bad = [], []
    for i, line in enumerate([l for l in text.splitlines() if l.strip()], 1):
        parts = [p.strip() for p in re.split(r"[/;|]", line)]
        if len(parts) == 3:
            parts = [f"Кредит {i}"] + parts
        if len(parts) != 4:
            bad.append(line)
            continue
        b, r, p = _num(parts[1]), _num(parts[2]), _num(parts[3])
        if not b or r is None or not p or b <= 0 or p <= 0 or r < 0 or r > 200:
            bad.append(line)
            continue
        loans.append({"name": parts[0] or f"Кредит {i}", "balance": b, "rate": r, "payment": p})
    return loans, bad


def payoff(balance: float, rate: float, payment: float, max_months: int = 600):
    """(месяцев до погашения, сумма процентов) или None, если платеж не покрывает проценты."""
    r = rate / 100 / 12
    if balance <= 0.5:
        return 0, 0.0
    if payment <= balance * r:
        return None
    bal, months, interest = balance, 0, 0.0
    while bal > 0.5 and months < max_months:
        months += 1
        i = bal * r
        interest += i
        bal = bal + i - payment
    return months, interest


def saving(loan: dict, extra: float):
    base = payoff(loan["balance"], loan["rate"], loan["payment"])
    new = payoff(loan["balance"] - extra, loan["rate"], loan["payment"])
    if base is None or new is None:
        return None
    return base[1] - new[1], base[0] - new[0]


def simulate(loans: list, lumps: dict, max_months: int = 600):
    """Все кредиты вместе. Когда кредит закрыт, его платеж идет в кредит с самой высокой ставкой.
    Возвращает (проценты всего, месяцев до полного закрытия) или None."""
    bal = {l["name"]: max(0.0, l["balance"] - lumps.get(l["name"], 0.0)) for l in loans}
    rate = {l["name"]: l["rate"] / 100 / 12 for l in loans}
    pay = {l["name"]: l["payment"] for l in loans}
    order = [l["name"] for l in sorted(loans, key=lambda l: l["rate"], reverse=True)]
    if any(bal[n] > 0 and pay[n] <= bal[n] * rate[n] for n in bal):
        return None
    interest, month = 0.0, 0
    while any(b > 0.5 for b in bal.values()) and month < max_months:
        month += 1
        budget = sum(pay.values())
        for n in order:
            if bal[n] > 0.5:
                i = bal[n] * rate[n]
                interest += i
                bal[n] += i
        for n in order:  # обязательные платежи
            if bal[n] > 0.5:
                x = min(pay[n], bal[n]); bal[n] -= x; budget -= x
        for n in order:  # освободившиеся платежи - в самую дорогую ставку
            if budget <= 0:
                break
            if bal[n] > 0.5:
                x = min(budget, bal[n]); bal[n] -= x; budget -= x
    return interest, month


def plan(loans: list, amount: float):
    """Лавина: деньги по очереди в кредиты с самой высокой ставкой."""
    left, lumps = amount, {}
    for loan in sorted(loans, key=lambda l: l["rate"], reverse=True):
        if left <= 0:
            break
        put = min(left, loan["balance"])
        lumps[loan["name"]] = put
        left -= put
    return lumps


def render(loans: list, amount: float, lang: str) -> str:
    t = T[lang]
    out = [t["title"].format(x=_money(amount)), ""]
    bad = [l for l in loans if payoff(l["balance"], l["rate"], l["payment"]) is None]
    if bad:
        return "\n".join(out + [t["no_cover"].format(n=l["name"], p=_money(l["payment"])) for l in bad])
    base = simulate(loans, {})
    lumps = plan(loans, amount)
    best = simulate(loans, lumps)
    out.append(t["plan"])
    for l in sorted(loans, key=lambda l: l["rate"], reverse=True):
        if l["name"] in lumps:
            closed = lumps[l["name"]] >= l["balance"] - 0.5
            out.append(t["row"].format(n=l["name"], r=_pct(l["rate"]), a=_money(lumps[l["name"]]),
                                       close=t["closed"] if closed else ""))
    out += ["", t["total"].format(s=_money(base[0] - best[0]), m=base[1] - best[1])]
    low = min(loans, key=lambda l: l["rate"])
    if low["name"] not in lumps:
        alt = simulate(loans, {low["name"]: min(amount, low["balance"])})
        d = alt[0] - best[0]
        if d > 1:
            out.append(t["cmp"].format(n=low["name"], r=_pct(low["rate"]), s=_money(base[0] - alt[0]), d=_money(d)))
    out += ["", t["why"], ""] + ["• " + x for x in t["tips"]] + ["", f"<i>{t['note']}</i>"]
    return "\n".join(out)


def register(dp: Dispatcher):
    async def begin(message: Message, state: FSMContext, lang: str):
        await state.set_state(Multi.loans)
        await state.update_data(lang=lang)
        await message.answer(T[lang]["ask_loans"])

    @dp.callback_query(F.data == "multi")
    async def on_button(cb: CallbackQuery, state: FSMContext):
        await cb.answer()
        await begin(cb.message, state, lang_of(cb))

    @dp.message(Command("kredity", "loans"))
    async def on_cmd(message: Message, state: FSMContext):
        await begin(message, state, lang_of(message))

    @dp.message(Command("cancel"))
    async def on_cancel(message: Message, state: FSMContext):
        lang = (await state.get_data()).get("lang", lang_of(message))
        await state.clear()
        await message.answer(T[lang]["cancel"])

    @dp.message(Multi.loans, F.text)
    async def on_loans(message: Message, state: FSMContext):
        lang = (await state.get_data()).get("lang", "ru")
        loans, bad = parse_loans(message.text)
        if bad:
            await message.answer(T[lang]["bad_line"].format(l=bad[0][:80]))
            return
        if len(loans) < 2:
            await message.answer(T[lang]["need_two"])
            return
        await state.update_data(loans=loans)
        await state.set_state(Multi.amount)
        await message.answer(T[lang]["ask_amount"])

    @dp.message(Multi.amount, F.text)
    async def on_amount(message: Message, state: FSMContext):
        data = await state.get_data()
        lang = data.get("lang", "ru")
        amount = _num(message.text)
        if not amount or amount <= 0:
            await message.answer(T[lang]["bad_amount"])
            return
        await state.clear()
        await message.answer(render(data["loans"], amount, lang))
