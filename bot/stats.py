"""Анонимная статистика использования. Хранит не Telegram ID, а отпечаток (sha256 с солью).
Файл переживает перезапуски через actions/cache (см. run-bot.yml). Запуск `python bot/stats.py` печатает сводку."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

FILE = Path(os.environ.get("STATS_FILE", "/tmp/shart_stats/stats.json"))
_data = {"users": {}, "days": {}}
if FILE.exists():
    try:
        _data = json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        pass

NAMES = {"start": "/start", "demo": "Пример разбора", "file": "Договор на разбор", "multi": "Несколько кредитов",
         "ins": "Страховка", "text": "Другие сообщения", "voice": "Голосовые", "compl": "Жалобы"}


def _salt() -> str:
    return os.environ.get("STATS_SALT") or os.environ.get("TELEGRAM_BOT_TOKEN", "")[-12:]


def _h(uid) -> str:
    return hashlib.sha256(f"{_salt()}:{uid}".encode()).hexdigest()[:16]


def _today() -> str:
    return (dt.datetime.utcnow() + dt.timedelta(hours=5)).strftime("%Y-%m-%d")  # время Алматы


def record(uid, event: str) -> None:
    if not uid:
        return
    import limits
    if limits.is_owner(uid):
        h = "owner"
    else:
        h = _h(uid)
    day = _today()
    _data["users"].setdefault(h, day)
    d = _data["days"].setdefault(day, {"users": [], "events": {}})
    if h not in d["users"]:
        d["users"].append(h)
    d["events"][event] = d["events"].get(event, 0) + 1
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(_data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def summary() -> str:
    owners = {"owner"} | {_h(x.strip()) for x in os.environ.get("OWNER_IDS", "").split(",") if x.strip()}
    users = {h: d for h, d in _data["users"].items() if h not in owners}
    days = sorted(_data["days"].items())[-7:]
    today = _today()
    lines = ["<b>📊 Shart AI: статистика</b>", "",
             f"Всего людей: <b>{len(users)}</b>",
             f"Новых сегодня: <b>{sum(1 for d in users.values() if d == today)}</b>", "",
             "<b>По дням (без вас):</b>"]
    for day, d in days:
        n = len([u for u in d["users"] if u not in owners])
        lines.append(f"{day}: {n} чел.")
    tot = {}
    for _, d in _data["days"].items():
        for k, v in d["events"].items():
            tot[k] = tot.get(k, 0) + v
    lines += ["", "<b>Что нажимают (всего, вместе с вами):</b>"]
    lines += [f"{NAMES.get(k, k)}: {v}" for k, v in sorted(tot.items(), key=lambda x: -x[1])]
    return "\n".join(lines)


if __name__ == "__main__":
    import re
    print(re.sub(r"</?b>", "", summary()))
