"""Классификация жалоб zero-shot моделью Hugging Face, локально на сервере бота (облачный API HF платный).
Модель: MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 (многоязычная NLI, обучать не нужно).
Грузится в фоне, как Iris-ASR. Если модель недоступна - категорию определит LLM в n8n."""
import logging
import threading
import time

MODEL_ID = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
LABELS = ["кредит", "карта", "мошенничество", "коллекторы", "депозит", "страховка", "другое"]
TEMPLATE = "Эта жалоба про {}."
_pipe = None
_state = "off"
_lock = threading.Lock()


def _load():
    global _pipe, _state
    t0 = time.time()
    try:
        import torch
        if not hasattr(torch.jit, "script"):  # в новых torch нет jit.script, а DeBERTa в transformers 4.x его вызывает
            torch.jit.script = lambda fn=None, *a, **k: fn
        from transformers import pipeline
        _pipe = pipeline("zero-shot-classification", model=MODEL_ID, device=-1)
        _state = "ready"
        logging.info("Классификатор жалоб загружен за %.0f с", time.time() - t0)
    except Exception:
        _state = "error"
        logging.exception("Классификатор жалоб не загрузился")


def start_loading() -> None:
    global _state
    _state = "loading"
    threading.Thread(target=_load, daemon=True).start()


def state() -> str:
    return _state


def classify(text: str) -> dict:
    """{'category': str, 'score': float, 'scores': {label: score}} или {} если модель не готова."""
    if _state != "ready":
        return {}
    with _lock:
        r = _pipe(text[:2000], candidate_labels=LABELS, hypothesis_template=TEMPLATE)
    scores = dict(zip(r["labels"], [round(float(s), 3) for s in r["scores"]]))
    out = {"category": r["labels"][0], "score": scores[r["labels"][0]], "scores": scores, "by": "model"}
    # Правило поверх модели: мошенничество важнее не пропустить (recall), поэтому явные признаки решают сами
    import voice
    if voice.is_fraud(text) and out["category"] != "мошенничество":
        out.update(category="мошенничество", score=1.0, by="rule")
    return out
