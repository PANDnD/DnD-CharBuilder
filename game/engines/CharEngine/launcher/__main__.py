"""
Окно-лаунчер конструктора: `pythonw.exe -m launcher` из папки `game/engines/CharEngine` (Windows, без
консоли); `python -m launcher` — то же с консолью, для отладки, и запуск на Linux и macOS
(`.venv/bin/python -m launcher`).

Один экземпляр на установку: на Windows — именованный mutex, второй запуск выводит первое окно вперёд по
заголовку; на Linux и macOS — блокировка `fcntl.flock` файла `.launcher.lock` в папке конструктора, второй
запуск кладёт рядом файл-сигнал `.launcher.raise`, первое окно видит его и выходит вперёд само.

Tk не рисует кириллицу (`update.screen`; бывает на Linux у Tk от uv) — окна нет: сервер и страница в браузере
(`browser_only`), причина — в `launcher.log`.
"""
import hashlib
import os
import sys
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox

# под pythonw ошибка импорта пропала бы молча: папка конструктора — первой, откуда бы ни запустили
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import start  # noqa: E402
from update import screen  # noqa: E402
from . import state, window  # noqa: E402

ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9
LOCK_FILE = start.ROOT / ".launcher.lock"
_mutex = None  # дескриптор (Windows) или открытый файл блокировки: живёт, пока жив процесс


def first_instance() -> bool:
    """True — это первый лаунчер этой установки (mutex или блокировка взяты)."""
    global _mutex
    if os.name != "nt":
        _mutex = hold_lock(LOCK_FILE)
        if _mutex is None:
            return False
        window.RAISE_SIGNAL.unlink(missing_ok=True)  # сигнал прошлого второго запуска, не дошедший до окна
        return True
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    digest = hashlib.sha1(str(start.ROOT.resolve()).lower().encode("utf-8")).hexdigest()[:16]
    _mutex = kernel32.CreateMutexW(None, False, f"Local\\PANDnD-CharLauncher-{digest}")
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def hold_lock(path):
    """
    Linux и macOS: исключительная блокировка файла `path` без ожидания → открытый файл (держать, пока жив
    процесс: закрытие снимает блокировку); занята другим процессом — None.
    """
    import fcntl
    f = open(path, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def raise_existing() -> bool:
    """
    Выводит окно первого лаунчера вперёд; False — окно по заголовку не нашлось (Windows). Linux и macOS —
    сигнал первому окну файлом `window.RAISE_SIGNAL`.
    """
    if os.name != "nt":
        window.RAISE_SIGNAL.touch()
        return True
    import ctypes
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    handle = user32.FindWindowW(None, window.TITLE)
    if not handle:
        return False
    user32.ShowWindow(handle, SW_RESTORE)
    user32.SetForegroundWindow(handle)
    return True


def main() -> int:
    sharp_text()
    if not first_instance():
        if not raise_existing():
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(window.TITLE, "Уже запущено.")
            root.destroy()
        return 0
    root = tk.Tk()
    if not screen.draws_cyrillic(root):
        root.destroy()
        return browser_only()
    window.run(root)
    return 0


def browser_only() -> int:
    """
    Tk не рисует кириллицу (Linux: `screen.REASON`) — окна нет, как у «Персонаж - Конструктор»: сервер поднимается,
    страница открывается в браузере, причина и ход — в `launcher.log`. Сервер остаётся работать: окна, которое его
    гасит при закрытии, нет: остановить — кнопкой «Выключить конструктор» на странице (сервер поднят с `stoppable`)
    или `start.py --stop`. → код выхода.
    """
    window.log_line(f"{screen.REASON} Окна нет: сервер и страница в браузере.")
    page = state.open_constructor(window.log_line, stoppable=True)
    if page:
        webbrowser.open(page)
    return 0 if page else 1


def sharp_text():
    """Windows: окно не растягивается системой на экране с масштабом (иначе текст мутный)."""
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass  # старая Windows или уже задано — остаётся как есть


if __name__ == "__main__":
    sys.exit(main())
