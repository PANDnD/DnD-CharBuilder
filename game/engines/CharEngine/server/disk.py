"""
Диск машины сервера — хранилище страницы локальной установки: окно выбора папки, чтение папки в снимок, запись «что
записать», `.last-hero`, `/api/root`. Основные ручки (`core.py`) диска не знают: снимок и что записать им носит
страница. Роутер подключает сервер локальной установки (`app.py`); у сервера сайта (`core.py`) его нет.
"""
import os

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import PlainTextResponse

from chargen import save

from .dialog import ask_dir
from .paths import ROOT

router = APIRouter()
# что можно записать: рецепт и блоки листа — в папку героя или в её `sheet/` (`save.write`)
WRITABLE = frozenset(save.SHEET_FILES) | {save.NESTED + '/' + f for f in save.SHEET_FILES}


@router.get("/api/root", response_class=PlainTextResponse)
def root():
    """Папка этой установки конструктора: по ней `start.py` отличает свой сервер на порту от чужого."""
    return str(ROOT.resolve())


@router.get("/api/stores")
def stores():
    """Локальная установка: папка героя — на диске машины сервера, режим «только повышение» есть (у сайта — `core`)."""
    return {"stores": ["disk"], "levelup": True, "folder": save.layout()}


@router.post("/api/disk/pick")
def pick(body: dict = Body(...)):
    """Окно выбора папки `{title}` (`dialog.ask_dir`, оно же помнит `.last-hero`) → `{path}`; закрыли — `{cancelled}`."""
    path = ask_dir(str(body.get("title") or "Папка героя"))
    return {"cancelled": True} if path is None else {"path": str(path)}


def _place(body):
    """Папка `path` тела или её подпапка `dir` (одно имя); не так — 400."""
    path, sub = body.get("path"), body.get("dir") or ""
    if not isinstance(path, str) or not path:
        raise HTTPException(400, "path — папка на диске строкой")
    if not isinstance(sub, str) or sub in (".", "..") or os.path.basename(sub) != sub or os.path.splitdrive(sub)[0]:
        raise HTTPException(400, "dir — имя подпапки, а не %r" % (sub,))
    return os.path.join(path, sub) if sub else path


@router.post("/api/disk/read")
def read(body: dict = Body(...)):
    """`{path, dir?}` → снимок папки `path` или её подпапки `dir` (`save.read_folder`); папки нет — пустой снимок."""
    return save.read_folder(_place(body))


@router.post("/api/disk/write")
def write(body: dict = Body(...)):
    """
    `{path, dir, files}` — ответ записи `/api/save`: {путь внутри папки: текст} в папку `path`/`dir` (`save.put`, через
    `.tmp`; папки нет — создаётся) → `{path}`: папка героя, куда записано. Пишется только рецепт и блоки листа
    (`WRITABLE`), иначе — 400 и ничего не записано.
    """
    place, files = _place(body), body.get("files")
    if not isinstance(files, dict) or not all(k in WRITABLE and isinstance(v, str) for k, v in files.items()):
        raise HTTPException(400, "files — {файл листа или рецепта: текст}: %s" % ", ".join(sorted(WRITABLE)))
    save.put(place, files)
    return {"path": os.path.abspath(place)}
