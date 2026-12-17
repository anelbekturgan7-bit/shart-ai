"""Голосовые сообщения: Iris-ASR-0.8B (NBK AI Center) переводит речь в текст на казахском, русском и английском.
Модель грузится в фоне при старте; пока не загрузилась, бот просит подождать. Нужен секрет HF_TOKEN."""
import asyncio
import logging
import os
import subprocess
import tempfile
import threading
import time

MODEL_ID = "ddcnb/Iris-ASR-0.8B"
_model = None
_state = "off"  # off | loading | ready | error
_lock = threading.Lock()


def _load():
    global _model, _state
    t0 = time.time()
    try:
        import torch
        from transformers import AutoModel
        torch.set_num_threads(max(1, (os.cpu_count() or 2)))
        m = AutoModel.from_pretrained(MODEL_ID, trust_remote_code=True, token=os.environ.get("HF_TOKEN"),
                                      language="auto", device="cpu", fp16_encoder=False)
        _model = m.eval()
        _state = "ready"
        logging.info("Iris-ASR загружена за %.0f с", time.time() - t0)
    except Exception:
        _state = "error"
        logging.exception("Iris-ASR не загрузилась")


def start_loading() -> None:
    global _state
    if not os.environ.get("HF_TOKEN"):
        logging.info("HF_TOKEN нет: голосовые сообщения выключены")
        return
    _state = "loading"
    threading.Thread(target=_load, daemon=True).start()


def state() -> str:
    return _state


def _to_wav(src: str) -> str:
    dst = src + ".wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", dst], check=True)
    return dst


def _transcribe_sync(path: str) -> str:
    wav = _to_wav(path)
    try:
        with _lock:
            import torch
            with torch.inference_mode():
                r = _model.transcribe(wav)
        res = r.get("e2e") if isinstance(r, dict) else r
        text = getattr(res, "text", None) or (r.get("raw").text if isinstance(r, dict) and r.get("raw") else "")
        return (text or "").strip()
    finally:
        for p in (wav,):
            try:
                os.remove(p)
            except OSError:
                pass


async def transcribe(data: bytes, suffix: str = ".oga") -> str:
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        src = f.name
    try:
        t0 = time.time()
        text = await asyncio.get_running_loop().run_in_executor(None, _transcribe_sync, src)
        logging.info("ASR: %.1f с, %d символов", time.time() - t0, len(text))
        return text
    finally:
        try:
            os.remove(src)
        except OSError:
            pass


KK_LETTERS = set("әғқңөұүһіӘҒҚҢӨҰҮҺІ")


def detect_lang(text: str):
    """kk, если в тексте есть казахские буквы; ru, если кириллица без них; None, если не понять."""
    if any(c in KK_LETTERS for c in text):
        return "kk"
    if any("а" <= c.lower() <= "я" for c in text):
        return "ru"
    return None


FRAUD_WORDS = ("мошенни", "украли", "списали", "без моего ведома", "взломали", "алаяқ", "ұрлады", "шешіп алды")


def is_fraud(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in FRAUD_WORDS)


def intent(text: str) -> str:
    """Куда направить голосовой запрос. Считает код по ключевым словам, без модели и без расхода квоты."""
    t = text.lower()
    if is_fraud(t) or any(k in t for k in ("жалоб", "пожалов", "шағым")):
        return "complaint"
    if any(k in t for k in ("страхов", "сақтанд", "insurance")):
        return "ins"
    if any(k in t for k in ("несколько кредит", "куда гасить", "какой гасить", "какой кредит", "бірнеше кредит",
                            "қайсысын", "қайсы", "кредиты", "кредиттер", "несие", "өтеу", "several loans")):
        return "multi"
    if any(k in t for k in ("пример", "үлгі", "мысал", "demo", "example")):
        return "demo"
    return "other"
