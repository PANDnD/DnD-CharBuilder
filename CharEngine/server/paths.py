"""Пути конструктора: без зависимостей, чтобы их брал и запуск (`start.py`), не поднимая сервер."""
from pathlib import Path

ROOT = Path(__file__).parent.parent
LAST = ROOT / ".last-hero"
# Где окно выбора открывается в первый раз: приключения проекта.
FIRST = ROOT.parent / "adventures"
