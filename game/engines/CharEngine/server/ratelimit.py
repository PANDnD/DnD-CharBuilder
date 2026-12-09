"""
Предел запросов к `/api/` с одного адреса у сервера сайта (СК8): сколько разом и сколько в минуту. Без него один адрес
занимает все места сервера (`--limit-concurrency` uvicorn — на всех) сборками листа, и сайт встаёт для остальных.
Включает переменная окружения `RATE_LIMIT` (`paths.py`) — «<разом>/<в минуту>», ставят развёртывания сайта; нет её —
предела нет (локальная установка: все запросы — с этой машины).

Сверх «разом» запрос не отказывается сразу, а ждёт места в очереди своего адреса: страница при открытии сама шлёт
больше четырёх запросов почти вместе. Отказ — когда очередь адреса полна (`WAIT_MAX`) или место не освободилось за
`WAIT_SECONDS`.

Адрес — `request.client` (за Caddy uvicorn берёт его из `X-Forwarded-For`, Caddy ставит туда адрес игрока). Счёт — в
памяти процесса: у нескольких воркеров uvicorn предел у каждого свой.
"""
import asyncio
import ipaddress
import math
import os
import time
from collections import OrderedDict, deque

from fastapi.responses import JSONResponse

from .paths import RATE_LIMIT

# Группа адреса IPv6 — сеть /64: адрес в своей сети клиент меняет даром (как паузы входа сервера движка,
# `dmserver.login.PAUSE_PREFIX`; общего модуля у конструктора и движка нет — конструктор движок не импортирует).
PREFIX = 64
GROUPS_MAX = 10_000   # адресов в памяти, сверх — забываются давно молчавшие
# Очередь адреса сверх «разом»: ждущие держат место uvicorn (`--limit-concurrency`, на NAS — 32 на всех, Caddy пускает
# к нему 24 соединения), поэтому очередь короткая — адрес занимает не больше «разом» + `WAIT_MAX` мест.
WAIT_MAX = 8          # с запасом на несколько игроков за одним адресом (роутер, мобильный оператор)
WAIT_SECONDS = 30     # места нет дольше — отказ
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
    """Значение `RATE_LIMIT` («4/300») →(разом, в минуту); пусто — None; не два целых больше нуля — ValueError."""
    if not value:
        return None
    at_once, per_minute = (int(x) for x in value.split("/"))
    if at_once < 1 or per_minute < 1:
        raise ValueError("%s: разом и в минуту — больше нуля, а не %r" % (RATE_LIMIT, value))
    return at_once, per_minute


class Group:
    """Счёт одной группы адресов: запросов в ведре, когда считано, в работе, очередь ждущих места (их `Future`)."""

    def __init__(self, tokens, then):
        self.tokens = tokens
        self.then = then
        self.busy = 0
        self.waiting = deque()


class Limits:
    """
    Счёт по группам адресов: разом — запросы в работе (`enter` … `leave`), сверх — очередь до `wait_max` ждущих не
    дольше `patience` секунд; в минуту — ведро на `per_minute` запросов, которое наполняется по `per_minute` в минуту
    (рывок до минутного запаса проходит). `clock` — часы ведра в секундах.
    """

    def __init__(self, at_once, per_minute, clock=time.monotonic, wait_max=WAIT_MAX, patience=WAIT_SECONDS):
        self.at_once = at_once
        self.per_minute = per_minute
        self.clock = clock
        self.wait_max = wait_max
        self.patience = patience
        self.groups = OrderedDict()   # группа → Group, давно молчавшие — первыми

    def counted(self, group):
        """Счёт группы `group` с наполненным к этой минуте ведром; группа — последней в памяти, лишние забыты."""
        now = self.clock()
        g = self.groups.pop(group, None) or Group(self.per_minute, now)
        g.tokens = min(self.per_minute, g.tokens + (now - g.then) * self.per_minute / 60)
        g.then = now
        self.groups[group] = g
        while len(self.groups) > GROUPS_MAX:
            self.groups.popitem(last=False)
        return g

    async def enter(self, group):
        """
        Запрос группы `group` начат → None; места разом нет — ждёт его в очереди группы; ведро пусто, очередь полна или
        место не пришло за `patience` — (текст отказа, через сколько секунд повторить).
        """
        g = self.counted(group)
        if g.tokens < 1:
            wait = math.ceil((1 - g.tokens) * 60 / self.per_minute)
            return OFTEN % wait, wait
        if g.busy < self.at_once:
            g.tokens, g.busy = g.tokens - 1, g.busy + 1
            return None
        if len(g.waiting) >= self.wait_max:
            return BUSY, 1
        g.tokens -= 1
        return await self.queued(g)

    async def queued(self, g):
        """Ждать места группы `g` в её очереди → None, когда `free` отдал место; не дождался — отказ «разом»."""
        place = asyncio.get_running_loop().create_future()
        g.waiting.append(place)
        got = False
        try:
            await asyncio.wait_for(place, self.patience)
            got = True
        except TimeoutError:
            pass
        finally:
            if not got and place in g.waiting:
                g.waiting.remove(place)
            elif not got and not place.cancelled():
                self.free(g)   # место отдали вместе с отказом или уходом клиента — следующему
        return None if got else (BUSY, 1)

    def free(self, g):
        """Место разом группы `g` освободилось: первому живому ждущему, нет их — меньше в работе."""
        while g.waiting:
            place = g.waiting.popleft()
            if not place.done():
                place.set_result(None)
                return
        g.busy -= 1

    def leave(self, group):
        """Запрос группы `group`, начатый `enter`, кончен; группу уже забыли — ничего."""
        g = self.groups.get(group)
        if g is not None:
            self.free(g)


class RateLimit:
    """
    Промежуточный слой сервера (`app.middleware("http")`): запрос к `/api/` сверх «разом» группы адреса ждёт места до
    ручки; сверх предела (`Limits.enter`) — 429 с текстом и `Retry-After`, до ручки. Предел — из окружения при запросе (`RATE_LIMIT`), счёт заводится заново, когда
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
        refusal = await limits.enter(group)
        if refusal:
            text, retry = refusal
            return JSONResponse(status_code=429, content={"detail": text}, headers={"Retry-After": str(retry)})
        try:
            return await call_next(request)
        finally:
            limits.leave(group)
