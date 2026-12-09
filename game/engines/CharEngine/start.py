"""Запуск / остановка конструктора персонажа.

    uv run start.py              запустить, если не запущен, и открыть браузер
    uv run start.py --restart    перезапустить
    uv run start.py --stop       остановить
    --no-browser                 не открывать браузер
    --folder <папка>             окно выбора папки героя откроется в ней (нет — создаётся)
    --levelup [<папка героя>]    режим «только повышение»: герой из папки уровнем выше, прошлое
                                 заперто; без папки — окно выбора; в папке нет build.json — код 1

На порту конструктор другой установки (старая версия плагина, копия проекта) — его папка и как
его остановить, выход с кодом 2; сам он не гасится. Остановка гасит процесс из `.server.pid`,
только если это сервер конструктора этой установки: номер мог достаться другой программе.
Конструктор старой версии (папку не называет), запущенный из этой же папки до обновления, —
свой: гасится и поднимается заново. Порт занят не конструктором (другая программа) — так и
сказать, выход с кодом 2.

Нет метки корня установки `.pandnd-root` выше папки конструктора или она не разбирается раскладкой — причина и
выход с кодом 1, сервер не поднимается.

Свой порт — работает вместе со столом (5005) и столом разработки (5006).

Функции, которые что-то сообщают (`foreign`, `taken`, `stop`, `start`, `levelup_url`, `root_found`, `prepare`, `serve`),
пишут через `say` — по умолчанию `print`. Окно без консоли (`pythonw`, stdout нет) передаёт свой `say`.
"""
import argparse
import http.client
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).parent
PID_FILE = ROOT / ".server.pid"
LOG_FILE = ROOT / "server.log"
PORT = 5007
URL = f"http://127.0.0.1:{PORT}"


def who():
    """
    Чей конструктор на порту: папка его установки; "" — конструктор старой версии, папку не
    называет; `None` — порт не отвечает как конструктор.
    """
    def get(path):
        return urllib.request.urlopen(f"{URL}{path}", timeout=1).read()
    try:
        if get("/api/ping") != b"ok":
            return None
    except (OSError, http.client.HTTPException):
        return None
    try:
        return get("/api/root").decode("utf-8", errors="replace")
    except urllib.error.HTTPError:
        return ""
    except (OSError, http.client.HTTPException):
        return None


def mine(root) -> bool:
    return bool(root) and Path(root) == ROOT.resolve()


def alive() -> bool:
    """На порту этот конструктор, а не конструктор другой установки."""
    return mine(who())


def foreign(proc=None, say=print) -> bool:
    """
    На порту конструктор другой установки (старая версия плагина, копия проекта): сказать (`say`), чей он
    и как его остановить. Его не гасим: процесс чужой установки останавливает её `start.py`.
    `proc` — прочитанный `pid_process()`: старая версия с процессом из своего `.server.pid` — своя.
    """
    root = who()
    if root is None or mine(root):
        return False
    if not root and proc and ours(proc[1]):
        # конструктор старой версии, но процесс из своего .server.pid: установку обновили на месте
        return False
    say(f"Порт {PORT} занят конструктором другой установки, этот не запущен.")
    if root:
        say(f"Его папка: {root}")
        say(f'Остановить его: uv run --directory "{root}" start.py --stop — и повторить команду.')
    else:
        say("Это конструктор старой версии, свою папку он не называет. Остановить его — его же "
              "командой `start.py --stop` (в старой папке плагина) или закрыв процесс python, "
              "слушающий порт; затем повторить команду.")
    return True


def port_accepts(timeout=0.5) -> bool:
    """Порт принимает соединение (кто бы на нём ни слушал)."""
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=timeout).close()
    except OSError:
        return False
    return True


def taken(say=print) -> bool:
    """
    Порт занят не конструктором: соединение принимает (и через ~2 с тоже), а на `/api/ping` не
    отвечает. Сказать (`say`) прямо — иначе новый сервер упал бы на занятом порту с «Сервер не
    запустился».
    """
    if who() is not None:
        return False
    # только что погашенный свой сервер ещё доли секунды принимает соединения, хотя на ping уже
    # молчит: занят — только если соединение держится все ~2 с
    for i in range(8):
        if not port_accepts():
            return False
        if i < 7:
            time.sleep(0.25)
    say(f"Порт {PORT} занят другой программой (не конструктором), конструктор не запущен. "
          "Закройте её и повторите команду.")
    return True


