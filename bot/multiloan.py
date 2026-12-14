"""«У меня несколько кредитов, куда гасить?» - расчет в коде, без ИИ.

Метод «лавина»: свободные деньги выгоднее всего вносить в кредит с самой высокой ставкой.
Экономия считается симуляцией аннуитетного графика: остаток, ставка, ежемесячный платеж.
"""
import datetime as dt
import logging
import re

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message


import asyncio
from collections import defaultdict

_locks: dict = defaultdict(asyncio.Lock)  # по чату: два файла подряд не должны затирать друг друга


class Multi(StatesGroup):
    loans = State()  # ждем файлы/фото договоров или строки вручную
    amount = State()


T = {
    "ru": {
        "button": "💳 Несколько кредитов: куда гасить",
        "ask_loans": (
            "<b>Куда выгоднее внести деньги досрочно</b>\n\n"
            "📄 Загрузите фото или PDF договоров по каждому кредиту - по одному. "
            "Подойдет и скриншот кредита из приложения банка: там видно остаток.\n\n"
            "Когда добавите все кредиты, нажмите «Готово».\n\n"
            "<i>Можно и написать вручную: название / остаток / ставка % / платеж.</i>"
        ),
        "reading": "⏳ Читаю, это займет несколько секунд...",
        "added": "✅ Добавила: <b>{n}</b> - остаток {b}{est}, ставка {r}, платеж {p}.\nКредитов: {k}. Пришлите следующий или нажмите «Готово».",
        "est": " (примерно, по графику)",
        "quota": "Бесплатный лимит распознавания на сегодня закончился. Напишите этот кредит вручную: название / остаток / ставка % / платеж.",
        "cant": "Не нашла в документе ставку или платеж. Напишите этот кредит вручную: название / остаток / ставка % / платеж.",
        "done": "✅ Готово",
        "wait_more": "Еще читаю файлов: {n}. Подождите немного - как только дочитаю, сразу перейдем к расчету.",
        "cancel_b": "Отменить",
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
        "button": "💳 Бірнеше кредит: қайсысын өтеу",
        "ask_loans": (
            "<b>Ақшаны мерзімінен бұрын қай кредитке салған тиімді</b>\n\n"
            "📄 Әр кредит бойынша шарттың фотосын немесе PDF-ін бір-бірден жүктеңіз. "
            "Банк қосымшасындағы кредит скриншоты да жарайды.\n\n"
            "Барлығын қосқан соң «Дайын» батырмасын басыңыз.\n\n"
            "<i>Қолмен де жазуға болады: атауы / қалдық / мөлшерлеме % / төлем.</i>"
        ),
        "reading": "⏳ Оқып жатырмын, бірнеше секунд...",
        "added": "✅ Қосылды: <b>{n}</b> - қалдық {b}{est}, мөлшерлеме {r}, төлем {p}.\nКредиттер: {k}. Келесісін жіберіңіз немесе «Дайын» басыңыз.",
        "est": " (шамамен, кесте бойынша)",
        "quota": "Бүгінгі тегін тану лимиті бітті. Бұл кредитті қолмен жазыңыз: атауы / қалдық / мөлшерлеме % / төлем.",
        "cant": "Құжаттан мөлшерлемені немесе төлемді таппадым. Бұл кредитті қолмен жазыңыз: атауы / қалдық / мөлшерлеме % / төлем.",
        "done": "✅ Дайын",
        "wait_more": "Әлі оқып жатырмын, файлдар: {n}. Аздап күтіңіз - оқып болған соң бірден есептеуге көшеміз.",
        "cancel_b": "Болдырмау",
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


LANG_PREF: dict = {}  # язык, на котором человек говорит или пишет (важнее настроек Telegram)


def lang_of(message_or_cb) -> str:
    u = message_or_cb.from_user
    if u and u.id in LANG_PREF:
        return LANG_PREF[u.id]
    code = (getattr(u, "language_code", "") or "").lower()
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
    rate = {l["name"]: l.get("nom", l["rate"]) / 100 / 12 for l in loans}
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
    bad = [l for l in loans if payoff(l["balance"], l.get("nom", l["rate"]), l["payment"]) is None]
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


def kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=T[lang]["done"], callback_data="multi_done"),
        InlineKeyboardButton(text=T[lang]["cancel_b"], callback_data="multi_cancel"),
    ]])


def loan_from_extract(x: dict, today: dt.date | None = None):
    """Параметры из договора/скриншота -> кредит. Остаток, если не показан, считается по графику."""
    rate = x.get("gesv") or x.get("rate")  # для сравнения кредитов - реальная ставка
    nom = x.get("rate") or rate              # для графика платежей - номинальная
    amount, term, pay = x.get("amount"), x.get("term_months"), x.get("monthly_payment")
    if not rate:
        return None
    r = nom / 100 / 12
    if not pay and amount and term:
        pay = amount * r / (1 - (1 + r) ** -term) if r else amount / term
    if not pay:
        return None
    bal, est = x.get("balance_now"), False
    if not bal and amount:
        k = 0
        try:
            start = dt.date.fromisoformat(x["start_date"]) if x.get("start_date") else None
            if start:
                today = today or dt.date.today()
                k = max(0, (today.year - start.year) * 12 + today.month - start.month)
        except ValueError:
            k = 0
        bal = amount
        for _ in range(k):
            bal = bal * (1 + r) - pay
            if bal <= 0:
                return None  # кредит уже должен быть погашен
        est = True
    if not bal or bal <= 0:
        return None
    return {"name": (x.get("name") or "Кредит").strip()[:40], "balance": float(bal), "rate": float(rate),
            "payment": float(pay), "estimated": est, "nom": float(nom)}


