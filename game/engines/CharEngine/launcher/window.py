"""
Окно-лаунчер конструктора персонажа (tkinter). Логика — в `state.py`, здесь только интерфейс.

Окно — холст с готовыми картинками (`art/<масштаб>/`, раскладка — `layout.py`): tkinter картинки не
масштабирует, поэтому набор берётся под масштаб экрана, и на него же умножаются места и шрифты.

Вызовы `start.py` идут в рабочих потоках, окно не замирает. Из потоков tkinter не зовётся: всё,
что поток хочет показать, он кладёт в очередь `post`, главный поток разбирает её по таймеру.
"""
import datetime
import os
import queue
import subprocess
import threading
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox

import start
from update import versions
from update.versions import UpdateError
from . import layout, state, updating
from .canvas import ArtButton, Scene, hex_color

TITLE = "Конструктор персонажа D&D"
ICON = start.ROOT / "launcher" / "icon.ico"
ART = start.ROOT / "launcher" / "art"
ERROR_LOG = start.ROOT / "launcher.log"
RAISE_SIGNAL = start.ROOT / ".launcher.raise"  # Linux и macOS: второй запуск просит окно выйти вперёд (`__main__`)
POLL_MS = 2000
PUMP_MS = 100
LOOK = {state.Status.RUNNING: "running", state.Status.STOPPED: "idle",  # цвет и точка: layout.STATUS_COLORS
        state.Status.FOREIGN: "other", state.Status.TAKEN: "other"}
MENU_RESTART = "Перезапустить сервер"
MENU_LOG = "Журнал сервера"
MENU_UNINSTALL = "Удалить конструктор…"
MENU_GITHUB = "Из GitHub"
MENU_ZIP = "Из ZIP-архива…"
DWMWA_BORDER_COLOR, DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR = 34, 35, 36


def brown_caption(root):
    """Windows 11: заголовок и рамка окна в цвет фона. Старая Windows отвечает ошибкой — заголовок обычный."""
    if os.name != "nt":
        return
    import ctypes
    root.update_idletasks()  # рамка окна создаётся при первом показе
    user32 = ctypes.windll.user32
    user32.GetParent.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(user32.GetParent(root.winfo_id()))
    for attr, (r, g, b) in ((DWMWA_CAPTION_COLOR, layout.CAPTION), (DWMWA_BORDER_COLOR, layout.CAPTION),
                            (DWMWA_TEXT_COLOR, layout.IVORY)):
        color = ctypes.c_uint32(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(color), ctypes.sizeof(color))


def log_error(exc, value, tb):
    """Трасса необработанной ошибки в `launcher.log`: под `pythonw` консоли нет. Путь файла или None."""
    return log_line("".join(traceback.format_exception(exc, value, tb)))


