"""
Логика окна-лаунчера без tkinter: состояние сервера, действия кнопок, закрытие окна.

Всё про запуск и остановку берётся из `start.py`; здесь только порядок вызовов. Действия
принимают `say` — функцию, которой `start.py` сообщает причины; окно передаёт свою. Действия
идут долго (`stop` ждёт секунды, `command_line` — до 30 с): окно зовёт их из рабочих потоков.
"""
import enum
import os
import subprocess
import sys
from pathlib import Path

import start

DEFAULT_FOLDER = "Герои DnD"


class Status(enum.Enum):
    RUNNING = "запущен"
    STOPPED = "не запущен"
    FOREIGN = "порт занят конструктором другой установки"
    TAKEN = "порт занят другой программой"


def status() -> Status:
    """Состояние порта. Один запрос `who()` — ему же отвечает и «другая установка»."""
    root = start.who()
    if start.mine(root):
        return Status.RUNNING
    if root is not None:
        return Status.FOREIGN
    return Status.TAKEN if start.port_accepts(0.3) else Status.STOPPED


def first_folder():
    """Первый запуск (нет `.last-hero`): окно выбора папки героя откроется в `Документы\\Герои DnD`."""
    from server.paths import LAST
    if not LAST.exists():
        start.open_in(documents() / DEFAULT_FOLDER)


def open_constructor(say, page=None, stoppable=False):
    """
    Поднимает сервер, если он не запущен. Адрес страницы, которую открыть (`page` или главная);
    None — не вышло, причина уже сказана через `say`. Браузер открывает окно. `stoppable` — окна-лаунчера нет:
    у страницы кнопка «Выключить конструктор» (`start.start`).
    """
    code = start.prepare(say)
    if code is None:
        first_folder()
        code = start.serve(say, stoppable)
    return None if code else page or start.URL


def stop_server(say) -> bool:
    """Гасит свой сервер; чужой не трогает. Причина неудачи — через `say`."""
    ok = start.stop(say=say)
    say("Остановлен." if ok else "Остановить не удалось.")
    return ok


def restart(say):
    """Остановить и поднять заново. Адрес главной страницы; None — не вышло."""
    if not start.stop(say=say):
        return None
    return open_constructor(say)


def levelup(say):
    """
    Окно выбора папки героя, затем сервер. Адрес страницы режима «только повышение»; None —
    папку не выбрали, в ней нет рецепта или сервер не поднялся.
    """
    page = start.levelup_url(None, say)
    if page is None:
        return None
    return open_constructor(say, page)


def documents() -> Path:
    """
    Папка «Документы» (на Windows может быть перенаправлена: OneDrive, другой диск; на Linux называется
    на языке системы — её знает `xdg-user-dir`); не удалось узнать — `~/Documents`.
    """
    if os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        # 5 — CSIDL_PERSONAL; 0 — S_OK
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    elif sys.platform != "darwin":
        try:
            out = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            out = b""
        found = Path(out.decode("utf-8", errors="replace").strip() or Path.home())
        # не настроено — xdg-user-dir отвечает домашней папкой
        if found.is_absolute() and found != Path.home():
            return found
    return Path.home() / "Documents"


def open_command(path, platform=sys.platform):
    """
    Чем открыть файл программой по умолчанию вне Windows: macOS — `open`, Linux — `xdg-open`; Windows — None
    (`os.startfile`).
    """
    if platform == "win32":
        return None
    return ["open" if platform == "darwin" else "xdg-open", str(path)]


def open_path(path, say) -> bool:
    """Открывает файл или папку программой по умолчанию."""
    cmd = open_command(path)
    try:
        if cmd is None:
            os.startfile(path)
        else:
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        say(f"Не удалось открыть {path}: {e}")
        return False
    return True


def shutdown(say):
    """
    Закрытие окна: свой сервер останавливается, чужой и остановленный — нет. Кортеж (удалось,
    причины): не удалось — окно всё равно закрывается, сервер остаётся жить. Не бросает.
    """
    problems = []

    def collect(line):
        problems.append(line)
        say(line)

    if status() is not Status.RUNNING:
        return True, []
    say("Останавливаю…")
    if start.stop(say=collect):
        return True, []
    return False, problems or ["Сервер не остановился."]