def command_line(pid: str) -> str | None:
    """
    Командная строка процесса с номером `pid`: "" — такого процесса нет, None — проверить не
    удалось (PowerShell или `ps` не запустились, упали, не уложились во время).
    """
    if not pid.isdigit():
        return ""
    if os.name == "nt":
        # Windows PowerShell 5.1 в перенаправленный вывод пишет в OEM-кодировке: кириллица в пути
        # установки пришла бы мусором, и свой сервер не узнался бы
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
               f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}' -ErrorAction Stop).CommandLine"]
        flags = subprocess.CREATE_NO_WINDOW
    else:
        cmd = ["ps", "-p", pid, "-o", "command="]
        flags = 0
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=30, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired):
        return None
    line = p.stdout.decode("utf-8", errors="replace").strip()
    # `ps` без такого процесса выходит с кодом 1 и ничего не пишет
    if p.returncode == 0 or (os.name != "nt" and p.returncode == 1 and not line and not p.stderr):
        return line
    return None


def ours(line: str | None) -> bool:
    """
    Командная строка — сервер конструктора этой установки на этом порту: uvicorn с `server.app:app`,
    `--port PORT` и python из папки установки (`start()` запускает его из её `.venv`). Номер из
    `.server.pid` мог достаться другой программе, если сервер давно умер. Папка — какой её видит
    `ROOT.resolve()`, `ROOT.absolute()` или путь `sys.executable`: через junction, ссылку или
    короткое имя 8.3 строка процесса несёт путь без разрешения.
    """
    if not line:
        return False
    folders = {os.path.join(p, "") for p in (ROOT.resolve(), ROOT.absolute(),
                                             Path(sys.executable).parent)}
    if os.name == "nt":  # пути в Windows без учёта регистра
        line, folders = line.lower(), {f.lower() for f in folders}
    words = line.split()
    port = any(a == "--port" and b == str(PORT) for a, b in zip(words, words[1:]))
    return ("uvicorn" in line and "server.app:app" in line and port
            and any(f in line for f in folders))


def pid_process():
    """
    Номер из `.server.pid` и командная строка его процесса (`command_line`); файла нет — None.
    PowerShell идёт секунды — читается один раз и передаётся дальше.
    """
    if not PID_FILE.exists():
        return None
    pid = PID_FILE.read_text().strip()
    return pid, command_line(pid)


def stop(proc=None, say=print):
    """
    Гасит процесс из `.server.pid`, только если это сервер конструктора этой установки (`ours`), и ждёт,
    пока порт освободится. `proc` — уже прочитанный `pid_process()`. Проверить процесс не
    удалось — не гасит и `.server.pid` оставляет; причину говорит через `say`.
    """
    proc = proc or pid_process()
    killed = False
    if proc:
        pid, line = proc
        if line is None:
            say(f"Не удалось проверить процесс {pid} из {PID_FILE.name}: не гашу его, файл оставляю.")
        elif ours(line):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                try:
                    os.kill(int(pid), 15)
                except OSError:
                    pass
            killed = True
        elif line:
            say(f"Процесс {pid} из {PID_FILE.name} — не сервер этого конструктора, его не трогаю.")
        if line is not None:
            PID_FILE.unlink(missing_ok=True)
    for _ in range(20):
        # погашен свой конструктор старой версии (папку не называет): ждём, пока порт замолчит совсем
        if (who() is None) if killed else not alive():
            return True
        time.sleep(0.25)
    say(f"Порт {PORT} всё ещё занят другим процессом.")
    return False


