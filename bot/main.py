"""Shart AI Telegram-бот. Запуск: python bot/main.py (из корня репозитория)."""
import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from analyzer import AnalysisError, QuotaExhausted, analyze  # noqa: E402
from formatter import format_report  # noqa: E402
import insurance  # noqa: E402
import multiloan  # noqa: E402

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

MAX_BYTES = 20 * 1024 * 1024  # Telegram отдает ботам файлы до 20 МБ

START_TEXT = (
    "<b>Shart AI</b> помогает платить за кредиты меньше.\n\n"
    "📄 Отправьте договор займа PDF-файлом или фото: покажу переплату, реальную ставку, скрытые платежи "
    "и как сэкономить на досрочном погашении.\n"
    "💳 Несколько кредитов? Подскажу, куда выгоднее внести деньги.\n"
    "🛡 Закрыли кредит? Расскажу, как вернуть часть страховки.\n\n"
    "🔒 Перед отправкой закройте ФИО, ИИН, адрес и номера счетов: для разбора они не нужны.\n\n"
    "<b>Shart AI</b> кредитке аз төлеуге көмектеседі: шартты PDF немесе фото түрінде жіберіңіз, бірнеше кредит болса - қайсысын бірінші өтеу керегін, ал кредит жабылса - сақтандыруды қалай қайтаруды айтамын.\n\n"
    "<i>Это не юридическая консультация. / Бұл заңгерлік кеңес емес.</i>"
)


@dp.message(CommandStart())
@dp.message(Command("help"))
async def start(message: Message):
    lang = multiloan.lang_of(message)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=multiloan.T[lang]["button"], callback_data="multi")],
        insurance.button(lang),
    ])
    await message.answer(START_TEXT, reply_markup=kb)


multiloan.register(dp)
insurance.register(dp)


async def _run(message: Message, bot: Bot, file_id: str, size: int, media_type: str):
    if size and size > MAX_BYTES:
        await message.answer("Файл больше 20 МБ. Отправьте PDF поменьше или фото отдельных страниц.")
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


@dp.message()
async def other(message: Message):
    lang = multiloan.lang_of(message)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=multiloan.T[lang]["button"], callback_data="multi")],
        insurance.button(lang),
    ])
    await message.answer("Отправьте договор займа PDF-файлом или фото страницы, или выберите:", reply_markup=kb)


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
        BotCommand(command="kredity", description="Несколько кредитов: куда гасить"),
        BotCommand(command="strahovka", description="Как вернуть страховку"),
        BotCommand(command="help", description="Помощь"),
    ])
    me = await bot.get_me()
    logging.info("Бот @%s запущен", me.username)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
