#!/bin/sh
# DnD-CharBuilder: удаление конструктора на Linux и macOS (на Windows — «uninstall_Windows.bat»). Лежит в папке install
# установки, корень установки — её родитель; на macOS его зовёт «uninstall_MacOS.command» рядом.
#
# Открывает окно удаления `update.installer_window` (вопрос, галочка про uv и Python, ход); первым аргументом
# `--silent` — без окна, ходом в терминале (`update.installer`; uv и Python — только с `--tools remove`). Остальные
# аргументы — их (`--target`, `--wait-pid` …). Python — окружения установки, без сети; окружения нет — от uv.
root=$(cd "$(dirname "$0")/.." && pwd) || exit 1
module=update.installer_window
if [ "$1" = --silent ]; then
  module=update.installer
  shift
fi
cd "$root/game/engines/CharEngine" || exit 1
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python -m "$module" uninstall "$@"
fi
for uv in "$(command -v uv 2>/dev/null)" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
  if [ -n "$uv" ] && [ -x "$uv" ]; then
    exec "$uv" run --no-project --python '>=3.14.1,<3.15' python -m "$module" uninstall "$@"
  fi
done
echo 'Ошибка: нет ни окружения установки, ни uv — удалите папку установки вручную.'
exit 1
