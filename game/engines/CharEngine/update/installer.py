# -*- coding: utf-8 -*-
"""
Установка, обновление и удаление конструктора на Linux и macOS (на Windows — `install*.ps1`, `uninstall.ps1`). Только
стандартная библиотека: идёт на Python от uv ещё до окружения установки.

    python -m update.installer install   [--target T] [--source S] [ярлыки, места] [--no-start] [--wait-pid N] …
    python -m update.installer uninstall [--target T] [--tools keep|remove] [--wait-pid N] …

Ход — строками в stdout, ошибка — «Ошибка: …» и код 1; окна установки и удаления (`installer_window`) зовут этот
модуль дочерним процессом и показывают его вывод. Запускают его `install_Linux.sh` из корня среза (он же ставит uv) и
`install/uninstall_Linux.sh` установки.

Установка (как `install.ps1 -Silent`): ждёт выхода лаунчера (`--wait-pid`), проверяет папку, гасит прежний сервер,
копирует срез поверх (что живёт только в установке — `LOCAL` — остаётся; в папки `DESCEND` спускается; прежние файлы
установщика из корня — `OLD_ROOT` — убирает), собирает
окружение `uv sync` на выпущенном Python 3.14, делает ярлыки (рабочий стол и меню — по выбору, в корне установки —
всегда), пишет `install-state.json` (что поставлено заодно: uv,
скачанные версии Python; ярлыки; переопределённые папки) и запись о местоположении `location.json`, запускает
лаунчер. Удаление стирает только папку с `install-state.json`, её ярлыки и запись; uv и Python — по `--tools remove`.
Константы, общие с `install-common.ps1`, сверяет проверка разработки `installcheck.py`.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import shortcuts

STATE_FILE = 'install-state.json'           # запись установки в её корне: по ней установка отличается от репозитория
WORKDIR_PREFIX = 'DnD-CharBuilder-update-'  # временная папка обновления из лаунчера (её убирает установщик)
LOG_PREFIX = 'DnD-CharBuilder-install-'     # журнал окна установки во временной папке
APP_REL = 'game/engines/CharEngine'
INSTALL_DIR = 'DnD-CharBuilder'
# Что живёт только в установленной папке: при обновлении не заменяется, из среза не копируется.
LOCAL = ('.venv', '.last-hero', '.server.pid', 'server.log', 'install-state.json')
# Папки от корня установки, внутрь которых обновление спускается, а не заменяет их целиком: на пути к конструктору.
DESCEND = ('game', 'game/engines', 'game/engines/CharEngine')
# Выпущенный Python 3.14, не предварительный: «>=3.14.0» uv считает выполненным и для 3.14.0rc1.
PYTHON_REQUEST = '>=3.14.1,<3.15'
# Файлы установщика в корне установки прежней раскладки (до папки install), прежние заглушки для старых лаунчеров
# Windows и копия version.json из корня прежних срезов: обновление убирает их из корня установки — только с этими
# именами (`$OldRootNames` install.ps1).
OLD_ROOT = ('install.ps1', 'install-common.ps1', 'install-ui.ps1', 'install-window.ps1', 'uninstall.ps1',
            'uninstall-window.ps1', 'Установить.bat', 'Удалить.bat', 'install.sh', 'uninstall.sh', 'Установить.command',
            'Удалить.command', 'version.json')
# Скрипты среза, которые запускает игрок (от корня): копирование из распакованного лаунчером архива режим теряет.
RUNNABLE = ('install_Linux.sh', 'install_MacOS.command', 'install/uninstall_Linux.sh',
            'install/uninstall_MacOS.command')
WAIT_STEP = 0.2


class InstallError(Exception):
    """Установка или удаление не идёт; текст — по-русски, для игрока."""


# --- места ---------------------------------------------------------------------------------

def is_mac():
    return sys.platform == 'darwin'


def xdg(name, default):
    """Папка XDG из переменной `name` (полный путь) или `~/<default>`."""
    value = os.environ.get(name, '')
    return Path(value) if value and os.path.isabs(value) else Path.home() / default


def user_dir(name, default):
    """Папка пользователя Linux по `xdg-user-dir` (называется на языке системы); не настроено — `~/<default>`."""
    try:
        out = subprocess.run(['xdg-user-dir', name], capture_output=True, timeout=5).stdout.decode('utf-8', 'replace')
    except (OSError, subprocess.TimeoutExpired):
        out = ''
    found = Path(out.strip() or Path.home())
    return found if found.is_absolute() and found != Path.home() else Path.home() / default


def default_target():
    """Папка установки по умолчанию: Linux — `~/.local/share/DnD-CharBuilder`, macOS — `~/Applications/DnD-CharBuilder`."""
    return (Path.home() / 'Applications' if is_mac() else xdg('XDG_DATA_HOME', '.local/share')) / INSTALL_DIR


def default_location_dir():
    """Папка записи о местоположении: Linux — `~/.config/DnD-CharBuilder`, macOS — `~/Library/Application Support/…`."""
    base = Path.home() / 'Library' / 'Application Support' if is_mac() else xdg('XDG_CONFIG_HOME', '.config')
    return base / INSTALL_DIR


def default_menu_dir():
    """Папка меню программ: Linux — `~/.local/share/applications`, macOS — `~/Applications`."""
    return Path.home() / 'Applications' if is_mac() else xdg('XDG_DATA_HOME', '.local/share') / 'applications'


def default_desktop_dir():
    return Path.home() / 'Desktop' if is_mac() else user_dir('DESKTOP', 'Desktop')


def app_folder(target):
    return Path(target) / APP_REL


def launcher_python(target):
    """Интерпретатор окна-лаунчера в окружении установки."""
    return app_folder(target) / '.venv' / 'bin' / 'python'


def full(path):
    return Path(os.path.abspath(os.path.expanduser(str(path))))


# --- проверки ------------------------------------------------------------------------------

def target_problem(path, source=None):
    """
    Чем путь не годится для установки или удаления, текстом для игрока; None — годится. Пустой и относительный путь,
    корень, домашняя папка, файл; с `source` — папка установки и срез друг в друге.
    """
    if not path or not str(path).strip():
        return 'Укажите папку установки.'
    path = Path(os.path.expanduser(str(path).strip()))
    if not path.is_absolute():
        return 'Путь должен быть полным: от корня (/home/…) или с ~.'
    path = full(path)
    if path == Path(path.anchor):
        return 'Корень диска не годится: выберите папку.'
    if path == full(Path.home()):
        return 'Домашняя папка не годится: выберите вложенную папку.'
    if path.is_file():
        return 'Это файл, а не папка.'
    if source:
        src = full(source)
        if path != src and (src in path.parents or path in src.parents):
            return 'Папка установки и папка с распакованным архивом не могут лежать одна внутри другой.'
    return None


def is_installed(target):
    return bool(target) and (Path(target) / STATE_FILE).is_file()


def is_foreign(path):
    """В папке что-то лежит, и это не установка: ставить прямо в неё нельзя (удаление стирает папку целиком)."""
    path = Path(path)
    return path.is_dir() and not is_installed(path) and any(path.iterdir())


def uninstall_problem(target):
    """Почему `target` удалять нельзя; None — можно (папка есть, годится, в ней `install-state.json`)."""
    if not Path(target).exists():
        return f'Конструктор не установлен: нет папки {target}.'
    problem = target_problem(target)
    if problem:
        return problem
    if not is_installed(target):
        return f'В папке нет {STATE_FILE}: это не установка конструктора.'
    return None


# --- запись установки и местоположения -----------------------------------------------------

def read_state(target):
    """Содержимое `install-state.json` или пустой словарь (файла нет или он не читается)."""
    try:
        data = json.loads((Path(target) / STATE_FILE).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def state_text(state, key):
    value = state.get(key)
    return value if isinstance(value, str) and value else ''


def recorded_dirs(state, desktop='', menu='', location=''):
    """
    Папки ярлыков и записи о местоположении: явный параметр, иначе из `install-state.json`, иначе пусто — «настоящая»,
    её берут `default_*` заново. → {'desktop', 'menu', 'location'}; пишутся в состояние только переопределённые.
    """
    return {'desktop': desktop or state_text(state, 'desktop_dir'), 'menu': menu or state_text(state, 'start_menu_dir'),
            'location': location or state_text(state, 'location_dir')}


def location_file(location_dir=''):
    return Path(location_dir or default_location_dir()) / 'location.json'


def read_location(location_dir=''):
    """Папка установки из записи о местоположении; None — записи нет или она не читается."""
    try:
        record = json.loads(location_file(location_dir).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None
    target = record.get('target') if isinstance(record, dict) else None
    return target if isinstance(target, str) and target else None


def write_location(target, location_dir=''):
    path = location_file(location_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'target': str(target)}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def remove_location(target, location_dir=''):
    """Убрать запись, если она указывает на `target` (чужую не трогает); пустую папку записи — тоже."""
    recorded = read_location(location_dir)
    if not recorded or full(recorded) != full(target):
        return
    path = location_file(location_dir)
    path.unlink()
    if not any(path.parent.iterdir()):
        path.parent.rmdir()


def find_installed(location_dir='', fallback=''):
    """Где уже стоит конструктор: по записи о местоположении, иначе в `fallback` (по умолчанию — место по умолчанию)."""
    for candidate in (read_location(location_dir), fallback or default_target()):
        if candidate and is_installed(candidate):
            return Path(candidate)
    return None


# --- шаги установки ------------------------------------------------------------------------

def step(text, say):
    say('')
    say(f'== {text}')


def wait_exit(pid, seconds):
    """Дождаться выхода процесса `pid`: True — его нет или он вышел; False — жив через `seconds` с."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass  # процесс есть, но чужой
        if time.monotonic() >= deadline:
            return False
        time.sleep(WAIT_STEP)