async def _add(message: Message, state: FSMContext, loan: dict, lang: str, pending_delta: int = 0):
    data = await state.get_data()
    loans = data.get("loans", [])
    names = {l["name"] for l in loans}
    if loan["name"] in names:
        loan["name"] = f"{loan['name']} {len(loans) + 1}"
    loans.append(loan)
    await state.update_data(loans=loans, pending=max(0, data.get("pending", 0) + pending_delta))
    t = T[lang]
    await message.answer(t["added"].format(n=loan["name"], b=_money(loan["balance"]), est=t["est"] if loan.get("estimated") else "",
                                           r=_pct(loan["rate"]), p=_money(loan["payment"]), k=len(loans)), reply_markup=kb(lang))


def register(dp: Dispatcher):
    async def begin(message: Message, state: FSMContext, lang: str):
        await state.set_state(Multi.loans)
        await state.update_data(lang=lang, loans=[])
        await message.answer(T[lang]["ask_loans"], reply_markup=kb(lang))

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

    @dp.callback_query(F.data == "multi_cancel")
    async def on_cancel_b(cb: CallbackQuery, state: FSMContext):
        lang = (await state.get_data()).get("lang", lang_of(cb))
        await state.clear()
        await cb.answer()
        await cb.message.answer(T[lang]["cancel"])

    @dp.callback_query(F.data == "multi_done")
    async def on_done(cb: CallbackQuery, state: FSMContext):
        data = await state.get_data()
        lang = data.get("lang", lang_of(cb))
        await cb.answer()
        if data.get("pending", 0) > 0:
            await state.update_data(auto_done=True)
            await cb.message.answer(T[lang]["wait_more"].format(n=data["pending"]))
            return
        await _finish(cb.message, state, lang)

    async def _finish(message: Message, state: FSMContext, lang: str):
        data = await state.get_data()
        if len(data.get("loans", [])) < 2:
            await state.update_data(auto_done=False)
            await message.answer(T[lang]["need_two"], reply_markup=kb(lang))
            return
        await state.set_state(Multi.amount)
        await message.answer(T[lang]["ask_amount"])

    async def _from_file(message: Message, bot: Bot, state: FSMContext, file_id: str, media_type: str):
        from analyzer import QuotaExhausted, extract_loan
        import limits
        key = message.chat.id
        async with _locks[key]:
            data = await state.get_data()
            lang = data.get("lang", "ru")
            await state.update_data(pending=data.get("pending", 0) + 1)
        wait = await message.answer(T[lang]["reading"])
        quota = False
        try:
            if not limits.take(message.from_user.id, "extract"):
                raise QuotaExhausted()
            buf = await bot.download(file_id)
            loan = loan_from_extract(await asyncio.wait_for(extract_loan(buf.read(), media_type), timeout=90))
        except QuotaExhausted:
            loan, quota = None, True
        except Exception:
            logging.exception("extract failed")
            loan = None
        finally:
            try:
                await wait.delete()
            except Exception:
                pass
        async with _locks[key]:
            if await state.get_state() != Multi.loans.state:
                return  # человек уже отменил
            if loan:
                await _add(message, state, loan, lang, pending_delta=-1)
            else:
                d = await state.get_data()
                await state.update_data(pending=max(0, d.get("pending", 0) - 1))
                await message.answer(T[lang]["quota" if quota else "cant"], reply_markup=kb(lang))
            d = await state.get_data()
            if d.get("auto_done") and d.get("pending", 0) == 0:
                await _finish(message, state, lang)

    @dp.message(Multi.loans, F.document)
    async def on_doc(message: Message, bot: Bot, state: FSMContext):
        mime = message.document.mime_type or ""
        if mime not in ("application/pdf", "image/jpeg", "image/png"):
            await message.answer("PDF / JPG / PNG")
            return
        await _from_file(message, bot, state, message.document.file_id, mime)

    @dp.message(Multi.loans, F.photo)
    async def on_photo(message: Message, bot: Bot, state: FSMContext):
        await _from_file(message, bot, state, message.photo[-1].file_id, "image/jpeg")

    @dp.message(Multi.loans, F.text)
    async def on_loans(message: Message, state: FSMContext):
        lang = (await state.get_data()).get("lang", "ru")
        loans, bad = parse_loans(message.text)
        if bad:
            await message.answer(T[lang]["bad_line"].format(l=bad[0][:80]), reply_markup=kb(lang))
            return
        for l in loans:
            await _add(message, state, l, lang)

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
