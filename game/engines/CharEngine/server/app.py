"""
Сервер конструктора локальной установки — вход uvicorn `server.app:app` (`start.py`): ручки диска машины сервера
(`disk.py`: окно выбора папки, чтение и запись папки героя, `/api/root`) и всё остальное — сервер сайта `core.py`,
тот же, что без диска.
"""
from fastapi import FastAPI

from . import core, disk

app = FastAPI(title="CharEngine")
# раньше ядра: его `/` (страница) перехватил бы ручки, подключённые после, а его `/api/stores` — локальный ответ
app.include_router(disk.router)
app.mount("/", core.app)