def start(say=print, stoppable=False) -> bool:
    """
    Поднимает сервер отдельным процессом и ждёт, пока он ответит. `stoppable` — окна, которое его гасит, нет: страница
    покажет кнопку «Выключить конструктор» (`server.paths.STOPPABLE`). Сервер собирает героев тех редакций ядра, чьи
    справочники есть в установке (`server.paths.EDITIONS_ENV`; набора 2024 нет в выпуске игры — только в срезе
    конструктора), если окружение не называет свои.
    """
    from chargen.refs import EDITIONS, reference_dir
    from server.paths import EDITIONS_ENV, STOPPABLE
    cmd = [sys.executable, "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1", "--port", str(PORT)]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if not env.get(EDITIONS_ENV, "").strip():
        env[EDITIONS_ENV] = ",".join(e for e in EDITIONS if os.path.isdir(reference_dir(e)))
    env.pop(STOPPABLE, None)
    if stoppable:
        env[STOPPABLE] = "1"
    flags = 0
    if os.name == "nt":
        flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
                 | subprocess.CREATE_NO_WINDOW)
    log = open(LOG_FILE, "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=flags, env=env,
                            start_new_session=(os.name != "nt"))
    PID_FILE.write_text(str(proc.pid))
    # до 30 с: первый запуск в свежем окружении uv (плагин) поднимается около 10 с
    for _ in range(120):
        if alive():
            return True
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    say(f"Сервер не запустился, см. {LOG_FILE}")
    return False


def open_in(folder):
    """
    Окно выбора папки героя («Открыть», «Сохранить») откроется в `folder`: папка создаётся, если
    её нет, и записывается сервером как последняя выбранная. Работает и с уже запущенным сервером.
    """
    from server.paths import LAST
    path = Path(folder).resolve()
    path.mkdir(parents=True, exist_ok=True)
    LAST.write_text(str(path), encoding="utf-8")


def levelup_url(folder, say=print):
    """
    Адрес страницы режима «только повышение» для героя из `folder` (без папки — окно выбора);
    None и причина через `say` — папку не выбрали или в ней нет рецепта `build.json`.
    """
    from chargen.save import FolderError, read_folder, read_recipe
    from server.dialog import ask_dir
    path = Path(folder).resolve() if folder else ask_dir("Папка героя, которого повысить")
    if path is None:
        say("Папка героя не выбрана.")
        return None
    try:
        recipe = read_recipe(read_folder(str(path)))
    except FolderError as e:
        say(str(e))
        return None
    if recipe is None:
        say(f"В папке {path} нет рецепта build.json — повысить можно только героя, "
              "собранного конструктором.")
        return None
    # страницу нового уровня открывает сама страница (ряд уровней)
    return f"{URL}/?levelup={urllib.parse.quote(str(path))}"


def root_found(say=print) -> bool:
    """
    Корень установки (метка `.pandnd-root`) на месте и разбирается раскладкой; нет метки или она не
    разбирается — причина (через `say`) и False: сервер без него не прочтёт справочники, и страница
    отвечала бы ошибкой уже после «Запущен».
    """
    from chargen.refs import NoInstallRoot, install_root
    try:
        install_root()
    except NoInstallRoot as e:
        say(str(e))
        return False
    return True


def prepare(say=print):
    """
    Перед запуском: корень установки на месте, на порту не конструктор другой установки; свой
    конструктор старой версии гасится (установку обновили на месте — поднять новый код).
    None — можно идти дальше, иначе код выхода (1 — нет корня, 2 — порт чужой); причина — через `say`.
    """
    if not root_found(say):
        return 1
    # свой ли конструктор старой версии на порту: процесс из .server.pid читается только тогда
    proc = pid_process() if who() == "" else None
    if foreign(proc, say):
        return 2
    if proc and ours(proc[1]):
        stop(proc, say)
    return None


def serve(say=print, stoppable=False) -> int:
    """
    Сервер работает: уже запущен или поднят (`stoppable` — как у `start`). Код выхода: 0, 1 — не запустился, 2 — порт
    занят.
    """
    if alive():
        say(f"Уже запущен: {URL}")
    elif taken(say):
        return 2
    elif not start(say, stoppable):
        return 1
    else:
        say(f"Запущен: {URL}")
    return 0


def main():
    p = argparse.ArgumentParser(description="Конструктор персонажа")
    p.add_argument("--restart", action="store_true")
    p.add_argument("--stop", action="store_true")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--folder")
    p.add_argument("--levelup", nargs="?", const="", metavar="папка героя")
    a = p.parse_args()
    if a.stop:
        stop()
        if foreign():
            return 2
        print("Остановлен.")
        return 0
    code = prepare()
    if code is not None:
        return code
    if a.folder:
        open_in(a.folder)
    page = URL
    if a.levelup is not None:
        page = levelup_url(a.levelup)
        if page is None:
            return 1
    if a.restart:
        stop()
    code = serve()
    if code:
        return code
    if page != URL:
        print(f"Повышение уровня: {page}")
    if not a.no_browser:
        webbrowser.open(page)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