def copy_over(src, dest, rel=''):
    """
    Заменить в `dest` всё, что есть в `src`; что есть только в `dest` (окружение, настройки), не трогать. В папки
    `DESCEND` (`rel` — путь `src` от корня установки) спускается, остальные заменяет целиком.
    """
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name in LOCAL:
            continue
        to = dest / item.name
        item_rel = f'{rel}/{item.name}' if rel else item.name
        if item.is_dir() and item_rel in DESCEND:
            copy_over(item, to, item_rel)
            continue
        if to.is_dir() and not to.is_symlink():
            shutil.rmtree(to)
        elif to.exists() or to.is_symlink():
            to.unlink()
        if item.is_dir():
            shutil.copytree(item, to, symlinks=True)
        else:
            shutil.copy2(item, to, follow_symlinks=False)


def remove_old_root(target, say):
    """Файлы `OLD_ROOT` в корне установки — прочь (только файлы с этими именами; в непустую чужую папку установка не
    идёт, `is_foreign`)."""
    removed = [name for name in OLD_ROOT if (Path(target) / name).is_file()]
    for name in removed:
        (Path(target) / name).unlink()
    if removed:
        say('убраны прежние файлы установщика из корня: ' + ', '.join(removed))


def stop_server(target, say):
    """Погасить сервер прежней версии его же `start.py --stop`; окружения нет — нечем и некого."""
    python, app = launcher_python(target), app_folder(target)
    if python.is_file() and (app / 'start.py').is_file():
        say('останавливаю прежнюю версию')
        run([str(python), 'start.py', '--stop'], app, say, check=False)


