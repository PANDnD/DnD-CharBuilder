"""
Окно-лаунчер конструктора: `pythonw.exe -m launcher` из папки `game/engines/CharEngine` (без
консоли); `python -m launcher` — то же с консолью, для отладки.

Один экземпляр на установку: именованный mutex; второй запуск выводит первое окно вперёд.
"""
import hashlib
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

# под pythonw ошибка импорта пропала бы молча: папка конструктора — первой, откуда бы ни запустили
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import start  # noqa: E402
from . import window  # noqa: E402

ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9
_mutex = None  # дескриптор живёт, пока жив процесс


def first_instance() -> bool:
    """True — это первый лаунчер этой установки (mutex создан); не Windows — всегда True."""
    global _mutex
    if os.name != "nt":
        return True
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    digest = hashlib.sha1(str(start.ROOT.resolve()).lower().encode("utf-8")).hexdigest()[:16]
    _mutex = kernel32.CreateMutexW(None, False, f"Local\\PANDnD-CharLauncher-{digest}")
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def raise_existing() -> bool:
    """Выводит окно первого лаунчера вперёд; False — окно по заголовку не нашлось."""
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
    window.run()
    return 0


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
