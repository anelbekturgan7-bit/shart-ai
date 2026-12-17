"""Shart AI Telegram-бот. Запуск: python bot/main.py (из корня репозитория)."""
import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, CallbackQuery, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from analyzer import AnalysisError, QuotaExhausted, analyze  # noqa: E402
from formatter import format_report  # noqa: E402
import classify  # noqa: E402
import complaints  # noqa: E402
import insurance  # noqa: E402
import limits  # noqa: E402
import stats  # noqa: E402
import voice  # noqa: E402
import multiloan  # noqa: E402

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

MAX_BYTES = 20 * 1024 * 1024  # Telegram отдает ботам файлы до 20 МБ
DEMO_DIR = Path(__file__).resolve().parent / "demo"
DEMO = {
    "ru": {"button": "📄 Пример разбора",
           "caption": "Пример договора (вымышленный банк и заемщик). Вот что я в нем нашла:",
           "after": "Это готовый пример. Отправьте свой договор PDF-файлом или фото, и я разберу его так же. "
                    "Можно переслать мне и этот файл, чтобы посмотреть, как идет разбор."},
    "kk": {"button": "📄 Талдау үлгісі",
           "caption": "Шарт үлгісі (банк пен қарыз алушы ойдан алынған). Онда мынаны таптым:",
           "after": "Бұл дайын үлгі. Өз шартыңызды PDF немесе фото түрінде жіберіңіз, мен оны дәл осылай талдаймын."},
}
LIMIT_TEXT = ("Сегодня вы уже разобрали несколько договоров: это бесплатный демо-проект, "
              "поэтому лимит 3 договора в день на человека. Попробуйте завтра или посмотрите «📄 Пример разбора».")


def menu(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=DEMO[lang]["button"], callback_data="demo")],
        [InlineKeyboardButton(text=multiloan.T[lang]["button"], callback_data="multi")],
        insurance.button(lang),
        complaints.button(lang),
    ])

START_TEXT = (
    "<b>Shart AI</b> помогает платить за кредиты меньше.\n\n"
    "📄 Отправьте договор займа PDF-файлом или фото: покажу переплату, реальную ставку, скрытые платежи "
    "и как сэкономить на досрочном погашении.\n"
    "💳 Несколько кредитов? Подскажу, куда выгоднее внести деньги.\n"
    "🛡 Закрыли кредит? Расскажу, как вернуть часть страховки.\n\n"
    "📝 Проблема с банком? Примем жалобу текстом или голосом.\n"
    "🎙 Можно отправить голосовое на казахском или русском: пойму и отвечу на том же языке.\n\n"
    "🔒 Перед отправкой закройте ФИО, ИИН, адрес и номера счетов: для разбора они не нужны.\n\n"
    "<b>Shart AI</b> кредитке аз төлеуге көмектеседі: шартты PDF немесе фото түрінде жіберіңіз, бірнеше кредит болса - қайсысын бірінші өтеу керегін, ал кредит жабылса - сақтандыруды қалай қайтаруды айтамын.\n"
    "🎙 Дауыстық хабарламаны қазақ немесе орыс тілінде жіберуге болады: сол тілде жауап беремін.\n\n"
    "<i>Это не юридическая консультация. / Бұл заңгерлік кеңес емес.</i>"
)


@dp.message(CommandStart())
@dp.message(Command("help"))
async def start(message: Message):
    await message.answer(START_TEXT, reply_markup=menu(multiloan.lang_of(message)))


@dp.callback_query(F.data == "demo")
@dp.message(Command("primer", "demo"))
async def demo(event):
    message = event.message if isinstance(event, CallbackQuery) else event
    if isinstance(event, CallbackQuery):
        await event.answer()
    lang = multiloan.lang_of(event)
    t = DEMO[lang]
    await message.answer_document(FSInputFile(DEMO_DIR / "primer_dogovora.pdf", filename="Primer_dogovora.pdf"),
                                  caption=t["caption"])
    report_path = DEMO_DIR / "report.json"
    if report_path.exists():
        import json
        for part in format_report(json.loads(report_path.read_text(encoding="utf-8"))):
            await message.answer(part)
    await message.answer(t["after"])


@dp.message(Command("stats"))
async def on_stats(message: Message):
    if limits.is_owner(message.from_user.id):
        await message.answer(stats.summary())
    else:
        await message.answer("Эта команда только для автора бота.")


@dp.message(Command("myid"))
async def on_myid(message: Message):
    await message.answer(f"Ваш Telegram ID: <code>{message.from_user.id}</code>")


@dp.update.outer_middleware()
async def track(handler, event, data):
    try:
        m, cb = event.message, event.callback_query
        if cb and cb.from_user:
            stats.record(cb.from_user.id, cb.data if cb.data in ("demo", "multi", "ins", "compl") else "button")
        elif m and m.from_user:
            t = (m.text or "").split()[0].lower() if m.text else ""
            ev = ("voice" if (m.voice or m.audio or m.video_note) else "file" if (m.document or m.photo) else
                  {"/start": "start", "/help": "start", "/primer": "demo", "/demo": "demo", "/kredity": "multi",
                   "/loans": "multi", "/strahovka": "ins", "/insurance": "ins", "/complaint": "compl"}.get(t, "text"))
            if t not in ("/stats", "/myid"):
                stats.record(m.from_user.id, ev)
    except Exception:
        logging.exception("stats failed")
    return await handler(event, data)


