"""Дневной лимит на человека, чтобы один пользователь не израсходовал бесплатную квоту модели за всех.

OWNER_IDS (через запятую) - Telegram id без лимита. DAILY_LIMIT - разборов договора в день (по умолчанию 3),
распознаваний кредитов для «Несколько кредитов» - в 2 раза больше.
"""
import datetime as dt
import logging
import os
from collections import defaultdict

_used: dict = defaultdict(int)
_day = dt.date.today()


def _limit(kind: str) -> int:
    base = int(os.environ.get("DAILY_LIMIT", "3") or 3)
    return base * 2 if kind == "extract" else base


def _owners() -> set:
    return {s.strip() for s in os.environ.get("OWNER_IDS", "").split(",") if s.strip()}


def take(user_id: int, kind: str) -> bool:
    """True - можно, и попытка засчитана. False - лимит на сегодня исчерпан."""
    global _day
    today = dt.date.today()
    if today != _day:
        _used.clear()
        _day = today
    if str(user_id) in _owners():
        return True
    if _used[(user_id, kind)] >= _limit(kind):
        logging.info("limit reached: user=%s kind=%s", user_id, kind)
        return False
    _used[(user_id, kind)] += 1
    total = sum(v for (_, k), v in _used.items() if k == kind)
    logging.info("usage today: kind=%s total=%s users=%s", kind, total, len({u for (u, k) in _used if k == kind}))
    return True


def give_back(user_id: int, kind: str) -> None:
    """Вернуть попытку, если разбор не удался не по вине человека."""
    if _used[(user_id, kind)] > 0:
        _used[(user_id, kind)] -= 1
