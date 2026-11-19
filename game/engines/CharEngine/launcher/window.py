"""
Окно-лаунчер конструктора персонажа (tkinter). Логика — в `state.py`, здесь только интерфейс.

Вызовы `start.py` идут в рабочих потоках, окно не замирает. Из потоков tkinter не зовётся: всё,
что поток хочет показать, он кладёт в очередь `post`, главный поток разбирает её по таймеру.
"""
import datetime
import queue
import subprocess
import threading
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk

import start
from update.versions import UpdateError
from . import state, updating

TITLE = "Конструктор персонажа D&D"
ICON = start.ROOT / "launcher" / "icon.ico"
ERROR_LOG = start.ROOT / "launcher.log"
UPDATE_TEXT = "Обновить из GitHub"
POLL_MS = 2000
PUMP_MS = 100
COLORS = {state.Status.RUNNING: "#1a7f37", state.Status.STOPPED: "#6e7781",
          state.Status.FOREIGN: "#bc4c00", state.Status.TAKEN: "#bc4c00"}


def log_error(exc, value, tb):
    """Трасса необработанной ошибки в `launcher.log`: под `pythonw` консоли нет. Путь файла или None."""
    text = "".join(traceback.format_exception(exc, value, tb))
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n{text}\n")
    except OSError:
        return None
    return ERROR_LOG


