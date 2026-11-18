"""
Пути сервера конструктора: без зависимостей сервера, чтобы их брал и запуск (`start.py`), не
поднимая FastAPI. `ROOT` — папка пакета CharEngine; папки установки — у хозяина путей
`chargen.refs` (`installed`).
"""
from pathlib import Path

ROOT = Path(__file__).parent.parent
LAST = ROOT / ".last-hero"


def first():
    """
    Где окно выбора папки героя открывается в первый раз: приключения проекта. `chargen.refs` —
    внутри функции: `start.py` берёт из этого модуля `LAST`, не поднимая ни сервер, ни ядро.
    """
    from chargen.refs import installed
    return Path(installed("adventures"))