def run(cmd, cwd, say, check=True):
    """Команда с выводом строками через `say`; `check` и код не 0 — `InstallError`. → код выхода."""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    for line in p.stdout:
        say(line.decode('utf-8', 'replace').rstrip())
    code = p.wait()
    if check and code:
        raise InstallError(f'{Path(cmd[0]).name} {cmd[1]}: код {code}')
    return code


def managed_pythons(uv):
    """Скачанные uv версии Python 3.14 — их ключи (`cpython-3.14.10-linux-x86_64-gnu`), без повторов."""
    out = subprocess.run([uv, 'python', 'list', '--only-installed', '--managed-python', '3.14'],
                         capture_output=True).stdout.decode('utf-8', 'replace')
    return sorted({line.split()[0] for line in out.splitlines() if line.strip()})


def sync_environment(uv, target, before, state, say):
    """
    `uv sync` на выпущенном Python. → версии Python, скачанные установкой: прежние из состояния и те, которых не было
    до `install_Linux.sh` (`before`: он снимает список до того, как uv скачает Python для самой установки).
    """
    run([uv, 'sync', '--directory', str(app_folder(target)), '--python', PYTHON_REQUEST], None, say)
    if not launcher_python(target).exists():
        raise InstallError(f'в окружении нет python: {launcher_python(target)}')
    old = [p for p in state.get('python_downloaded') or [] if isinstance(p, str)]
    return sorted(set(old) | (set(managed_pythons(uv)) - set(before)))


