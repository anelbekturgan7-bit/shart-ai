"""Разбор договора: промпт + правовая база + схема ответа.

Провайдер выбирается переменной LLM_PROVIDER: "claude" (платный Claude API) или "gemini"
(бесплатный уровень Google Gemini API). Если LLM_PROVIDER не задан: gemini, когда есть
GEMINI_API_KEY, иначе claude.
"""
import base64
import logging
import json
import os
for _k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
    os.environ[_k] = "".join(os.environ.get(_k, "").split())
import re
from pathlib import Path

from anthropic import AsyncAnthropic

ROOT = Path(__file__).resolve().parent.parent
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "v3")
SYSTEM_PROMPT = (ROOT / "prompts" / f"system_prompt_{PROMPT_VERSION}.md").read_text(encoding="utf-8")
LEGAL_BASE = (ROOT / "legal_base_kk.md").read_text(encoding="utf-8")
SCHEMA = (ROOT / "schema" / "output_schema_v2.json").read_text(encoding="utf-8")

# Большой неизменный блок (промпт + закон + схема) помечен для кэширования:
# при повторных запросах он не оплачивается заново по полной цене.
SYSTEM_BLOCKS = [
    {
        "type": "text",
        "text": f"{SYSTEM_PROMPT}\n\n<legal_base>\n{LEGAL_BASE}\n</legal_base>\n\n<output_schema>\n{SCHEMA}\n</output_schema>",
        "cache_control": {"type": "ephemeral"},
    }
]

USER_INSTRUCTION = (
    "Разбери этот договор банковского займа по системному промпту. "
    "Если номер договора не указан, поставь в contract_id значение \"user\". "
    "Если документ не является договором займа, верни JSON с пустыми списками, grade \"A\" "
    "и одним пунктом в actions: «Это не похоже на договор займа». "
    "Верни только JSON."
)


class AnalysisError(Exception):
    pass


def _client() -> AsyncAnthropic:
    return AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise AnalysisError("Модель не вернула JSON")
    return json.loads(text[start : end + 1])


async def analyze_text(contract_text: str) -> dict:
    """Разбор договора, переданного текстом (для evals)."""
    return await _ask([{"type": "text", "text": f"<contract>\n{contract_text}\n</contract>"}])


async def analyze(file_bytes: bytes, media_type: str) -> dict:
    """media_type: application/pdf, image/jpeg или image/png."""
    data = base64.standard_b64encode(file_bytes).decode()
    if media_type == "application/pdf":
        source_block = {"type": "document", "source": {"type": "base64", "media_type": media_type, "data": data}}
    else:
        source_block = {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}
    return await _ask([source_block])


def provider() -> str:
    p = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if p in ("claude", "gemini"):
        return p
    return "gemini" if os.environ.get("GEMINI_API_KEY") else "claude"


async def _ask(content_blocks: list, system=None, instruction=None, fast: bool = False) -> dict:
    system = system or SYSTEM_BLOCKS
    instruction = instruction or USER_INSTRUCTION
    if provider() == "gemini":
        return await _ask_gemini(content_blocks, system, instruction, fast)
    return await _ask_claude(content_blocks, system, instruction)


EXTRACT_SYSTEM = [{"type": "text", "text": (
    "Ты извлекаешь параметры кредита из договора займа или скриншота банковского приложения (Казахстан, RU/KZ). "
    "Ничего не выдумывай: если значения нет в документе, ставь null. Верни только JSON:\n"
    '{"name": "банк или название кредита", "balance_now": число или null (текущий остаток долга, если он показан), '
    '"amount": число или null (сумма займа), "rate": число или null (номинальная ставка, % годовых), '
    '"gesv": число или null (ГЭСВ, %), "term_months": целое или null, "monthly_payment": число или null, '
    '"start_date": "YYYY-MM-DD" или null (дата договора или выдачи)}'
)}]


async def extract_loan(file_bytes: bytes, media_type: str) -> dict:
    """Быстрое извлечение параметров кредита для режима «несколько кредитов»."""
    data = base64.standard_b64encode(file_bytes).decode()
    kind = "document" if media_type == "application/pdf" else "image"
    block = {"type": kind, "source": {"type": "base64", "media_type": media_type, "data": data}}
    return await _ask([block], system=EXTRACT_SYSTEM, instruction="Извлеки параметры кредита. Верни только JSON.", fast=True)


_GEMINI_MODEL = None
_NO_THINK_CFG: list = []


