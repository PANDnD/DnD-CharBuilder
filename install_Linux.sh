#!/bin/sh
# DnD-CharBuilder: установка и обновление конструктора на Linux и macOS (на Windows — «install_Windows.bat»). Лежит в
# корне среза; на macOS его зовёт «install_MacOS.command».
#
# Ставит uv, если его нет (официальный установщик astral.sh в ~/.local/bin, без правки PATH: путь установка
# записывает сама), и на Python от uv (выпущенный 3.14; нет — uv скачает) открывает окно установки
# `update.installer_window`; первым аргументом `--silent` — без окна, ходом в терминале (`update.installer`).
# Остальные аргументы — их (`--target`, `--no-desktop`, `--no-menu`, `--no-start`, `--auto`, `--wait-pid` …).
here=$(cd "$(dirname "$0")" && pwd) || exit 1
REQUEST='>=3.14.1,<3.15'
module=update.installer_window
if [ "$1" = --silent ]; then
  module=update.installer
  shift
fi

uv=''
for candidate in "$(command -v uv 2>/dev/null)" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
  if [ -n "$candidate" ] && [ -x "$candidate" ]; then uv=$candidate; break; fi
done
ours=''
if [ -z "$uv" ]; then
  echo '== uv: нет — ставлю (официальный установщик astral.sh)'
  if command -v curl >/dev/null 2>&1; then
    script=$(curl -LsSf https://astral.sh/uv/install.sh)
  elif command -v wget >/dev/null 2>&1; then
    script=$(wget -qO- https://astral.sh/uv/install.sh)
  else
    echo 'Ошибка: для установки uv нужен curl или wget.'
    exit 1
  fi
  printf '%s\n' "$script" | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh || {
    echo 'Ошибка: uv не встал.'
    exit 1
  }
  uv="$HOME/.local/bin/uv"
  ours='--uv-ours'
fi
# Версии Python, которые uv скачал раньше: что скачает сейчас (для самой установки и окружения), установка запишет
# своим и предложит удалить вместе с конструктором.
before=$("$uv" python list --only-installed --managed-python 3.14 2>/dev/null | awk '{print $1}' | tr '\n' ' ')
cd "$here/game/engines/CharEngine" || exit 1
exec "$uv" run --no-project --python "$REQUEST" python -m "$module" install --uv "$uv" $ours \
  --python-before "$before" --source "$here" "$@"
