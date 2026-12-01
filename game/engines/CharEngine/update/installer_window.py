# -*- coding: utf-8 -*-
"""
Окна установки и удаления конструктора на Linux и macOS (tkinter, Python от uv) — как окна WinForms установки Windows.

    python -m update.installer_window install   [аргументы `update.installer install`]
    python -m update.installer_window uninstall [аргументы `update.installer uninstall`]

Установка — страница 1: папка (поле и «Изменить…»; конструктор уже стоит — путь только для чтения), ярлыки на рабочем
столе и в меню программ, «Установить» («Обновить»). Страница 2: ход установки; работу делает дочерний процесс
`python -m update.installer install …` с выбором окна, окно показывает его строки и пишет их в журнал во временной
папке. `--auto` (обновление из лаунчера): страницы 1 нет, окно сразу на ходе, ярлыки как есть, лаунчер в конце
запускает сама установка. Удаление — вопрос и галочка «удалить и uv / Python, поставленные установкой», затем ход.
Экрана нет (сервер без графики) или Tk не рисует кириллицу (`screen.draws_cyrillic`: на Linux у Tk от uv так часто
бывает) — окно не открывается: те же вопросы задаются в терминале, ход идёт текстом и в журнал.
"""
import datetime
import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import installer, screen, shortcuts

TITLES = {'install': 'Установка конструктора персонажа D&D', 'update': 'Обновление конструктора персонажа D&D',
          'uninstall': 'Удаление конструктора персонажа D&D'}
TOOLS_LABEL = {'uv': 'Удалить и uv со скачанным им Python — их поставила установка',
               'python': 'Удалить и Python, который скачала установка'}
HERE = Path(__file__).resolve().parents[1]     # папка конструктора: из неё идёт дочерний процесс (`update` рядом)
PUMP_MS = 100
PAD = 16


# --- логика без окна -----------------------------------------------------------------------

def target_choice(path, source):
    """
    Годится ли папка из поля: ('ok', путь), ('problem', причина) или ('foreign', подпапка `DnD-CharBuilder`) — в папке
    чужие файлы, а удаление стирает папку установки целиком; окно предлагает подпапку.
    """
    problem = installer.target_problem(path, source)
    if problem:
        return 'problem', problem
    full = installer.full(path.strip())
    if installer.is_foreign(full):
        return 'foreign', str(full / installer.INSTALL_DIR)
    return 'ok', str(full)


def install_args(argv, target, desktop, menu, auto):
    """Аргументы дочерней установки: свои аргументы окна, папка и ярлыки по выбору; лаунчер запускает окно (без `--auto`)."""
    args = [*argv, '--target', str(target)]
    if auto:
        return args
    return args + ['--no-start'] + ([] if desktop else ['--no-desktop']) + ([] if menu else ['--no-menu'])


def uninstall_args(argv, target, tools):
    """Аргументы дочернего удаления: свои аргументы окна, папка, которую окно назвало, и выбор про uv и Python."""
    return [*argv, '--target', str(target), '--tools', 'remove' if tools else 'keep']


def child_command(op, args):
    return [sys.executable, '-m', 'update.installer', op, *args]


def log_file(now=None):
    """Журнал окна во временной папке: `DnD-CharBuilder-install-<дата>.log`."""
    stamp = (now or datetime.datetime.now()).strftime('%Y%m%d-%H%M%S')
    return Path(tempfile.gettempdir()) / f'{installer.LOG_PREFIX}{stamp}.log'


def append_log(log, line):
    """Строка в журнал; не пишется — молча: ход всё равно виден в окне или терминале."""
    try:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def shortcuts_now(a):
    """Какие ярлыки у установки есть сейчас: (рабочий стол, меню) — галочки окна обновления."""
    dirs = installer.recorded_dirs(installer.read_state(a.target), a.desktop_dir, a.menu_dir, a.location_dir)
    mac = installer.is_mac()
    return tuple(shortcuts.kind(shortcuts.shortcut_file(folder, mac), a.target) == 'ours'
                 for folder, _ in installer.shortcut_places(dirs))