async def _gemini_model(client) -> str:
    """Берет GEMINI_MODEL, а если не задан - самую новую доступную Flash-модель для текста."""
    global _GEMINI_MODEL
    if _GEMINI_MODEL:
        return _GEMINI_MODEL
    wanted = os.environ.get("GEMINI_MODEL", "").strip()
    names = []
    async for m in await client.aio.models.list():
        acts = getattr(m, "supported_actions", None) or []
        if "generateContent" in acts:
            names.append(m.name.split("/")[-1])
    logging.info("Gemini: доступные модели: %s", ", ".join(names))
    if wanted and wanted in names:
        _GEMINI_MODEL = wanted
    else:
        bad = ("lite", "tts", "image", "live", "audio", "embed", "preview", "exp", "latest", "transcribe")
        flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]
        def ver(n):
            nums = re.findall(r"\d+(?:\.\d+)?", n)
            return float(nums[0]) if nums else 0.0
        flash.sort(key=ver, reverse=True)
        _GEMINI_MODEL = flash[0] if flash else (wanted or "gemini-2.5-flash")
    logging.info("Gemini: выбрана модель %s", _GEMINI_MODEL)
    return _GEMINI_MODEL


async def _ask_gemini(content_blocks: list, system=None, instruction=None, fast: bool = False) -> dict:
    from google import genai
    from google.genai import types

    parts = []
    for b in content_blocks:
        if b["type"] == "text":
            parts.append(types.Part.from_text(text=b["text"]))
        else:
            src = b["source"]
            parts.append(types.Part.from_bytes(data=base64.b64decode(src["data"]), mime_type=src["media_type"]))
    parts.append(types.Part.from_text(text=instruction or USER_INSTRUCTION))

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = await _gemini_model(client)
    import asyncio
    for attempt in range(4):
        try:
            resp = await client.aio.models.generate_content(
                model=model,
        contents=[types.Content(role="user", parts=parts)],
        config=types.GenerateContentConfig(
            system_instruction=(system or SYSTEM_BLOCKS)[0]["text"],
            response_mime_type="application/json",
            max_output_tokens=2000 if fast else 16000,
            temperature=0.2,
            **({"thinking_config": types.ThinkingConfig(thinking_budget=0)} if fast and not _NO_THINK_CFG else {}),
        ),
            )
            break
        except Exception as e:  # 503 перегрузка
            if fast and "thinking" in str(e).lower() and not _NO_THINK_CFG:
                _NO_THINK_CFG.append(True)  # модель не дает отключить размышления - повторяем без настройки
                return await _ask_gemini(content_blocks, system, instruction, fast)
            if attempt < 3 and any(c in str(e) for c in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                logging.warning("Gemini занят (%s), повтор через %s с", str(e)[:60], 20 * (attempt + 1))
                await asyncio.sleep(20 * (attempt + 1))
                continue
            raise
    text = resp.text or ""
    um = resp.usage_metadata
    logging.info("Gemini %s: input_tokens=%s, output_tokens=%s", model,
                 getattr(um, "prompt_token_count", None), getattr(um, "candidates_token_count", None))
    try:
        return _parse_json(text)
    except (json.JSONDecodeError, AnalysisError) as e:
        logging.error("Gemini: не удалось разобрать JSON. Начало: %s ... Конец: %s", text[:300], text[-300:])
        raise AnalysisError(f"Не удалось разобрать ответ модели: {e}") from e


async def _ask_claude(content_blocks: list, system=None, instruction=None) -> dict:
    resp = await _client().messages.create(
        model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"),
        max_tokens=16000,
        system=system or SYSTEM_BLOCKS,
        messages=[{"role": "user", "content": content_blocks + [{"type": "text", "text": instruction or USER_INSTRUCTION}]}],
    )
    text = "".join(b.text for b in resp.content if b.type == "text")
    logging.info("Claude: stop_reason=%s, output_tokens=%s, input_tokens=%s, cache_read=%s",
                 resp.stop_reason, resp.usage.output_tokens, resp.usage.input_tokens,
                 getattr(resp.usage, "cache_read_input_tokens", None))
    try:
        return _parse_json(text)
    except (json.JSONDecodeError, AnalysisError) as e:
        logging.error("Не удалось разобрать JSON (stop_reason=%s). Начало ответа: %s ... Конец: %s",
                      resp.stop_reason, text[:300], text[-300:])
        raise AnalysisError(f"Не удалось разобрать ответ модели: {e}") from e