def log_line(text):
    """Запись с датой в `launcher.log` (консоли у окна нет). Путь файла или None — не записалось."""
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
        self.build()
        self.set_icon()
        brown_caption(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.pump()
        self.poll()
        self.check_new_version()

    # --- интерфейс -------------------------------------------------------------------------

    def build(self):
        """
        Холст под масштаб экрана: фон, медальон (кнопка без рамки — открывает страницу проекта на GitHub), полоса
        состояния, кнопки, полоса сообщения, большая кнопка, сборка.
        """
        L = layout
        root = self.root
        scale = L.pick_scale(root.winfo_fpixels("1i"), (root.winfo_screenwidth(), root.winfo_screenheight()))
        s = self.scene = Scene(root, ART, scale)
        s.picture("background", 0, 0)
        ArtButton(s, L.LOGO, lambda: self.browse(versions.REPO_URL), icon="logo")
        s.picture("band", L.BAND.x, L.BAND.y)
        mid = L.BAND.y + L.BAND.h / 2
        self.dot = s.picture("dot_idle", L.STATUS_DOT.x, L.STATUS_DOT.y)
        s.text(L.STATUS_TEXT, mid, L.STATUS_LABEL, L.TEXT_PX, family=L.PLAIN_FONT)
        self.state_text = s.text(L.STATUS_TEXT + s.measure(L.STATUS_LABEL + " ", L.PLAIN_FONT)(L.TEXT_PX), mid, "…",
                                 L.TEXT_PX, family=L.PLAIN_FONT)
        st = L.STOP
        self.stop_btn = ArtButton(s, st, self.stop_server, "button_small", "icon_stop",
                                  (st.x + L.STOP_ICON_X, st.y + (st.h - L.STOP_ICON) / 2),
                                  L.LABELS["stop"], (st.x + L.STOP_TEXT_X, st.y + st.h / 2))
        self.levelup_btn = self.column_button("levelup", self.levelup)
        up = L.BUTTONS["update"]
        self.update_btn = self.column_button(
            "update", self.choose_update, mark="icon_caret",
            mark_at=(up.x + up.w - L.CARET_RIGHT - L.CARET, up.y + (up.h - L.CARET) / 2))
        self.update_menu = self.build_update_menu()
        mb, mg = L.MESSAGE_BAND, L.MESSAGE
        self.message_band = s.picture("band_message", mb.x, mb.y)
        self.message = s.text(mg.x + mg.w / 2, mg.y + mg.h / 2, "", L.TEXT_PX, fill=hex_color(L.MESSAGE_COLOR),
                              anchor="center", width=mg.w, family=L.PLAIN_FONT, justify="center")
        m = L.MAIN
        self.main_key = "main"           # ключ подписи главной кнопки в `L.LABELS`
        caption = L.LABELS[self.main_key]
        px, icon_x, text_x = L.main_label(s.measure(caption))
        self.main_btn = ArtButton(s, m, self.open_constructor, "button_main", "icon_play",
                                  (icon_x, m.y + (m.h - L.MAIN_ICON) / 2),
                                  caption, (text_x, m.y + m.h / 2), px)
        ArtButton(s, L.SETTINGS, self.settings, icon="icon_settings")
        self.menu = self.build_menu()
        s.text(*L.VERSION, self.version_text(), L.SMALL_PX, fill=hex_color(L.VERSION_COLOR), anchor="e",
               family=L.PLAIN_FONT, justify="right")
        self.tell("")
        self.show_status(self.status)
        if not self.installation:
            self.tell(updating.NOT_INSTALLED)

    def set_icon(self):
        """
        Значок окна: на Windows — `icon.ico`; на Linux и macOS (`.ico` там Tk не читает) — медальон набора
        картинок. Файла нет — окно без значка.
        """
        try:
            if os.name == "nt":
                self.root.iconbitmap(str(ICON))
            else:
                self.root.iconphoto(True, self.scene.image("logo"))
        except tk.TclError:
            pass

    def column_button(self, name, command, **mark):
        """Кнопка столбика под строкой состояния: рамка, иконка слева, подпись."""
        L, pl = layout, layout.BUTTONS[name]
        return ArtButton(self.scene, pl, command, "button", f"icon_{name}",
                         (pl.x + L.BUTTON_ICON_X, pl.y + (pl.h - L.BUTTON_ICON) / 2),
                         L.LABELS[name], (pl.x + L.BUTTON_TEXT_X, pl.y + pl.h / 2), **mark)

    def build_menu(self):
        """Меню шестерёнки: реже нужные дела."""
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label=MENU_RESTART, command=self.restart)
        menu.add_command(label=MENU_LOG, command=self.open_log)
        menu.add_separator()
        menu.add_command(label=MENU_UNINSTALL, command=self.uninstall)
        return menu

    def build_update_menu(self):
        """Список кнопки «Обновить»: откуда брать обновление."""
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label=MENU_GITHUB, command=self.update_github)
        menu.add_command(label=MENU_ZIP, command=self.update_zip)
        return menu

    def settings(self):
        self.menu.tk_popup(*self.root.winfo_pointerxy())

    def choose_update(self):
        """Список открывается под кнопкой «Обновить», по её левому краю."""
        up, c = layout.BUTTONS["update"], self.scene.canvas
        self.update_menu.tk_popup(c.winfo_rootx() + self.scene.p(up.x), c.winfo_rooty() + self.scene.p(up.y + up.h))

    def version_text(self):
        version = versions.read_installed(self.root_dir) if self.installation else None
        return f"сборка\n{updating.day(version)}" if version else ""

    def refresh_buttons(self):
        """Кнопки и меню по состоянию: во время действия и закрытия заблокировано всё."""
        free = not (self.busy or self.closing)
        running = free and self.status is state.Status.RUNNING
        installed = free and self.installation
        for b in (self.main_btn, self.levelup_btn):
            b.set_enabled(free)
        self.update_btn.set_enabled(installed)
        self.stop_btn.set_enabled(running)
        for label, on in ((MENU_RESTART, running), (MENU_LOG, free), (MENU_UNINSTALL, installed)):
            self.menu.entryconfigure(label, state="normal" if on else "disabled")

    def show_status(self, status):
        """
        Точка и слово в полосе состояния; чужой порт — полным текстом в строке сообщения. Запущенный
        конструктор большая кнопка не запускает, а открывает — так и называется.
        """
        changed = status is not self.status
        self.status = status
        look = LOOK[status]
        self.scene.canvas.itemconfigure(self.dot, image=self.scene.image(f"dot_{look}"))
        self.scene.set_text(self.state_text, layout.STATUS_WORDS[status.name.lower()],
                            hex_color(layout.STATUS_COLORS[look]))  # полное — строкой сообщения
        key = "main_running" if status is state.Status.RUNNING else "main"
        if key != self.main_key:
            self.main_key = key
            label = layout.LABELS[key]
            self.main_btn.relabel(label, *layout.main_label(self.scene.measure(label)))
        if changed and look == "other":
            self.tell(f"{status.value[:1].upper()}{status.value[1:]}.")
        self.refresh_buttons()

    def tell(self, line):
        """
        Последнее сообщение — по центру окна над большой кнопкой (ход обновления, ошибки, «Отменено»); тёмная
        полоса под ним видна, пока сообщение есть. Длиннее двух строк — хвост отрезается.
        """
        self.scene.fit_text(self.message, line, layout.MESSAGE.h)
        self.scene.canvas.itemconfigure(self.message_band, state="normal" if line else "hidden")

    # --- потоки ----------------------------------------------------------------------------

    def post(self, func):
        """Из любого потока: выполнить `func` в главном."""
        self.events.put(func)

    def say(self, line):
        self.post(lambda: self.tell(line))

    def pump(self):
        while True:
            try:
                func = self.events.get_nowait()
            except queue.Empty:
                break
            func()
        if not self.gone:
            self.raise_on_signal()
            self.root.after(PUMP_MS, self.pump)

    def raise_on_signal(self):
        """Linux и macOS: второй запуск оставил сигнал (`RAISE_SIGNAL`) — окно выходит вперёд, сигнал убирается."""
        if os.name == "nt" or not RAISE_SIGNAL.exists():
            return
        RAISE_SIGNAL.unlink(missing_ok=True)
        root = self.root
        root.deiconify()
        root.lift()
        # macOS не даёт окну фоновой программы выйти вперёд одним lift: «поверх всех» на миг
        root.attributes("-topmost", True)
        root.after(200, lambda: self.gone or root.attributes("-topmost", False))
        root.focus_force()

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

    def ask(self, offer):
        return messagebox.askyesno(TITLE, offer.text, icon="warning" if offer.warning else "question")

    def confirm_update(self, offer, make_slice):
        """Вопрос об обновлении (главный поток); «Да» — срез и передача установщику в потоке."""
        if offer is None:
            return
        if not self.ask(offer):
            self.tell("Отменено.")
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
        self.tell(f"Доступна новая версия ({updating.day(version)}).")
        self.update_btn.set_label(layout.NEW_VERSION_MARK + layout.LABELS["update"])

    # --- закрытие --------------------------------------------------------------------------

    def close(self):
        """Закрытие окна гасит свой сервер; идущее действие сперва дожидается."""
        if self.closing:
            return
        self.closing = True
        self.refresh_buttons()
        if self.busy:
            self.tell("Жду завершения действия…")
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


def run(root):
    Window(root)
    root.mainloop()