def shortcut_places(dirs):
    """(папка, подпись) ярлыков: рабочий стол и меню программ — по записанным папкам или настоящим."""
    return ((Path(dirs['desktop'] or default_desktop_dir()), 'рабочий стол'),
            (Path(dirs['menu'] or default_menu_dir()), 'меню программ'))


def set_shortcuts(target, dirs, want_desktop, want_menu, keep, say):
    """
    Ярлыки рабочего стола и меню по флагам или (`keep`) там, где они есть сейчас; запасной в корне установки — всегда.
    → пути наших ярлыков рабочего стола и меню (их убирает удаление; запасной уходит с папкой).
    """
    mac, made = is_mac(), []
    python, app = launcher_python(target), app_folder(target)
    for (folder, label), want in zip(shortcut_places(dirs), (want_desktop, want_menu)):
        path = shortcuts.shortcut_file(folder, mac)
        if keep:
            want = shortcuts.kind(path, target) == 'ours'
        if shortcuts.update(path, want, python, app, target, mac, say):
            say(f'  {label}: {path}')
            made.append(str(path))
    if not made:
        say('  на рабочем столе и в меню программ ярлыков нет')
    spare = shortcuts.spare_file(target, mac)
    if shortcuts.update(spare, True, python, app, target, mac, say):
        say(f'  папка установки: {spare}')
    return made


