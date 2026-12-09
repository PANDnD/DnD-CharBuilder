#!/bin/sh
# Конструктор на сайте на Synology DSM 7 без Docker (DS220j и другие модели без Container Manager): сервер сайта
# (`server.core:app`, без диска машины) на 127.0.0.1:8000 и Caddy перед ним (`Caddyfile` рядом: HTTPS на 8080/8443,
# роутер пробрасывает на них внешние 80 и 443). Срез лежит в общей папке `charbuilder` (/volume1/charbuilder/app),
# Python от uv и Caddy — в /volume1/charbuilder/python и bin (README среза, «Сайт на Synology NAS»). Запускается
# задачей DSM «Планировщик задач → Создать → Задача по событию → Пользовательский сценарий»: событие «Загрузка»,
# пользователь `charbuilder` (чтение этой папки, запись — только папки `CHAR_DATA`), команда
#   sh /volume1/charbuilder/app/game/engines/CharEngine/deploy/synology/charbuilder.sh
# Цикл поднимает процесс снова, если тот упал (как Restart=on-failure у службы systemd). Процессы принадлежат
# `charbuilder`, администратор без sudo их не остановит, поэтому новый выпуск (`update.sh` рядом) перезапускает сторож:
# раз в 30 с он сверяет app/.release-sha и при смене останавливает сервер и Caddy, циклы запускают новый код. Сам этот
# скрипт обновляется только перезагрузкой NAS или второй задачей DSM того же пользователя, без события, кнопкой
# «Выполнить»: та же команда с `restart` (сервер и Caddy выходят, циклы запускают их снова) или `stop` (циклы, сторож
# и процессы; затем задача «при загрузке» — «Выполнить»). Настройки — /volume1/charbuilder/env: `CHAR_DOMAIN` (имя
# сайта; нет — Caddy не запускается), `CHAR_DATA` (сертификаты и журнал Caddy), `CHAR_WORKERS=1`,
# `CHAR_CONCURRENCY=32` (один воркер — под 512 МБ памяти; Caddy держит к серверу соединений меньше мест —
# `CHAR_UPSTREAM`, три четверти), `CHARGEN_EDITIONS` — редакции правил, которые собирает сервер
# (по умолчанию `2014,2024`: на странице переключатель «Правила»; `2014` — только 2014, переключателя нет),
# `CHARGEN_RATE_LIMIT` — предел запросов с одного адреса «<разом>/<в минуту>» (по умолчанию `6/300`, `server.ratelimit`;
# пусто — без предела), `CHARGEN_STATS` — папка счёта активности (по умолчанию `$CHAR_DATA/stats`, `server.stats`;
# пусто — не считать; итог — батник разработки `Site stats.bat`).
ROOT=/volume1/charbuilder
APP=$ROOT/app/game/engines/CharEngine
LOG=/tmp/charbuilder.log
CHAR_WORKERS=1
CHAR_CONCURRENCY=32
CHAR_DOMAIN=
CHAR_DATA=/volume1/charbuilder-data
CHARGEN_EDITIONS=2014,2024
CHARGEN_RATE_LIMIT=6/300
[ -f "$ROOT/env" ] && . "$ROOT/env"
CHARGEN_STATS=${CHARGEN_STATS-$CHAR_DATA/stats}
# соединений Caddy к серверу — три четверти его мест (`Caddyfile`): лишние запросы ждут у Caddy, а не получают 503.
# Из того же `CHAR_CONCURRENCY` этого запуска: Caddy, перезапущенный сторожем с новым Caddyfile, не разойдётся с сервером
CHAR_UPSTREAM=$((CHAR_CONCURRENCY * 3 / 4))
export CHAR_DOMAIN CHAR_DATA CHARGEN_EDITIONS CHARGEN_RATE_LIMIT CHARGEN_STATS CHAR_UPSTREAM

alive() {
	# pid из файла /tmp/charbuilder-<имя>[.loop].pid жив и это наш процесс: после перезагрузки номер мог достаться
	# чужому
	f=/tmp/charbuilder-$1.pid
	[ -f "$f" ] && grep -q "$2" "/proc/$(cat "$f")/cmdline" 2>/dev/null
}

keep() {
	# цикл: процесс `$2…` под именем `$1`, упал — снова через 2 с; номера процесса и цикла — в /tmp
	name=$1
	shift
	(
		while :; do
			# заново на каждом круге: `update.sh` подменяет папку app, старая уходит в app.old
			cd "$APP" || exit 1
			"$@" &
			echo $! >"/tmp/charbuilder-$name.pid"
			wait $!
			echo "$(date '+%F %T') $name вышел с кодом $?, перезапуск"
			sleep 2
		done
	) </dev/null >>"$LOG" 2>&1 &
	echo $! >"/tmp/charbuilder-$name.loop.pid"
	echo "$name: цикл $!"
}

restart() {
	alive server uvicorn && kill "$(cat /tmp/charbuilder-server.pid)" && echo "сервер перезапускается"
	alive caddy caddy && kill "$(cat /tmp/charbuilder-caddy.pid)" && echo "Caddy перезапускается"
	return 0
}

watch_release() {
	# сторож выпуска: app/.release-sha сменился (`update.sh` пишет его последним) — перезапуск сервера и Caddy
	seen=$(cat "$ROOT/app/.release-sha" 2>/dev/null)
	while :; do
		sleep 30
		now=$(cat "$ROOT/app/.release-sha" 2>/dev/null)
		if [ -n "$now" ] && [ "$now" != "$seen" ]; then
			echo "$(date '+%F %T') выпуск $now"
			restart
			seen=$now
		fi
	done
}

case "$1" in
restart)
	restart
	exit 0 ;;
stop)
	alive watch.loop charbuilder.sh && kill "$(cat /tmp/charbuilder-watch.loop.pid)"
	rm -f /tmp/charbuilder-watch.loop.pid
	for n in server caddy; do
		alive "$n.loop" charbuilder.sh && kill "$(cat "/tmp/charbuilder-$n.loop.pid")"
		alive "$n" "$n" && kill "$(cat "/tmp/charbuilder-$n.pid")"
		rm -f "/tmp/charbuilder-$n.pid" "/tmp/charbuilder-$n.loop.pid"
	done
	echo "остановлен"
	exit 0 ;;
esac
cd "$APP" || exit 1
export PYTHONDONTWRITEBYTECODE=1
if alive server.loop charbuilder.sh; then
	echo "сервер уже запущен"
else
	keep server .venv/bin/python -m uvicorn server.core:app --host 127.0.0.1 --port 8000 --workers "$CHAR_WORKERS" \
		--limit-concurrency "$CHAR_CONCURRENCY" --no-server-header --no-access-log --timeout-keep-alive 150
fi
if [ -z "$CHAR_DOMAIN" ]; then
	echo "CHAR_DOMAIN не задан: Caddy не запущен"
elif alive caddy.loop charbuilder.sh; then
	echo "Caddy уже запущен"
else
	# сертификаты Caddy хранит в $XDG_DATA_HOME/caddy, настройки — в $XDG_CONFIG_HOME/caddy
	export XDG_DATA_HOME="$CHAR_DATA" XDG_CONFIG_HOME="$CHAR_DATA" HOME="$CHAR_DATA"
	keep caddy "$ROOT/bin/caddy" run --config deploy/synology/Caddyfile --adapter caddyfile
fi
if alive watch.loop charbuilder.sh; then
	echo "сторож выпуска уже запущен"
else
	watch_release </dev/null >>"$LOG" 2>&1 &
	echo $! >/tmp/charbuilder-watch.loop.pid
	echo "сторож выпуска: $!"
fi
