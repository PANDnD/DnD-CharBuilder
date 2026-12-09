"""
Счёт активности сайта конструктора (NAS): сколько раз и сколько разных людей за день открыли страницу, открыли героя,
создали, перезаписали, обновили лист, повысили. Включает переменная окружения `STATS` (`paths.py`) — папка счёта, её
ставит `deploy/synology/charbuilder.sh`; нет её — ничего не считается (локальная установка, сервер движка).

Кто — не хранится. Человек дня — отпечаток: хеш соли дня, группы адреса (`ratelimit.address_group`) и браузера
(`User-Agent`). Соль случайная и лежит только в файле дня `today.json`; прошедший день сжимается строкой
`days.jsonl` — числа без отпечатков и соли, — и файл дня начинается заново: связать человека между днями или узнать
его адрес нельзя. Один человек в двух браузерах — два, семья за одним роутером с одним браузером — один. Счёт — в
одном процессе (на NAS — один воркер uvicorn).

События отмечают ручки (`said`): `/api/hero` — «открыли» (не выбор класса повышения), запись `/api/save` — её `mode`;
страница — ответ `/api/editions`, его зовёт каждое открытие страницы.

    python -m server.stats <папка>    итог по дням, новые сверху (батник разработки `Site stats.bat`)
"""
import contextvars
import hashlib
import json
import os
import secrets
import sys
import threading
from datetime import date
from pathlib import Path

from starlette.concurrency import run_in_threadpool

from .paths import STATS
from .ratelimit import address_group

# событие → заголовок столбца итога, по порядку столбцов
EVENTS = {"page": "страница", "open": "открыли", "new": "создали", "overwrite": "перезаписали",
          "update": "обновили", "levelup": "повысили"}
TODAY = "today.json"
DAYS = "days.jsonl"
PAGE = "/api/editions"
# события запроса, который идёт под счётом: список, в который ручки дописывают (`said`)
_said = contextvars.ContextVar("stats_said", default=None)


def said(event):
    """Ручка отмечает событие `event` (ключ `EVENTS`) своего запроса; запрос не под счётом — ничего."""
    marks = _said.get()
    if marks is not None:
        marks.append(event)


def fingerprint(salt, host, agent):
    """Отпечаток человека дня: хеш соли, группы адреса `host` и браузера `agent`; по нему не узнать ни адрес, ни браузер."""
    return hashlib.sha256("\0".join((salt, address_group(host), agent)).encode()).hexdigest()[:16]


def summary(day):
    """Итог дня `day` (файл дня): {day, people — разных за день, events: {событие: [людей, раз]}} — без отпечатков."""
    seen = day["seen"]
    return {"day": day["day"], "people": len(set().union(*seen.values())),
            "events": {e: [len(seen[e]), day["count"][e]] for e in EVENTS if e in seen}}


class Stats:
    """
    Промежуточный слой сервера: события запроса к `/api/` (`said`, страница — по пути) после ответа ложатся в счёт дня
    папки `STATS`. Запись — вне цикла событий; не записалось (диск, испорченный файл) — строкой в журнал, ответ не
    задет. `today` — сегодняшний день строкой ISO.
    """

    def __init__(self, today=lambda: date.today().isoformat()):
        self.today = today
        self.lock = threading.Lock()

    async def __call__(self, request, call_next):
        folder = os.environ.get(STATS, "")
        if not folder or not request.url.path.startswith("/api/"):
            return await call_next(request)
        marks = []
        token = _said.set(marks)
        try:
            response = await call_next(request)
        finally:
            _said.reset(token)
        if request.url.path == PAGE and response.status_code == 200:
            marks.append("page")
        if marks:
            host = request.client.host if request.client else "?"
            await run_in_threadpool(self.mark, Path(folder), marks, host, request.headers.get("user-agent", ""))
        return response

    def mark(self, folder, events, host, agent):
        """События `events` человека (`host`, `agent`) — в файл дня папки `folder`; не вышло — строка в stderr."""
        with self.lock:
            try:
                day = self.current(folder)
                who = fingerprint(day["salt"], host, agent)
                for e in events:
                    day["count"][e] = day["count"].get(e, 0) + 1
                    if who not in day["seen"].setdefault(e, []):
                        day["seen"][e].append(who)
                put(folder / TODAY, json.dumps(day))
            except (OSError, ValueError, KeyError) as e:
                print("счёт активности (%s): %s" % (folder, e), file=sys.stderr)

    def current(self, folder):
        """Файл дня на сегодня: прошедший день — строкой итога в `days.jsonl`, сегодня — с новой солью."""
        today = self.today()
        path = folder / TODAY
        day = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if day and day["day"] == today:
            return day
        folder.mkdir(parents=True, exist_ok=True)
        if day:
            with open(folder / DAYS, "a", encoding="utf-8") as f:
                f.write(json.dumps(summary(day), ensure_ascii=False) + "\n")
        return {"day": today, "salt": secrets.token_hex(16), "count": {}, "seen": {}}


def put(path, text):
    """Записать `text` в `path` целиком: через `.tmp` рядом, чтобы обрыв не оставил полфайла."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def report(folder):
    """Итог по дням папки счёта `folder` таблицей, новые сверху: сжатые дни и ещё не сжатый файл дня."""
    rows = []
    if (folder / DAYS).exists():
        rows = [json.loads(x) for x in (folder / DAYS).read_text(encoding="utf-8").splitlines() if x.strip()]
    if (folder / TODAY).exists():
        rows.append(summary(json.loads((folder / TODAY).read_text(encoding="utf-8"))))
    if not rows:
        return "счёта ещё нет: %s пуста" % folder
    head = ["день", "людей"] + list(EVENTS.values())
    lines = [head] + [[r["day"], str(r["people"])] + ["%d/%d" % tuple(r["events"][e]) if e in r["events"] else "—"
                                                      for e in EVENTS] for r in reversed(rows)]
    widths = [max(len(line[i]) for line in lines) for i in range(len(head))]
    table = ["  ".join(c.rjust(w) if i else c.ljust(w) for i, (c, w) in enumerate(zip(line, widths))).rstrip()
             for line in lines]
    return "\n".join(["в клетке — людей/раз; «людей» — разных за день по всем событиям"] + table)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("python -m server.stats <папка счёта>")
    print(report(Path(sys.argv[1])))
