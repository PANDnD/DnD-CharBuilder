#!/bin/sh
# Обновление конструктора на сайте на Synology (`charbuilder.sh` рядом): последний выпуск среза DnD-CharBuilder с
# GitHub — в /volume1/charbuilder/app, окружение — `uv sync`. Запускает администратор NAS по SSH:
#   sh /volume1/charbuilder/app/game/engines/CharEngine/deploy/synology/update.sh [--force]
# Номер выпуска пишется в app/.release-sha последним: по нему сторож `charbuilder.sh` перезапускает сервер и Caddy
# (процессы пользователя `charbuilder`, администратор их без sudo не остановит). Прежний выпуск остаётся в app.old —
# для отката: `mv app app.bad && mv app.old app`. Тот же выпуск, что стоит, без `--force` не качается.
set -e
umask 022
ROOT=/volume1/charbuilder
REPO=PANDnD/DnD-CharBuilder
export PATH="$ROOT/bin:$PATH" UV_PYTHON_INSTALL_DIR="$ROOT/python" UV_CACHE_DIR="$ROOT/cache"
export UV_PYTHON_PREFERENCE=only-managed UV_COMPILE_BYTECODE=1
cd "$ROOT"

sha=$(curl -fsSL "https://api.github.com/repos/$REPO/commits/main" | sed -n 's/^  "sha": "\([0-9a-f]*\)".*/\1/p' | head -n 1)
[ -n "$sha" ] || { echo "не узнать последний выпуск $REPO"; exit 1; }
have=$(cat app/.release-sha 2>/dev/null || true)
if [ "$sha" = "$have" ] && [ "$1" != "--force" ]; then
	echo "уже стоит последний выпуск $sha"
	exit 0
fi

echo "выпуск $sha (стоял: ${have:-неизвестно})"
rm -rf app.new
mkdir app.new
curl -fsSL "https://github.com/$REPO/archive/$sha.tar.gz" | tar -xz -C app.new --strip-components=1
if [ ! -f app.new/game/engines/CharEngine/deploy/synology/charbuilder.sh ]; then
	# без него задача DSM «при загрузке» не поднимет сайт
	echo "в выпуске $sha нет deploy/synology/charbuilder.sh: не ставлю"
	rm -rf app.new
	exit 1
fi
rm -rf app.old
mv app app.old
mv app.new app
if ! (cd app/game/engines/CharEngine && uv sync --frozen --no-dev --quiet); then
	echo "uv sync не прошёл: возвращаю прежний выпуск"
	rm -rf app
	mv app.old app
	exit 1
fi
old_pid=$(cat /tmp/charbuilder-server.pid 2>/dev/null || true)
echo "$sha" >app/.release-sha

# сторож проверяет выпуск раз в 30 с: ждём новый процесс сервера и его ответ
i=0
while [ $i -lt 90 ]; do
	pid=$(cat /tmp/charbuilder-server.pid 2>/dev/null || true)
	if [ -n "$pid" ] && [ "$pid" != "$old_pid" ] && curl -fs -o /dev/null http://127.0.0.1:8000/api/ping; then
		echo "сервер перезапущен на выпуске $sha"
		exit 0
	fi
	sleep 1
	i=$((i + 1))
done
echo "выпуск $sha поставлен, но сервер не перезапустился за 90 с: журнал /tmp/charbuilder.log"
exit 1
