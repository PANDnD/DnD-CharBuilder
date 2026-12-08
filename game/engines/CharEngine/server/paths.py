"""
Пути сервера конструктора: без зависимостей сервера, чтобы их брал и запуск (`start.py`), не
поднимая FastAPI. `ROOT` — папка пакета CharEngine; папки установки — у хозяина путей
`chargen.refs` (`installed`).
"""
from pathlib import Path

ROOT = Path(__file__).parent.parent
LAST = ROOT / ".last-hero"
# переменная окружения сервера: «1» — у сервера нет окна-лаунчера, которое его гасит (Linux без кириллицы в Tk: сервер и
# браузер), и страница показывает кнопку «Выключить конструктор» (`/api/stop`); ставит `start.start(stoppable=True)`
STOPPABLE = "CHARGEN_STOPPABLE"
# переменная окружения сервера сайта: «campaign» — конструктор на сервере движка (`/char/` под входом «Моих кампаний»):
# героя страница читает и пишет в кампании аккаунта, режим «только повышение» есть (`core.stores`); иначе — сайт
STORES = "CHARGEN_STORES"
# переменная окружения сервера: редакции правил, которые сервер собирает, — коды `chargen.refs.EDITIONS` через запятую
# («2014,2024»: сайт, `deploy/synology/charbuilder.sh`); нет — только 2014 (`server.editions.enabled`)
EDITIONS_ENV = "CHARGEN_EDITIONS"


def first():
    """
    Где окно выбора папки героя открывается в первый раз: приключения проекта. `chargen.refs` —
    внутри функции: `start.py` берёт из этого модуля `LAST`, не поднимая ни сервер, ни ядро.
    """
    from chargen.refs import installed
    return Path(installed("adventures"))