def save_state(target, uv, uv_ours, pythons, made, dirs):
    """`install-state.json` той же формы, что у установки Windows, и запись о местоположении."""
    state = {'uv_installed': uv_ours, 'python_downloaded': pythons, 'uv': uv, 'shortcuts': made,
             'desktop_dir': dirs['desktop'], 'start_menu_dir': dirs['menu'], 'location_dir': dirs['location']}
    (Path(target) / STATE_FILE).write_text(json.dumps(state, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    write_location(target, dirs['location'])


def unquarantine(target):
    """macOS: снять с установки метку «скачано из интернета», иначе `uninstall_MacOS.command` не откроется
    двойным щелчком."""
    if is_mac():
        subprocess.run(['xattr', '-dr', 'com.apple.quarantine', str(target)], capture_output=True)


def make_runnable(target):
    """Скрипты установки (`RUNNABLE`) — исполняемые: распаковка архива лаунчером режим файлов теряет."""
    for name in RUNNABLE:
        path = Path(target) / name
        if path.is_file():
            path.chmod(path.stat().st_mode | 0o111)


def start_launcher(target):
    """Запустить окно-лаунчер установки отдельно от этого процесса."""
    subprocess.Popen([str(launcher_python(target)), '-m', 'launcher'], cwd=app_folder(target),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def remove_update_folder(source, temp_dir=''):
    """
    После обновления из лаунчера — убрать его временную папку (архив и срез `source` в ней). Только папку прямо во
    временной (`temp_dir`) с именем `DnD-CharBuilder-update-…`. → убранная папка или None.
    """
    folder = full(source).parent
    if folder.parent != full(temp_dir or tempfile.gettempdir()) or not folder.name.startswith(WORKDIR_PREFIX):
        return None
    if not folder.is_dir():
        return None
    shutil.rmtree(folder)
    return folder


# --- установка -----------------------------------------------------------------------------

def check_install(a):
    """Перед любыми изменениями: лаунчер вышел, папка годится, в срезе есть конструктор, папка не чужая."""
    if a.wait_pid:
        step(f'Жду, пока закроется процесс {a.wait_pid} (лаунчер)', a.say)
        if not wait_exit(a.wait_pid, a.wait_seconds):
            raise InstallError(f'процесс {a.wait_pid} не закрылся за {a.wait_seconds} с: ничего не изменено')
    problem = target_problem(a.target, a.source)
    if problem:
        raise InstallError(problem)
    a.target = str(full(a.target))
    if not (app_folder(a.source) / 'start.py').is_file():
        raise InstallError(f'в {a.source} нет конструктора ({APP_REL}/start.py)')
    if is_foreign(a.target) and full(a.source) != full(a.target):
        raise InstallError(f'в папке {a.target} лежат чужие файлы: выберите другую или пустую')


def install(a):
    """Все фазы установки по порядку (`a` — разобранные аргументы `install`)."""
    say = a.say
    check_install(a)
    state = read_state(a.target)
    dirs = recorded_dirs(state, a.desktop_dir, a.menu_dir, a.location_dir)
    step(f'Копирую в {a.target}', say)
    if full(a.source) == full(a.target):
        say('запущено из установленной папки — копировать нечего')
    else:
        stop_server(a.target, say)
        copy_over(full(a.source), full(a.target))
        remove_old_root(a.target, say)
    make_runnable(a.target)
    unquarantine(a.target)
    step('Python и библиотеки (в первый раз — пара минут)', say)
    pythons = sync_environment(a.uv, a.target, a.python_before.split(), state, say)
    step('Ярлыки', say)
    made = set_shortcuts(a.target, dirs, not a.no_desktop, not a.no_menu, a.keep_shortcuts, say)
    save_state(a.target, a.uv, bool(a.uv_ours or state.get('uv_installed')), pythons, made, dirs)
    if a.auto:
        removed = remove_update_folder(a.source)
        if removed:
            say(f'Временная папка обновления убрана: {removed}')
    if a.no_start:
        say('')
        say('Установлено.')
        return
    step('Запускаю конструктор', say)
    start_launcher(a.target)
    say('')
    say('Готово.')


# --- удаление ------------------------------------------------------------------------------

def remove_shortcuts(target, state, dirs):
    """Записанные установкой ярлыки и ярлыки под своим именем в папках рабочего стола и меню — только наши."""
    mac = is_mac()
    paths = {p for p in state.get('shortcuts') or [] if isinstance(p, str)}
    paths |= {str(shortcuts.shortcut_file(folder, mac)) for folder, _ in shortcut_places(dirs)}
    removed = []
    for path in sorted(paths):
        if shortcuts.kind(path, target) == 'ours':
            shortcuts.remove(path)
            removed.append(path)
    return removed


def remove_folder(target):
    """
    Стереть папку установки так, чтобы повтор был возможен: сначала всё, кроме `install-state.json`, и только если всё
    ушло — сам файл и папка. Не ушло — `InstallError` «занято: …», запись установки на месте.
    """
    target = Path(target)
    failed = []
    for item in target.iterdir():
        if item.name == STATE_FILE:
            continue
        try:
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        except OSError as e:
            failed.append(e)
    if failed:
        raise InstallError(f'занято: {failed[0].filename} ({failed[0].strerror}). Закройте программу, которая его '
                           'держит, и повторите удаление')
    (target / STATE_FILE).unlink()
    target.rmdir()


def tools_offer(state):
    """
    Что из инструментов поставила установка и можно убрать при удалении: `uv` (uv со всем, что он скачал), `python`
    (только скачанные ею версии Python) или None; без uv на диске убирать нечем.
    """
    uv = state_text(state, 'uv')
    if not uv or not Path(uv).is_file():
        return None
    if state.get('uv_installed'):
        return 'uv'
    return 'python' if any(isinstance(p, str) for p in state.get('python_downloaded') or []) else None


def remove_tools(state, say):
    """Убрать то, что поставила установка (`tools_offer`): uv со всем, что он скачал, или только скачанные им Python."""
    offer, uv = tools_offer(state), state_text(state, 'uv')
    if offer == 'uv':
        dirs = [subprocess.run([uv, sub, 'dir'], capture_output=True).stdout.decode('utf-8', 'replace').strip()
                for sub in ('python', 'tool')]
        subprocess.run([uv, 'cache', 'clean'], capture_output=True)
        for folder in dirs:
            if folder and Path(folder).is_dir():
                shutil.rmtree(folder)
        for exe in ('uv', 'uvx'):
            (Path(uv).parent / exe).unlink(missing_ok=True)
        say('Удалены uv, скачанный им Python и кеш')
    elif offer == 'python':
        pythons = [p for p in state.get('python_downloaded') if isinstance(p, str)]
        subprocess.run([uv, 'python', 'uninstall', *pythons], capture_output=True)
        say(f'Удалён Python: {", ".join(pythons)}')


def uninstall(a):
    """Все фазы удаления по порядку; отказ — `InstallError` с текстом для игрока."""
    say = a.say
    if a.wait_pid:
        say(f'Жду, пока закроется процесс {a.wait_pid} (лаунчер)')
        if not wait_exit(a.wait_pid, a.wait_seconds):
            raise InstallError(f'процесс {a.wait_pid} не закрылся за {a.wait_seconds} с: ничего не удалено')
    problem = uninstall_problem(a.target)
    if problem:
        raise InstallError(f'ничего не удалено ({a.target}). {problem}')
    a.target = str(full(a.target))
    state = read_state(a.target)
    dirs = recorded_dirs(state, a.desktop_dir, a.menu_dir, a.location_dir)
    stop_server(a.target, say)
    remove_shortcuts(a.target, state, dirs)
    os.chdir(tempfile.gettempdir())  # не держать удаляемую папку рабочей
    remove_folder(a.target)
    remove_location(a.target, dirs['location'])
    say(f'Удалено: {a.target} и ярлыки')
    if a.tools == 'remove':
        remove_tools(state, say)
    say('Готово.')


# --- командная строка ----------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(prog='python -m update.installer', description='Установка конструктора: Linux, macOS')
    sub = p.add_subparsers(dest='op', required=True)
    for name in ('install', 'uninstall'):
        s = sub.add_parser(name)
        s.add_argument('--target', default='', help='папка установки')
        s.add_argument('--desktop-dir', default='', help='рабочий стол (для проверок)')
        s.add_argument('--menu-dir', default='', help='меню программ (для проверок)')
        s.add_argument('--location-dir', default='', help='папка записи о местоположении (для проверок)')
        s.add_argument('--wait-pid', type=int, default=0, help='сначала дождаться выхода процесса (лаунчер)')
        s.add_argument('--wait-seconds', type=float, default=30)
    s = sub.choices['install']
    s.add_argument('--source', default='', help='распакованный срез (по умолчанию — корень этого)')
    s.add_argument('--uv', required=True, help='путь к uv (его находит или ставит install_Linux.sh)')
    s.add_argument('--uv-ours', action='store_true', help='uv поставил install_Linux.sh')
    s.add_argument('--python-before', default='', help='скачанные uv версии Python до запуска, через пробел')
    s.add_argument('--no-desktop', action='store_true')
    s.add_argument('--no-menu', action='store_true')
    s.add_argument('--keep-shortcuts', action='store_true', help='ярлыки только там, где они уже есть')
    s.add_argument('--auto', action='store_true', help='обновление из лаунчера: ярлыки как есть, временная папка прочь')
    s.add_argument('--no-start', action='store_true')
    sub.choices['uninstall'].add_argument('--tools', choices=('keep', 'remove'), default='keep')
    return p


def resolve(a):
    """Пути по умолчанию: срез — корень этого конструктора; папка — найденная установка или место по умолчанию."""
    here = Path(__file__).resolve().parents[4]
    if a.op == 'install':
        a.source = a.source or str(here)
        a.keep_shortcuts = a.keep_shortcuts or a.auto
        a.target = a.target or str(find_installed(a.location_dir) or default_target())
    else:
        a.target = a.target or str(here if is_installed(here) else find_installed(a.location_dir) or default_target())
    a.target = os.path.expanduser(a.target.strip())
    return a


OPS = {'install': install, 'uninstall': uninstall}


def main(argv=None, say=print):
    a = resolve(parser().parse_args(argv))
    a.say = say
    try:
        OPS[a.op](a)
    except (InstallError, OSError, subprocess.SubprocessError) as e:
        say('')
        say(f'Ошибка: {e}')
        return 1
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    sys.exit(main())
