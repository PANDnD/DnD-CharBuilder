# -*- coding: utf-8 -*-
"""
Ярлык окна-лаунчера на Linux и macOS (на Windows — `.lnk` из `install-common.ps1`). Только стандартная библиотека.

Linux — файл `.desktop` (меню программ — `~/.local/share/applications`, рабочий стол — по выбору); macOS — обёртка
`.app` (`~/Applications`, рабочий стол), внутри — sh, который запускает `python -m launcher` окружения установки.
Запасной ярлык того же вида — в корне установки (`spare_file`). Свой
ярлык узнаётся по метке с папкой установки: строка `X-DnD-CharBuilder-Target=` у `.desktop`, вторая строка
`# DnD-CharBuilder: <папка>` у sh обёртки. Чужой одноимённый не трогается.
"""
import os
import plistlib
import shlex
import shutil
import stat
import subprocess
from pathlib import Path

SHORTCUT_NAME = 'Конструктор персонажа PANDnD'
DESKTOP_FILE = 'dnd-charbuilder.desktop'        # имя файла `.desktop`: латиницей, как id программы у freedesktop
BUNDLE_ID = 'com.pandnd.dnd-charbuilder'
BUNDLE_EXE = 'DnD-CharBuilder'                  # sh внутри `.app/Contents/MacOS`
TARGET_KEY = 'X-DnD-CharBuilder-Target'
MARK = '# DnD-CharBuilder: '
ICON_PNG = 'launcher/art/200/logo.png'          # от папки конструктора
ICON_ICNS = 'launcher/icon.icns'


def shortcut_file(folder, mac):
    """Путь ярлыка в папке `folder`: `.app` на macOS, `.desktop` на Linux."""
    return Path(folder) / (f'{SHORTCUT_NAME}.app' if mac else DESKTOP_FILE)


def spare_file(target, mac):
    """
    Запасной ярлык в корне установки `target`: та же обёртка `.app` на macOS; на Linux — `.desktop` под видимым именем
    (файловый менеджер показывает имя файла; id программы ему не нужен: в меню он не регистрируется).
    """
    return shortcut_file(target, True) if mac else Path(target) / f'{SHORTCUT_NAME}.desktop'


def desktop_string(value):
    """Значение строкового ключа `.desktop`: обратная косая и переводы строк — экранированные."""
    return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace('\t', '\\t').replace('\r', '\\r')


def desktop_arg(value):
    """
    Аргумент `Exec=` `.desktop` по спецификации freedesktop: в кавычках, внутри `"` `` ` `` `$` `\\` — с обратной косой;
    затем экранирование строки (обратная косая ещё раз) и `%` → `%%`.
    """
    inner = ''.join('\\' + c if c in '"`$\\' else c for c in str(value))
    return desktop_string(f'"{inner}"').replace('%', '%%')


def desktop_entry(python, app, target):
    """Текст `.desktop` окна-лаунчера установки `target` (`python` — интерпретатор окружения, `app` — папка конструктора)."""
    lines = ['[Desktop Entry]', 'Type=Application', f'Name={SHORTCUT_NAME}',
             'Comment=DnD-CharBuilder: конструктор персонажа D&D',
             f'Exec={desktop_arg(python)} -m launcher', f'Path={desktop_string(app)}',
             f'Icon={desktop_string(Path(app) / ICON_PNG)}', 'Terminal=false', 'Categories=Game;',
             'StartupNotify=true', f'{TARGET_KEY}={desktop_string(target)}']
    return '\n'.join(lines) + '\n'


def bundle_script(python, app, target):
    """sh обёртки `.app`: метка установки второй строкой, запуск лаунчера в папке конструктора."""
    return (f'#!/bin/sh\n{MARK}{target}\n'
            f'cd {shlex.quote(str(app))} && exec {shlex.quote(str(python))} -m launcher\n')


def write_desktop_entry(path, python, app, target):
    """`.desktop` по пути `path`, исполняемый (иначе рабочий стол GNOME и KDE его не запустит); GNOME — ещё «доверенный»."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(desktop_entry(python, app, target), encoding='utf-8')
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if shutil.which('gio'):
        subprocess.run(['gio', 'set', str(path), 'metadata::trusted', 'true'], capture_output=True)


def write_bundle(path, python, app, target):
    """Обёртка `.app` по пути `path` (прежняя заменяется): Info.plist, sh в `MacOS`, значок `icon.icns`, если он есть."""
    if path.exists():
        shutil.rmtree(path)
    contents = path / 'Contents'
    (contents / 'MacOS').mkdir(parents=True)
    (contents / 'Resources').mkdir()
    info = {'CFBundleName': SHORTCUT_NAME, 'CFBundleDisplayName': SHORTCUT_NAME, 'CFBundleIdentifier': BUNDLE_ID,
            'CFBundleExecutable': BUNDLE_EXE, 'CFBundlePackageType': 'APPL', 'CFBundleIconFile': 'icon',
            'CFBundleShortVersionString': '1.0', 'NSHighResolutionCapable': True}
    with open(contents / 'Info.plist', 'wb') as f:
        plistlib.dump(info, f)
    exe = contents / 'MacOS' / BUNDLE_EXE
    exe.write_text(bundle_script(python, app, target), encoding='utf-8')
    exe.chmod(0o755)
    icon = Path(app) / ICON_ICNS
    if icon.is_file():
        shutil.copyfile(icon, contents / 'Resources' / 'icon.icns')


def kind(path, target):
    """Чей ярлык по пути `path`: `none` — нет; `ours` — на лаунчер установки `target`; `foreign` — чужой."""
    path = Path(path)
    if not path.exists():
        return 'none'
    if path.suffix == '.app':
        marker = path / 'Contents' / 'MacOS' / BUNDLE_EXE
        lines = read_lines(marker) if marker.is_file() else []
        return 'ours' if len(lines) > 1 and lines[1] == MARK + str(target) else 'foreign'
    return 'ours' if f'{TARGET_KEY}={desktop_string(target)}' in read_lines(path) else 'foreign'


def read_lines(path):
    """Строки текстового файла; не читается — пусто (тогда ярлык чужой)."""
    try:
        return Path(path).read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def update(path, want, python, app, target, mac, say=print):
    """
    Привести ярлык `path` к желаемому: нужен — создать (наш прежний заменяется); не нужен — убрать наш. Чужой не
    трогается. True — наш ярлык теперь есть.
    """
    found = kind(path, target)
    if found == 'foreign':
        say(f'  пропускаю {path}: там чужой файл с таким именем')
        return False
    if want:
        (write_bundle if mac else write_desktop_entry)(path, python, app, target)
        return True
    if found == 'ours':
        remove(path)
    return False


def remove(path):
    """Убрать ярлык: обёртку `.app` — папкой, `.desktop` — файлом."""
    if Path(path).is_dir():
        shutil.rmtree(path)
    else:
        os.remove(path)
