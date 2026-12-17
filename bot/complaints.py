"""Прием жалоб на банк: текст или голос (Iris-ASR) -> n8n (классификация HF, резюме LLM, реестр Google Sheets,
уведомление о мошенничестве). Бот - приемная, n8n - бэк-офис.

Переменные: N8N_COMPLAINTS_URL (Production URL вебхука n8n), N8N_SECRET (общий секрет, заголовок X-Shart-Secret).
Без N8N_COMPLAINTS_URL жалоба все равно принимается и получает номер, но никуда не передается (демо-режим).
"""
import hashlib
import logging
import os
import time
from datetime import datetime, timedelta

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message

import classify
import multiloan
import voice


class Compl(StatesGroup):
    text = State()


T = {
    "ru": {
        "button": "📝 Пожаловаться на банк",
        "ask": ("<b>Жалоба на банк или МФО</b>\n\n"
                "Опишите проблему текстом или запишите голосовое на русском или казахском: что случилось, какой банк, когда.\n\n"
                "🔒 Не пишите ФИО, ИИН, номера карт и счетов, коды из SMS: для разбора они не нужны.\n"
                "Отменить: /cancel"),
        "short": "Опишите чуть подробнее, хотя бы одно-два предложения.",
        "wait": "⏳ Принимаю жалобу...",
        "heard": "🎙 Вы сказали: «{t}»",
        "asr_off": "🎙 Распознавание речи сейчас недоступно, напишите жалобу текстом.",
        "ok": "✅ <b>Жалоба принята</b>\nНомер: <code>{id}</code>",
        "cat": "Категория: <b>{c}</b>",
        "sum": "Кратко: {s}",
        "fraud": ("⚠️ Похоже на мошенничество. Если с карты списали деньги, <b>сразу позвоните в свой банк</b> по номеру "
                  "на обороте карты и заблокируйте ее, затем подайте заявление в полицию (102)."),
        "next": ("Это демо-проект: жалоба попала в учебный реестр, банк ее не получает.\n"
                 "Официально: напишите в банк, он обязан ответить в течение 15 рабочих дней. Если ответа нет или он "
                 "не устроил, можно обратиться в АРРФР."),
    },
    "kk": {
        "button": "📝 Банкке шағым",
        "ask": ("<b>Банкке немесе МҚҰ-ға шағым</b>\n\n"
                "Мәселені мәтінмен жазыңыз немесе қазақ не орыс тілінде дауыстық хабарлама жіберіңіз: не болды, қай банк, қашан.\n\n"
                "🔒 Аты-жөніңізді, ЖСН, карта мен шот нөмірлерін, SMS кодтарын жазбаңыз.\n"
                "Болдырмау: /cancel"),
        "short": "Сәл толығырақ жазыңызшы, кемінде бір-екі сөйлем.",
        "wait": "⏳ Шағымды қабылдап жатырмын...",
        "heard": "🎙 Сіз айттыңыз: «{t}»",
        "asr_off": "🎙 Сөйлеуді тану қазір қолжетімсіз, шағымды мәтінмен жазыңыз.",
        "ok": "✅ <b>Шағым қабылданды</b>\nНөмірі: <code>{id}</code>",
        "cat": "Санаты: <b>{c}</b>",
        "sum": "Қысқаша: {s}",
        "fraud": ("⚠️ Алаяқтыққа ұқсайды. Картадан ақша шешілсе, <b>бірден банкке</b> картаның артындағы нөмір бойынша "
                  "қоңырау шалып, оны бұғаттаңыз, содан кейін полицияға (102) өтініш беріңіз."),
        "next": ("Бұл демо-жоба: шағым оқу тізіліміне түсті, банк оны алмайды.\n"
                 "Ресми түрде: банкке жазыңыз, ол 15 жұмыс күні ішінде жауап беруге міндетті. Жауап болмаса, ҚНРДА-ға жүгінуге болады."),
    },
}

CATS_KK = {"кредит": "кредит", "карта": "карта", "мошенничество": "алаяқтық", "коллекторы": "коллекторлар",
           "депозит": "депозит", "страховка": "сақтандыру", "другое": "басқа"}


def button(lang: str):
    return [InlineKeyboardButton(text=T[lang]["button"], callback_data="compl")]