class Window:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.events = queue.Queue()  # вызовы для главного потока
        self.status = state.Status.STOPPED
        self.busy = False       # идёт действие кнопки
        self.polling = False    # идёт опрос состояния
        self.closing = False
        self.gone = False       # окно уничтожено (закрыто или передано установщику)
        self.root_dir = updating.install_root()
        self.installation = updating.is_installation(self.root_dir)
        root.title(TITLE)
        root.resizable(False, False)
        root.report_callback_exception = self.report
        threading.excepthook = self.thread_failed
        try:
            root.iconbitmap(str(ICON))
        except tk.TclError:
            pass  # файла значка нет — окно без значка
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.pump()
        self.poll()
        self.check_new_version()

    # --- интерфейс -------------------------------------------------------------------------

    def build(self):
        frame = ttk.Frame(self.root, padding=14)
        frame.grid(sticky="nsew")
        row = ttk.Frame(frame)
        row.grid(row=0, column=0, sticky="ew")
        ttk.Label(row, text="Сервер:").grid(row=0, column=0)
        self.state_label = ttk.Label(row, text="…", font=("Segoe UI", 10, "bold"))
        self.state_label.grid(row=0, column=1, padx=(6, 0))
        # место под ещё строки кнопок: высота не фиксируется
        self.buttons = ttk.Frame(frame)
        self.buttons.grid(row=1, column=0, sticky="ew", pady=(10, 10))
        self.buttons.columnconfigure((0, 1), weight=1, uniform="b")
        self.open_btn = self.button("Открыть конструктор", self.open_constructor, 0, 0)
        self.levelup_btn = self.button("Повышение уровня…", self.levelup, 0, 1)
        self.stop_btn = self.button("Остановить", self.stop_server, 1, 0)
        self.restart_btn = self.button("Перезапустить", self.restart, 1, 1)
        self.log_btn = self.button("Журнал сервера", self.open_log, 2, 0)
        self.folder_btn = self.button("Папка с героями", self.open_heroes, 2, 1)
        self.update_btn = self.button(UPDATE_TEXT, self.update_github, 3, 0)
        self.zip_btn = self.button("Обновить из ZIP…", self.update_zip, 3, 1)
        self.uninstall_btn = self.button("Удалить", self.uninstall, 4, 0)
        box = ttk.Frame(frame)
        box.grid(row=2, column=0, sticky="ew")
        self.messages = tk.Text(box, width=56, height=9, wrap="word", state="disabled",
                                relief="solid", borderwidth=1, font=("Segoe UI", 9))
        bar = ttk.Scrollbar(box, command=self.messages.yview)
        self.messages.configure(yscrollcommand=bar.set)
        self.messages.grid(row=0, column=0)
        bar.grid(row=0, column=1, sticky="ns")
        self.show_status(self.status)
        if not self.installation:
            self.log(updating.NOT_INSTALLED)

    def button(self, text, command, row, column):
        b = ttk.Button(self.buttons, text=text, command=command)
        b.grid(row=row, column=column, sticky="ew", padx=3, pady=3)
        return b

    def refresh_buttons(self):
        """Кнопки по состоянию: во время действия и закрытия заблокированы все."""
        free = not (self.busy or self.closing)
        running = free and self.status is state.Status.RUNNING
        for b in (self.open_btn, self.levelup_btn, self.log_btn, self.folder_btn):
            b.state(["!disabled"] if free else ["disabled"])
        for b in (self.stop_btn, self.restart_btn):
            b.state(["!disabled"] if running else ["disabled"])
        for b in (self.update_btn, self.zip_btn, self.uninstall_btn):
            b.state(["!disabled"] if free and self.installation else ["disabled"])

    def show_status(self, status):
        self.status = status
        self.state_label.configure(text=f"● {status.value}", foreground=COLORS[status])
        self.refresh_buttons()

    def log(self, line):
        self.messages.configure(state="normal")
        self.messages.insert("end", f"{datetime.datetime.now():%H:%M:%S}  {line}\n")
        self.messages.see("end")
        self.messages.configure(state="disabled")

    # --- потоки ----------------------------------------------------------------------------

    def post(self, func):
        """Из любого потока: выполнить `func` в главном."""
        self.events.put(func)

    def say(self, line):
        self.post(lambda: self.log(line))

    def pump(self):
        while True:
            try:
                func = self.events.get_nowait()
            except queue.Empty:
                break
            func()
        if not self.gone:
            self.root.after(PUMP_MS, self.pump)

    def thread_failed(self, args):
        """Необработанная ошибка рабочего потока — туда же, куда ошибки обработчиков окна."""
        self.post(lambda: self.report(args.exc_type, args.exc_value, args.exc_traceback))

    def report(self, exc, value, tb):
        path = log_error(exc, value, tb)
        where = f"Трасса записана в {path}." if path else "Записать трассу в файл не удалось."
        messagebox.showerror(TITLE, f"Непредвиденная ошибка: {value}\n\n{where}")

    def run(self, work, then=None):
        """
        Действие кнопки в потоке: `work(say)`, его результат — в `then(результат)` главным
        потоком. Пока оно идёт, кнопки заблокированы; состояние обновляется по окончании.
        """
        if self.busy or self.closing:
            return
        self.busy = True
        self.refresh_buttons()

        def thread():
            result = None
            try:
                result = work(self.say)
            except (OSError, subprocess.SubprocessError) as e:
                self.say(f"Ошибка: {e}")
            except UpdateError as e:
                self.say(str(e))
                self.post(lambda: messagebox.showerror(TITLE, str(e)))
            finally:
                self.post(lambda: self.finished(then, result))

        threading.Thread(target=thread, daemon=True).start()

    def finished(self, then, result):
        self.busy = False
        if then and not self.closing:
            then(result)
        if self.gone:
            return
        if self.closing:
            self.shutdown()
        else:
            self.refresh_buttons()
            self.poll(now=True)

    def poll(self, now=False):
        """Состояние порта каждые ~2 с, пока нет действия; запрос — в потоке."""
        if self.closing or self.gone:
            return
        if not now:
            self.root.after(POLL_MS, self.poll)
        if self.busy or self.polling:
            return
        self.polling = True

        def thread():
            status = None
            try:
                status = state.status()
            finally:
                self.post(lambda: self.polled(status))

        threading.Thread(target=thread, daemon=True).start()

    def polled(self, status):
        self.polling = False
        if status and not (self.busy or self.closing):
            self.show_status(status)

    # --- кнопки ----------------------------------------------------------------------------

    def browse(self, url):
        if url:
            webbrowser.open(url)

    def open_constructor(self):
        self.run(state.open_constructor, self.browse)

    def levelup(self):
        self.run(state.levelup, self.browse)

    def stop_server(self):
        self.run(state.stop_server)

    def restart(self):
        self.run(state.restart, self.browse)

    def open_log(self):
        self.run(lambda say: state.open_path(start.LOG_FILE, say))

    def open_heroes(self):
        self.run(lambda say: state.open_path(state.heroes_folder(), say))

    def ask(self, offer):
        return messagebox.askyesno(TITLE, offer.text, icon="warning" if offer.warning else "question")

    def confirm_update(self, offer, make_slice):
        """Вопрос об обновлении (главный поток); «Да» — срез и передача установщику в потоке."""
        if offer is None:
            return
        if not self.ask(offer):
            self.log("Отменено.")
            return
        self.run(lambda say: updating.apply_update(make_slice, self.root_dir, say), self.handed)

    def update_github(self):
        self.run(lambda say: updating.plan_github(self.root_dir, say),
                 lambda offer: self.confirm_update(offer, updating.fetch_slice))

    def update_zip(self):
        path = filedialog.askopenfilename(title="Архив обновления", filetypes=[("ZIP-архив", "*.zip")])
        if path:
            self.run(lambda say: updating.plan_zip(self.root_dir, path),
                     lambda offer: self.confirm_update(
                         offer, lambda say: updating.unpack_zip(path, say)))

    def uninstall(self):
        if messagebox.askyesno(TITLE, updating.UNINSTALL_QUESTION, icon="warning"):
            self.run(lambda say: updating.apply_uninstall(self.root_dir, say), self.handed)

    def handed(self, ok):
        """Дело передано установщику (он сам ждёт выхода окна): закрыться, сервер уже остановлен."""
        if ok:
            self.destroy()

    def check_new_version(self):
        """Один раз при открытии, тихо: на GitHub новее — строка и «●» на кнопке."""
        if not self.installation:
            return

        def thread():
            version = updating.newer_available(self.root_dir)
            if version:
                self.post(lambda: self.announce(version))

        threading.Thread(target=thread, daemon=True).start()

    def announce(self, version):
        self.log(f"Доступна новая версия ({updating.day(version)}).")
        self.update_btn.configure(text=f"● {UPDATE_TEXT}")

    # --- закрытие --------------------------------------------------------------------------

    def close(self):
        """Закрытие окна гасит свой сервер; идущее действие сперва дожидается."""
        if self.closing:
            return
        self.closing = True
        self.refresh_buttons()
        if self.busy:
            self.log("Жду завершения действия…")
        else:
            self.shutdown()

    def shutdown(self):
        def thread():
            ok, problems = state.shutdown(self.say)
            self.post(lambda: self.closed(ok, problems))

        threading.Thread(target=thread, daemon=True).start()

    def closed(self, ok, problems):
        if not ok:
            messagebox.showerror(TITLE, "Сервер остановить не удалось, он остаётся запущенным:\n\n"
                                 + "\n".join(problems))
        self.destroy()

    def destroy(self):
        self.gone = True
        self.root.destroy()


def run():
    root = tk.Tk()
    Window(root)
    root.mainloop()