# --- окно ----------------------------------------------------------------------------------

class Progress:
    """Страница хода: статус, полоса, строки дочернего процесса (и в журнал), «Закрыть» — после конца."""

    def __init__(self, root, frame, on_close):
        self.root, self.done, self.ok = root, False, False
        self.lines = queue.Queue()
        self.log = log_file()
        self.status = ttk.Label(frame, text='')
        self.status.pack(anchor='w')
        self.bar = ttk.Progressbar(frame, mode='indeterminate')
        self.bar.pack(fill='x', pady=(8, 8))
        self.text = tk.Text(frame, height=12, width=72, wrap='word', state='disabled')
        self.text.pack(fill='both', expand=True)
        self.bottom = ttk.Frame(frame)
        self.bottom.pack(fill='x', pady=(8, 0))
        self.close = ttk.Button(self.bottom, text='Закрыть', command=on_close, state='disabled')
        self.close.pack(side='right')

    def add(self, line):
        """Строка в поле хода и в журнал."""
        self.text.configure(state='normal')
        self.text.insert('end', line + '\n')
        self.text.see('end')
        self.text.configure(state='disabled')
        append_log(self.log, line)

    def start(self, status, cmd, then):
        """Дочерний процесс `cmd`; его строки — в поле; конец — `then(удалось)` главным потоком."""
        self.status.configure(text=status)
        self.bar.start(12)
        self.add(' '.join(cmd))
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
        proc = subprocess.Popen(cmd, cwd=HERE, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)

        def read():
            for raw in proc.stdout:
                self.lines.put(raw.decode('utf-8', 'replace').rstrip())
            self.lines.put(proc.wait())

        threading.Thread(target=read, daemon=True).start()
        self.pump(then)

    def pump(self, then):
        while True:
            try:
                item = self.lines.get_nowait()
            except queue.Empty:
                break
            if isinstance(item, int):
                self.finish(item == 0, then)
                return
            self.add(item)
        self.root.after(PUMP_MS, lambda: self.pump(then))

    def finish(self, ok, then):
        self.bar.stop()
        self.done, self.ok = True, ok
        self.status.configure(text='Готово.' if ok else 'Не удалось — причина в последних строках.')
        self.add('')
        self.add(f'Журнал: {self.log}')
        self.close.configure(state='normal')
        then(ok)


class Window:
    """Общее окон: корень, две страницы, закрытие только после конца работы."""

    def __init__(self, root, title):
        self.root = root
        root.title(title)
        root.resizable(False, False)
        self.page1 = ttk.Frame(root, padding=PAD)
        self.page2 = ttk.Frame(root, padding=PAD)
        self.progress = Progress(root, self.page2, self.close)
        root.protocol('WM_DELETE_WINDOW', self.close)

    def close(self):
        if self.page2.winfo_ismapped() and not self.progress.done:
            return  # работа идёт: закрытие оборвало бы её посередине
        self.finished()
        self.root.destroy()

    def finished(self):
        """Перед закрытием окна после работы: у установки — запуск конструктора по галочке."""

    def to_progress(self):
        self.page1.pack_forget()
        self.page2.pack(fill='both', expand=True)