def _ticket() -> str:
    n = int(time.time() * 10) % 36 ** 5
    s = ""
    for _ in range(5):
        n, r = divmod(n, 36)
        s = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[r] + s
    return "SH-" + s


def _anon(uid: int) -> str:
    salt = os.environ.get("TELEGRAM_BOT_TOKEN", "")[-12:]
    return hashlib.sha256(f"{salt}:c:{uid}".encode()).hexdigest()[:12]


async def send_to_n8n(payload: dict):
    url = os.environ.get("N8N_COMPLAINTS_URL", "").strip()
    if not url:
        logging.info("N8N_COMPLAINTS_URL не задан: жалоба %s не передана (демо-режим)", payload["id"])
        return None
    headers = {"X-Shart-Secret": os.environ.get("N8N_SECRET", "")}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as s:
            async with s.post(url, json=payload, headers=headers) as r:
                if r.status >= 300:
                    logging.warning("n8n ответил %s для %s", r.status, payload["id"])
                    return None
                try:
                    return await r.json(content_type=None)
                except Exception:
                    return None
    except Exception:
        logging.exception("n8n недоступен, жалоба %s", payload["id"])
        return None


def register(dp: Dispatcher):
    async def begin(message: Message, state: FSMContext, lang: str):
        await state.set_state(Compl.text)
        await state.update_data(lang=lang)
        await message.answer(T[lang]["ask"])

    @dp.callback_query(F.data == "compl")
    async def on_button(cb: CallbackQuery, state: FSMContext):
        await cb.answer()
        await begin(cb.message, state, multiloan.lang_of(cb))

    @dp.message(Command("complaint", "zhaloba", "shagym"))
    async def on_cmd(message: Message, state: FSMContext):
        await begin(message, state, multiloan.lang_of(message))

    @dp.message(Compl.text, F.text | F.voice | F.audio)
    async def on_text(message: Message, state: FSMContext, bot: Bot):
        lang = (await state.get_data()).get("lang", "ru")
        source = "text"
        if message.text:
            if message.text.startswith("/"):
                await state.clear()
                await message.answer("Отменено." if lang == "ru" else "Болдырылмады.")
                return
            text = message.text.strip()
        else:
            if voice.state() != "ready":
                await message.answer(T[lang]["asr_off"])
                return
            media = message.voice or message.audio
            buf = await bot.download(media.file_id)
            text = await voice.transcribe(buf.read())
            source = "voice"
            spoken = voice.detect_lang(text)
            if spoken:
                lang = spoken
            await message.answer(T[lang]["heard"].format(t=text[:500].replace("<", "‹").replace(">", "›")))
        spoken = voice.detect_lang(text)
        if spoken:
            lang = spoken
            multiloan.LANG_PREF[message.from_user.id] = spoken
        t = T[lang]
        if len(text) < 15:
            await message.answer(t["short"])
            return
        await state.clear()
        wait = await message.answer(t["wait"])
        ticket = _ticket()
        now = datetime.utcnow() + timedelta(hours=5)
        payload = {"id": ticket, "date": now.strftime("%Y-%m-%d %H:%M"), "lang": lang, "source": source,
                   "text": text[:4000], "user": _anon(message.from_user.id), "chat_id": message.chat.id}
        import asyncio
        cls = await asyncio.get_running_loop().run_in_executor(None, classify.classify, text)
        if cls:
            payload.update(hf_category=cls["category"], hf_score=cls["score"], hf_scores=cls["scores"])
        res = await send_to_n8n(payload) or {}
        if not res.get("category") and cls and cls["score"] >= 0.4:
            res["category"] = cls["category"]
        try:
            await wait.delete()
        except Exception:
            pass
        lines = [t["ok"].format(id=ticket)]
        cat = (res.get("category") or "").strip().lower()
        if cat:
            lines.append(t["cat"].format(c=CATS_KK.get(cat, cat) if lang == "kk" else cat))
        if res.get("summary"):
            lines.append(t["sum"].format(s=str(res["summary"])[:400].replace("<", "‹").replace(">", "›")))
        fraud = cat == "мошенничество" or (not cat and voice.is_fraud(text))
        if fraud:
            lines += ["", t["fraud"]]
        lines += ["", t["next"]]
        await message.answer("\n".join(lines))
