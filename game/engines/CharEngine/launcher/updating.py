"""
Обновление и удаление установки из окна-лаунчера, без tkinter.

Окно скачивает или берёт срез нового конструктора, распаковывает его во временную папку
`%TEMP%\\DnD-CharBuilder-update-*` (в ней ZIP и срез: установщик в конце сам её убирает) и передаёт дело
установщику: останавливает сервер, запускает установщик среза в режиме обновления отдельным процессом
и закрывается — установщик ждёт выхода окна и только потом трогает файлы; его окно сразу на ходе
обновления. Windows — `install\\install.ps1 -Auto … -WaitPid` (срез прежней раскладки — `install.ps1` из корня),
Linux и macOS — `sh install_Linux.sh --auto … --wait-pid` (своей сессией: закрытие лаунчера его не задевает). Удаление —
так же из папки `install` установки: `uninstall.ps1 -Gui` или `sh uninstall_Linux.sh`, окно удаления с вопросом. Все
вызовы долгие: окно зовёт их из рабочих потоков.
"""
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import start
from update import archive, versions
from update.installer import STATE_FILE, WORKDIR_PREFIX

# удаление в установке (путь от её корня), по `os.name`
UNINSTALL = {"nt": "install/uninstall.ps1", "posix": "install/uninstall_Linux.sh"}
POWERSHELL = ["powershell", "-NoProfile", "-STA", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File"]
UNINSTALL_QUESTION = "Удалить конструктор персонажа D&D? Сохранённые герои останутся."
NOT_INSTALLED = ("Работает из репозитория, а не из установки: «Обновить» и «Удалить» "
                 "здесь выключены.")


@dataclass(frozen=True)
class Offer:
    """Вопрос игроку перед обновлением; `warning` — предупреждение (версия старее)."""
    text: str
    warning: bool = False


def install_root():
    """Корень установки (метка `.pandnd-root`) или None."""
    from chargen.refs import NoInstallRoot, install_root as find
    try:
        return Path(find())
    except NoInstallRoot:
        return None


def is_installation(root, system=os.name) -> bool:
    """
    Корень — настоящая установка, а не репозиторий разработки: в нём лежат запись установки и
    удаление своей системы. Только в ней «Обновить» и «Удалить» включены.
    """
    return bool(root) and all((Path(root) / name).is_file() for name in (STATE_FILE, UNINSTALL[system]))


def day(version) -> str:
    """Дата версии для показа: ДД.ММ.ГГГГ."""
    return datetime.strptime(version.built, versions.BUILT_FORMAT).strftime("%d.%m.%Y")


def offer(installed, new, github=True) -> Offer:
    """Что спросить, сравнив установленную версию (None — не прочиталась) с новой."""
    if installed is None:
        return Offer(f"Версию установки определить не удалось. Установить версию от {day(new)}?")
    same = ("Установлена последняя версия" if github else "В архиве та же версия, что установлена")
    relation = versions.relation(new, installed)
    if relation == "same":
        return Offer(f"{same} ({day(installed)}). Переустановить всё равно?")
    if relation == "newer":
        return Offer(f"Обновить с {day(installed)} до {day(new)}?")
    where = "на GitHub" if github else "в архиве"
    return Offer(f"Версия {where} ({day(new)}) старее установленной ({day(installed)}). "
                 "Установить её всё равно?", warning=True)


def plan_github(root, say):
    """Вопрос об обновлении с GitHub; None — нет связи (причина через `say`)."""
    remote = versions.fetch_remote(timeout=10)
    if remote is None:
        say("Нет связи с GitHub.")
        return None
    return offer(versions.read_installed(root), remote)


def plan_zip(root, zip_path):
    """Вопрос об обновлении из ZIP; архив не срез — `archive.BadArchive`."""
    return offer(versions.read_installed(root), archive.check_archive(zip_path), github=False)


def newer_available(root):
    """Версия на GitHub, если она новее установленной, иначе None (в том числе нет сети; таймаут 3 с)."""
    installed, remote = versions.read_installed(root), versions.fetch_remote(timeout=3)
    if installed and remote and versions.relation(remote, installed) == "newer":
        return remote
    return None


def _in_workdir(make):
    """`make(папка)` во временной папке обновления; не вышло — папка убирается."""
    work = tempfile.mkdtemp(prefix=WORKDIR_PREFIX)
    try:
        return make(work)
    except (versions.UpdateError, OSError):
        shutil.rmtree(work, ignore_errors=True)
        raise


def fetch_slice(say) -> Path:
    """Скачивает и распаковывает срез с GitHub → корень среза."""
    def make(work):
        zip_path = versions.download_latest(work, say)
        say("Распаковываю…")
        return archive.extract_archive(zip_path, work)
    return _in_workdir(make)


def unpack_zip(zip_path, say) -> Path:
    """Распаковывает выбранный ZIP → корень среза."""
    say("Распаковываю…")
    return _in_workdir(lambda work: archive.extract_archive(zip_path, work))


def update_command(slice_dir, target, pid, system=os.name) -> list:
    """
    Командная строка установщика из среза: режим обновления, ждёт выхода процесса `pid`. Windows —
    `install\\install.ps1`, у среза прежней раскладки (откат из ZIP) — `install.ps1` в корне; Linux и macOS —
    `install_Linux.sh`, папку среза он передаёт установке сам.
    """
    slice_dir = Path(slice_dir)
    if system != "nt":
        return ["sh", str(slice_dir / "install_Linux.sh"), "--auto", "--target", str(target), "--wait-pid", str(pid)]
    script = slice_dir / "install" / "install.ps1"
    if not script.is_file():
        script = slice_dir / "install.ps1"
    return [*POWERSHELL, str(script), "-Auto", "-Source", str(slice_dir),
            "-Target", str(target), "-WaitPid", str(pid)]


def uninstall_command(target, pid, system=os.name) -> list:
    """Командная строка удаления из установки: окно с вопросом, ждёт выхода процесса `pid`."""
    script = str(Path(target) / UNINSTALL[system])
    if system != "nt":
        return ["sh", script, "--wait-pid", str(pid), "--target", str(target)]
    return [*POWERSHELL, script, "-Gui", "-WaitPid", str(pid), "-Target", str(target)]


def hand_over(cmd, say) -> bool:
    """
    Останавливает свой сервер и запускает `cmd` отдельным скрытым процессом, не связанным с окном.
    False — сервер не остановился или процесс не запустился (причина через `say`): тогда окно остаётся.
    """
    if not start.stop(say=say):
        say("Сервер не остановился, не продолжаю.")
        return False
    # без DETACHED_PROCESS: PowerShell с окном WinForms без консоли выходит сразу с кодом 0, ничего не сделав
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(cmd, creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True, start_new_session=(os.name != "nt"))
    except OSError as e:
        say(f"Не удалось запустить установщик: {e}")
        return False
    return True


def apply_update(make_slice, root, say) -> bool:
    """Срез (`make_slice(say)`) и передача установщику; True — передано, окно закрывается."""
    slice_dir = make_slice(say)
    if hand_over(update_command(slice_dir, root, os.getpid()), say):
        say("Установщик запущен, окно закрывается.")
        return True
    shutil.rmtree(slice_dir.parent, ignore_errors=True)
    return False


def apply_uninstall(root, say) -> bool:
    """Передача удалению; True — передано, окно закрывается."""
    if hand_over(uninstall_command(root, os.getpid()), say):
        say("Удаление запущено, окно закрывается.")
        return True
    return False