complaints.register(dp)
multiloan.register(dp)
insurance.register(dp)


async def _run(message: Message, bot: Bot, file_id: str, size: int, media_type: str):
    if size and size > MAX_BYTES:
        await message.answer("Файл больше 20 МБ. Отправьте PDF поменьше или фото отдельных страниц.")
        return
    uid = message.from_user.id if message.from_user else 0
    if not limits.take(uid, "analyze"):
        await message.answer(LIMIT_TEXT)
        return
    wait = await message.answer("⏳ Читаю договор, это займет около минуты...")
    try:
        buf = await bot.download(file_id)
        report = await analyze(buf.read(), media_type)
        for part in format_report(report):
            await message.answer(part)
    except QuotaExhausted:
        await message.answer("Бесплатный лимит разборов на сегодня закончился. Попробуйте завтра.")
    except AnalysisError:
        logging.exception("analysis failed")
        limits.give_back(uid, "analyze")
        await message.answer("Не получилось разобрать договор. Попробуйте отправить PDF или более четкое фото.")
    except Exception:
        logging.exception("unexpected error")
        await message.answer("Произошла ошибка. Попробуйте еще раз чуть позже.")
    finally:
        await wait.delete()


@dp.message(F.document)
async def on_document(message: Message, bot: Bot):
    doc = message.document
    mime = doc.mime_type or ""
    if mime == "application/pdf":
        media_type = "application/pdf"
    elif mime in ("image/jpeg", "image/png"):
        media_type = mime
    else:
        await message.answer("Пока я читаю только PDF и фото (JPG, PNG).")
        return
    await _run(message, bot, doc.file_id, doc.file_size, media_type)


@dp.message(F.photo)
async def on_photo(message: Message, bot: Bot):
    photo = message.photo[-1]  # самое большое разрешение
    await _run(message, bot, photo.file_id, photo.file_size, "image/jpeg")


VOICE = {
    "ru": {"heard": "🎙 Вы сказали: «{t}»", "loading": "🎙 Распознавание речи еще загружается, попробуйте через минуту.",
           "off": "🎙 Голосовые сообщения пока недоступны. Напишите текстом или отправьте договор.",
           "empty": "🎙 Не расслышала. Попробуйте еще раз, ближе к микрофону.",
           "multi": "Похоже, у вас несколько кредитов. Нажмите кнопку, и я подскажу, куда выгоднее вносить деньги:",
           "ins": "Похоже, вопрос про страховку. Нажмите кнопку:",
           "demo": "Покажу пример разбора:",
           "complaint": "Похоже, вы хотите пожаловаться на банк. Нажмите кнопку и опишите проблему:",
           "other": "Чтобы разобрать кредит, отправьте договор PDF-файлом или фото. Или выберите:"},
    "kk": {"heard": "🎙 Сіз айттыңыз: «{t}»", "loading": "🎙 Сөйлеуді тану әлі жүктелуде, бір минуттан кейін қайталаңыз.",
           "off": "🎙 Дауыстық хабарламалар әзірге қолжетімсіз. Мәтінмен жазыңыз немесе шартты жіберіңіз.",
           "empty": "🎙 Естімедім. Микрофонға жақынырақ қайталап көріңіз.",
           "multi": "Бірнеше кредит бар сияқты. Батырманы басыңыз:",
           "ins": "Сақтандыру туралы сұрақ сияқты. Батырманы басыңыз:",
           "demo": "Талдау үлгісін көрсетемін:",
           "complaint": "Банкке шағым жасағыңыз келетін сияқты. Батырманы басып, мәселені сипаттаңыз:",
           "other": "Кредитті талдау үшін шартты PDF немесе фото түрінде жіберіңіз. Немесе таңдаңыз:"},
}


@dp.message(F.voice | F.audio | F.video_note)
async def on_voice(message: Message, bot: Bot):
    lang = multiloan.lang_of(message)
    v = VOICE[lang]
    if voice.state() != "ready":
        await message.answer(v["loading"] if voice.state() == "loading" else v["off"])
        return
    media = message.voice or message.audio or message.video_note
    if (media.duration or 0) > 120:
        await message.answer("🎙 Сообщение длиннее 2 минут. Запишите покороче, пожалуйста.")
        return
    try:
        buf = await bot.download(media.file_id)
        text = await voice.transcribe(buf.read(), ".mp4" if message.video_note else ".oga")
    except Exception:
        logging.exception("voice failed")
        await message.answer(v["empty"])
        return
    if not text:
        await message.answer(v["empty"])
        return
    spoken = voice.detect_lang(text)
    if spoken:
        multiloan.LANG_PREF[message.from_user.id] = spoken
        lang, v = spoken, VOICE[spoken]
    await message.answer(v["heard"].format(t=text[:500].replace("<", "‹").replace(">", "›")))
    it = voice.intent(text)
    if it == "multi":
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=multiloan.T[lang]["button"], callback_data="multi")]])
        await message.answer(v["multi"], reply_markup=kb)
    elif it == "ins":
        await message.answer(v["ins"], reply_markup=InlineKeyboardMarkup(inline_keyboard=[insurance.button(lang)]))
    elif it == "complaint":
        await message.answer(v["complaint"], reply_markup=InlineKeyboardMarkup(inline_keyboard=[complaints.button(lang)]))
    elif it == "demo":
        await message.answer(v["demo"], reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=DEMO[lang]["button"], callback_data="demo")]]))
    else:
        await message.answer(v["other"], reply_markup=menu(lang))