class InstallWindow(Window):
    def __init__(self, root, a, argv):
        self.a, self.argv = a, argv
        self.update = bool(a.auto) or installer.is_installed(a.target)
        super().__init__(root, TITLES['update' if self.update else 'install'])
        self.path = tk.StringVar(value=a.target)
        had = shortcuts_now(a) if self.update else (not a.no_desktop, not a.no_menu)
        self.desktop, self.menu = tk.BooleanVar(value=had[0]), tk.BooleanVar(value=had[1])
        self.run_after = tk.BooleanVar(value=not a.no_start)
        self.build_page1()
        self.run_box = ttk.Checkbutton(self.progress.bottom, text='Запустить конструктор', variable=self.run_after)
        if a.auto:
            self.begin()
        else:
            self.page1.pack(fill='both', expand=True)

    def build_page1(self):
        p = self.page1
        intro = ('Конструктор уже установлен — он будет обновлён. Герои и настройки останутся.' if self.update
                 else 'Конструктор персонажа D&D будет установлен на этот компьютер.')
        ttk.Label(p, text=intro).pack(anchor='w')
        ttk.Label(p, text='Папка установки:').pack(anchor='w', pady=(PAD, 4))
        row = ttk.Frame(p)
        row.pack(fill='x')
        entry = ttk.Entry(row, textvariable=self.path, width=56, state='readonly' if self.update else 'normal')
        entry.pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='Изменить…', command=self.browse,
                   state='disabled' if self.update else 'normal').pack(side='left', padx=(8, 0))
        menu = 'Ярлык в «Программах»' if installer.is_mac() else 'Ярлык в меню программ'
        ttk.Checkbutton(p, text='Ярлык на рабочем столе', variable=self.desktop).pack(anchor='w', pady=(PAD, 0))
        ttk.Checkbutton(p, text=menu, variable=self.menu).pack(anchor='w')
        buttons = ttk.Frame(p)
        buttons.pack(fill='x', pady=(PAD * 2, 0))
        ttk.Button(buttons, text='Отмена', command=self.root.destroy).pack(side='right')
        go = ttk.Button(buttons, text='Обновить' if self.update else 'Установить', command=self.confirm)
        go.pack(side='right', padx=(0, 8))
        go.focus_set()
        self.root.bind('<Return>', lambda e: self.page1.winfo_ismapped() and self.confirm())

    def browse(self):
        start = self.path.get() if os.path.isdir(self.path.get()) else str(Path.home())
        chosen = filedialog.askdirectory(parent=self.root, initialdir=start, title='Папка установки конструктора')
        if chosen:
            self.path.set(chosen)

    def confirm(self):
        """Папка годится — ход установки; чужие файлы — вопрос про подпапку `DnD-CharBuilder` и проверка заново."""
        while not self.update:
            kind, value = target_choice(self.path.get(), self.a.source)
            if kind == 'ok':
                self.path.set(value)
                break
            if kind == 'problem':
                messagebox.showwarning(self.root.title(), value, parent=self.root)
                return
            if not messagebox.askyesno(self.root.title(), 'В этой папке уже есть файлы. Установить в подпапку '
                                       f'«{installer.INSTALL_DIR}»?', parent=self.root):
                return
            self.path.set(value)
        self.begin()

    def begin(self):
        self.to_progress()
        args = install_args(self.argv, self.path.get(), self.desktop.get(), self.menu.get(), self.a.auto)
        status = 'Идёт обновление…' if self.update else 'Идёт установка…'
        self.progress.start(status, child_command('install', args), self.done)

    def done(self, ok):
        if ok and not self.a.auto:
            self.run_box.pack(side='left')

    def finished(self):
        if self.progress.ok and not self.a.auto and self.run_after.get():
            installer.start_launcher(self.path.get())


class UninstallWindow(Window):
    def __init__(self, root, a, argv):
        self.a, self.argv = a, argv
        super().__init__(root, TITLES['uninstall'])
        problem = installer.uninstall_problem(a.target)
        self.offer = None if problem else installer.tools_offer(installer.read_state(a.target))
        self.tools = tk.BooleanVar(value=False)
        p = self.page1
        ttk.Label(p, text=problem or f'Удалить конструктор персонажа D&D из папки\n{a.target}?\n\n'
                  'Сохранённые герои останутся.', justify='left').pack(anchor='w')
        if self.offer:
            ttk.Checkbutton(p, text=TOOLS_LABEL[self.offer], variable=self.tools).pack(anchor='w', pady=(PAD, 0))
            ttk.Label(p, text='Пользуетесь uv для чего-то ещё — не отмечайте.').pack(anchor='w')
        buttons = ttk.Frame(p)
        buttons.pack(fill='x', pady=(PAD * 2, 0))
        ttk.Button(buttons, text='Закрыть' if problem else 'Отмена', command=self.root.destroy).pack(side='right')
        if not problem:
            ttk.Button(buttons, text='Удалить', command=self.begin).pack(side='right', padx=(0, 8))
        p.pack(fill='both', expand=True)

    def begin(self):
        self.to_progress()
        args = uninstall_args(self.argv, self.a.target, self.tools.get())
        self.progress.start('Идёт удаление…', child_command('uninstall', args), lambda ok: None)


