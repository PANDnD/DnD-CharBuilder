"""
Системное окно выбора папки героя: без зависимостей сервера, чтобы его брал и запуск
(`start.py`), не поднимая FastAPI. Окно — отдельным процессом tkinter: так оно не держит поток
сервера и всплывает поверх браузера.
"""
import subprocess
import sys
from pathlib import Path

from . import paths

ASK = (
    "import sys, tkinter as tk\n"
    "from tkinter import filedialog\n"
    "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
    "p = filedialog.askdirectory(parent=r, initialdir=sys.argv[1], title=sys.argv[2], mustexist=False)\n"
    "sys.stdout.buffer.write((p or '').encode('utf-8'))\n"
)


def ask_dir(title):
    """Системное окно выбора папки; None — закрыли, ничего не выбрав."""
    start = Path(paths.LAST.read_text(encoding="utf-8")) if paths.LAST.exists() else paths.first()
    if not start.is_dir():
        start = paths.first()
    r = subprocess.run([sys.executable, "-c", ASK, str(start), title], capture_output=True)
    path = r.stdout.decode("utf-8").strip()
    if not path:
        return None
    paths.LAST.write_text(path, encoding="utf-8")
    return Path(path)