@dp.message()
async def other(message: Message):
    if message.text and message.from_user:
        spoken = voice.detect_lang(message.text)
        if spoken:
            multiloan.LANG_PREF[message.from_user.id] = spoken
    lang = multiloan.lang_of(message)
    await message.answer(VOICE[lang]["other"], reply_markup=menu(lang))


def _clean(name: str) -> str:
    """Убирает случайные пробелы и переносы строк, которые попадают при копировании ключа с телефона."""
    value = "".join(os.environ.get(name, "").split())
    os.environ[name] = value
    return value


async def main():
    token = _clean("TELEGRAM_BOT_TOKEN")
    key = _clean("ANTHROPIC_API_KEY")
    gkey = _clean("GEMINI_API_KEY")
    # Диагностика без раскрытия секретов
    left, _, right = token.partition(":")
    if not (left.isdigit() and len(right) >= 30):
        hint = "похоже на ключ Claude, секреты перепутаны" if token.startswith("sk-ant") else (
            "содержит лишний текст, нужен только сам токен вида 123456789:AA..." if "=" in token or "token" in token.lower() else
            "должен иметь вид 123456789:AA... (цифры, двоеточие, затем около 35 символов)")
        raise SystemExit(f"TELEGRAM_BOT_TOKEN неверный ({len(token)} символов): {hint}")
    from analyzer import provider
    if provider() == "gemini":
        if len(gkey) < 20:
            raise SystemExit("GEMINI_API_KEY пустой или обрезан")
        logging.info("Модель: Gemini (бесплатный уровень)")
    elif not key.startswith("sk-ant-"):
        raise SystemExit("ANTHROPIC_API_KEY неверный: ключ должен начинаться с sk-ant-")
    else:
        logging.info("Модель: Claude")
    bot = Bot(token, default=DefaultBotProperties(parse_mode="HTML"))
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать: как отправить договор"),
        BotCommand(command="primer", description="Пример разбора договора"),
        BotCommand(command="complaint", description="Пожаловаться на банк"),
        BotCommand(command="kredity", description="Несколько кредитов: куда гасить"),
        BotCommand(command="strahovka", description="Как вернуть страховку"),
        BotCommand(command="help", description="Помощь"),
    ])
    try:
        await bot.set_my_short_description(
            "Покажу, сколько на самом деле стоит ваш кредит: переплата, реальная ставка, скрытые платежи. RU / KZ")
        await bot.set_my_description(
            "Shart AI помогает платить за кредиты меньше.\n\n"
            "📄 Разбор договора займа: переплата, реальная ставка (ГЭСВ), скрытые платежи, экономия при досрочном погашении\n"
            "💳 Несколько кредитов: какой гасить первым\n"
            "🛡 Как вернуть часть страховки\n"
            "🎙 Понимает голосовые на казахском и русском\n\n"
            "Учебный проект, не юридическая консультация. Перед отправкой закройте ФИО, ИИН и номера счетов.")
        await bot.set_my_short_description(
            "Кредиттің нақты құнын көрсетемін: артық төлем, нақты мөлшерлеме, жасырын төлемдер.", language_code="kk")
        await bot.set_my_description(
            "Shart AI кредитке аз төлеуге көмектеседі.\n\n"
            "📄 Шартты талдау: артық төлем, нақты мөлшерлеме (ЖТСМ), жасырын төлемдер\n"
            "💳 Бірнеше кредит: қайсысын бірінші өтеу керек\n"
            "🛡 Сақтандыруды қайтару\n"
            "🎙 Қазақша және орысша дауыстық хабарламаларды түсінеді\n\n"
            "Оқу жобасы, заңгерлік кеңес емес. Жібермес бұрын аты-жөніңізді, ЖСН мен шот нөмірлерін жабыңыз.",
            language_code="kk")
    except Exception:
        logging.exception("could not set description")
    voice.start_loading()
    classify.start_loading()
    me = await bot.get_me()
    logging.info("Бот @%s запущен", me.username)
    await dp.start_polling(bot, drop_pending_updates=os.environ.get("DROP_PENDING", "no") == "yes")


if __name__ == "__main__":
    asyncio.run(main())
