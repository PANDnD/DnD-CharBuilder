"""
Предел запросов к `/api/` с одного адреса у сервера сайта (СК8): сколько разом и сколько в минуту. Без него один адрес
занимает все места сервера (`--limit-concurrency` uvicorn — на всех) сборками листа, и сайт встаёт для остальных.
Включает переменная окружения `RATE_LIMIT` (`paths.py`) — «<разом>/<в минуту>», ставят развёртывания сайта; нет её —
предела нет (локальная установка: все запросы — с этой машины).

Адрес — `request.client` (за Caddy uvicorn берёт его из `X-Forwarded-For`, Caddy ставит туда адрес игрока). Счёт — в
памяти процесса: у нескольких воркеров uvicorn предел у каждого свой.
"""
import ipaddress
import math
import os
import time
from collections import OrderedDict

from fastapi.responses import JSONResponse

from .paths import RATE_LIMIT

# Группа адреса IPv6 — сеть /64: адрес в своей сети клиент меняет даром (как паузы входа сервера движка,
# `dmserver.login.PAUSE_PREFIX`; общего модуля у конструктора и движка нет — конструктор движок не импортирует).
PREFIX = 64
GROUPS_MAX = 10_000   # адресов в памяти, сверх — забываются давно молчавшие
BUSY = "Слишком много запросов с вашего адреса разом — подождите и повторите."
OFTEN = "Слишком много запросов с вашего адреса — подождите %d с и повторите."


def address_group(host, prefix=PREFIX):
    """
    Группа адреса `host`: IPv4 — адрес, IPv4 в IPv6 (`::ffff:a.b.c.d`) — адрес IPv4, IPv6 — его сеть с префиксом
    `prefix`; не адрес — как есть.
    """
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    if ip.version == 4:
        return host
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network("%s/%d" % (ip, prefix), strict=False))


def parse(value):
    """Значение `RATE_LIMIT` («4/120») → (разом, в минуту); пусто — None; не два целых больше нуля — ValueError."""
    if not value:
        return None
    at_once, per_minute = (int(x) for x in value.split("/"))
    if at_once < 1 or per_minute < 1:
        raise ValueError("%s: разом и в минуту — больше нуля, а не %r" % (RATE_LIMIT, value))
    return at_once, per_minute


class Limits:
    """
    Счёт по группам адресов: разом — запросы в работе (`enter` … `leave`), в минуту — ведро на `per_minute` запросов,
    которое наполняется по `per_minute` в минуту (рывок до минутного запаса проходит). `clock` — часы в секундах.
    """

    def __init__(self, at_once, per_minute, clock=time.monotonic):
        self.at_once = at_once
        self.per_minute = per_minute
        self.clock = clock
        self.groups = OrderedDict()   # группа → [запросов в ведре, когда считано, в работе]

    def enter(self, group):
        """Запрос группы `group` начат → None; сверх предела — (текст отказа, через сколько секунд повторить)."""
        now = self.clock()
        tokens, then, busy = self.groups.pop(group, None) or (self.per_minute, now, 0)
        tokens = min(self.per_minute, tokens + (now - then) * self.per_minute / 60)
        refusal = None
        if busy >= self.at_once:
            refusal = BUSY, 1
        elif tokens < 1:
            wait = math.ceil((1 - tokens) * 60 / self.per_minute)
            refusal = OFTEN % wait, wait
        else:
            tokens, busy = tokens - 1, busy + 1
        self.groups[group] = [tokens, now, busy]
        while len(self.groups) > GROUPS_MAX:
            self.groups.popitem(last=False)
        return refusal

    def leave(self, group):
        """Запрос группы `group`, начатый `enter`, кончен; группу уже забыли — ничего."""
        if group in self.groups:
            self.groups[group][2] -= 1


class RateLimit:
    """
    Промежуточный слой сервера (`app.middleware("http")`): запрос к `/api/` сверх предела группы адреса — 429 с
    текстом и `Retry-After`, до ручки. Предел — из окружения при запросе (`RATE_LIMIT`), счёт заводится заново, когда
    значение сменилось.
    """

    def __init__(self):
        self.value = None
        self.limits = None

    def current(self):
        """Счёт по нынешнему значению `RATE_LIMIT`; предела нет — None."""
        value = os.environ.get(RATE_LIMIT, "")
        if value != self.value:
            given = parse(value)
            self.value, self.limits = value, given and Limits(*given)
        return self.limits

    async def __call__(self, request, call_next):
        limits = self.current() if request.url.path.startswith("/api/") else None
        if limits is None:
            return await call_next(request)
        group = address_group(request.client.host if request.client else "?")
        refusal = limits.enter(group)
        if refusal:
            text, retry = refusal
            return JSONResponse(status_code=429, content={"detail": text}, headers={"Retry-After": str(retry)})
        try:
            return await call_next(request)
        finally:
            limits.leave(group)