WINDOWS = {'install': InstallWindow, 'uninstall': UninstallWindow}


def ask_yes(ask, question, default):
    """Вопрос «да/нет» в терминале (`ask` — как `input`); пустой ответ — `default`."""
    answer = ask(f'{question} {"[Д/н]" if default else "[д/Н]"} ').strip().lower()
    return default if not answer else answer[0] in 'дy'


def terminal_install(a, argv, ask, say):
    """
    Вопросы окна установки в терминале: папка (чужие файлы — подпапка), ярлыки, запуск в конце. → аргументы
    установки; конструктор уже стоит — папка та же, вопросы только о ярлыках и запуске.
    """
    target = a.target
    update = installer.is_installed(target)
    while not update:
        kind, value = target_choice(ask(f'Папка установки [{target}]: ').strip() or target, a.source)
        if kind == 'problem':
            say(value)
        elif kind == 'ok' or ask_yes(ask, f'В папке уже есть файлы. Установить в {value}?', True):
            target = value
            break
    had = shortcuts_now(a) if update else (not a.no_desktop, not a.no_menu)
    menu = 'Ярлык в «Программах»?' if installer.is_mac() else 'Ярлык в меню программ?'
    desktop, menu = ask_yes(ask, 'Ярлык на рабочем столе?', had[0]), ask_yes(ask, menu, had[1])
    start = ask_yes(ask, 'Запустить конструктор в конце?', not a.no_start)
    return ([*argv, '--target', str(target)] + ([] if desktop else ['--no-desktop']) + ([] if menu else ['--no-menu'])
            + ([] if start else ['--no-start']))


def terminal_uninstall(a, argv, ask, say):
    """Вопросы окна удаления в терминале: удалить ли и (если есть что) uv и Python. → аргументы или None — отказ."""
    problem = installer.uninstall_problem(a.target)
    if problem:
        return [*argv]                      # удаление само скажет, почему нельзя
    if not ask_yes(ask, f'Удалить конструктор из {a.target}? Сохранённые герои останутся.', False):
        return None
    offer = installer.tools_offer(installer.read_state(a.target))
    return uninstall_args(argv, a.target, bool(offer) and ask_yes(ask, TOOLS_LABEL.get(offer, '') + '?', False))


TERMINAL = {'install': terminal_install, 'uninstall': terminal_uninstall}


def without_window(a, argv, reason, ask=input, interactive=None):
    """
    Окна нет (экрана нет или Tk не рисует кириллицу — `reason`): работа ходом в терминале и в журнал во временной папке
    (из лаунчера терминала нет, и без журнала обновление прошло бы бесследно). Есть терминал и это не обновление из
    лаунчера — вопросы окна задаются в нём. → код выхода.
    """
    log = log_file()

    def say(line):
        print(line, flush=True)
        append_log(log, line)

    say(f'{reason} Без окна, ходом в терминале.')
    if (sys.stdin.isatty() if interactive is None else interactive) and not getattr(a, 'auto', False):
        args = TERMINAL[a.op](a, argv[1:], ask, say)
        if args is None:
            say('Отменено.')
            return 1
        argv = [a.op, *args]
    code = installer.main(argv, say)
    say(f'Журнал: {log}')
    return code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    a = installer.resolve(installer.parser().parse_args(argv))
    try:
        root = tk.Tk()
    except tk.TclError:
        return without_window(a, argv, 'Экрана нет.')
    if not screen.draws_cyrillic(root):
        root.destroy()
        return without_window(a, argv, screen.REASON)
    WINDOWS[a.op](root, a, argv[1:])
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
