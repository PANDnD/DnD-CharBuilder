"""
Страница конструктора по любому адресу. Конструктор — одна страница, шаг в адресе после `#` (`/#race`); всё прочее в
пути для него лишнее. Неизвестный адрес, похожий на страницу (без расширения или `.html`: `/sdfsd`, `/race`), получает
ту же страницу, и она сама открывает шаг по адресу или первый (`route.svelte.js`). Адреса страницы и сборки —
относительные (сервер движка отдаёт конструктор под путём `/char/`, обрезав его), поэтому адрес-страница глубже одного
слова (`/a/b/`, `/a/Раса.html`) — переадресация относительным адресом на последнее слово: на месте страница не нашла бы
своего кода. Страница `404.html` сборки — только браузеру (запрос страницы, `Accept: text/html`) на адрес файла
(`/x.php`, `/old.png`) и неизвестный `/api/…` и `/assets/…`, с `<base>` на папку конструктора; запрос кода страницы и
прочие получают 404 как есть, текстом ошибки.

Заголовки безопасности (`headers_for`) ставит сам сервер, а не прокси: так они едут во все места конструктора — `/char/`
сервера движка, сайт и локальную установку. Страница рисует лист `{@html}` (через `safeHtml` фронтенда), а лист бывает из
чужого архива кампании, и под `/char/` у страницы сессия «Моих кампаний»: `PAGE_CSP` пускает скрипты только свои, без
встроенных, и не даёт встроить страницу в чужую. Стили — и встроенные: `style=` разметки Svelte и `<style>` у `404.html`;
`base-uri 'self'` — `<base>` у `404.html` ставит сам сервер. Ответы `/api/` — данные: `DATA_CSP` не даёт им исполниться,
даже открытым отдельно.
"""
from pathlib import Path, PurePosixPath

from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
# ошибку бросает `StaticFiles` старлетта: `fastapi.HTTPException` — её наследник, её он не ловит
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse

# первые слова пути, которые страницей не бывают: ручки сервера и файлы сборки
NOT_PAGES = ("api", "assets")

PAGE_CSP = ("default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
            "connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
DATA_CSP = "default-src 'none'; sandbox"
# Referrer-Policy — `same-origin`, а не `no-referrer`: при `no-referrer` браузер шлёт на POST `fetch` того же адреса
# `Origin: null` (Fetch, «append a request Origin header»), а запись героя в кампанию из `/char/` (POST `/mine/api/…`)
# сервер движка проверяет по `Origin` (`dmserver/browser.post_refusal`); чужим сайтам адрес страницы не уходит и так
COMMON = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}
# заголовки ответа по виду: данные ручек `/api/` и всё прочее — страница, сборка, картинки, `404.html`
HEADERS = {"api": dict(COMMON, **{"Content-Security-Policy": DATA_CSP}),
           "page": dict(COMMON, **{"Content-Security-Policy": PAGE_CSP})}


def headers_for(path, content_type):
    """Заголовки безопасности ответа на путь `path` с типом `content_type` (докстринг модуля): ответ ручки `/api/` —
    `api`, прочее — `page`; страница `404.html` на неизвестный `/api/…` — тоже `page`, иначе её стиль не применится."""
    api = path.startswith("/api/") and not content_type.startswith("text/html")
    return HEADERS["api" if api else "page"]


def up(raw_path):
    """Относительный путь от папки адреса `raw_path` (байты пути запроса, как пришли) к папке конструктора: `/x` — '',
    `/assets/x.js` — '../', `/a/b/` — '../../'."""
    return "../" * (raw_path.count(b"/") - 1)


def to_page(raw_path, query):
    """Переадресация адреса-страницы глубже одного слова (`raw_path`, `query` — байты строки `?…`) на её последнее
    слово, относительным адресом с той же строкой; адрес в одно слово — None."""
    back = up(raw_path)
    if not back:
        return None
    word = next((w for w in reversed(raw_path.split(b"/")) if w), b"").decode("latin-1")
    return RedirectResponse(back + word + ("?" + query.decode("latin-1") if query else ""), status_code=307)


def is_page(path):
    """Адрес `path` (путь запроса) похож на страницу: не ручка и не сборка, последнее слово без расширения или `.html`."""
    words = [w for w in path.split("/") if w]
    if words and words[0] in NOT_PAGES:
        return False
    return not words or PurePosixPath(words[-1]).suffix in ("", ".html")


class Pages(StaticFiles):
    """Файлы сборки (`static/`): найденный — как есть, ненайденный — страница, `404.html` или 404 (докстринг модуля)."""

    async def get_response(self, path, scope):
        try:
            response = await super().get_response(path, scope)
            # в режиме `html` ненайденное — уже `404.html` с кодом 404: кому её отдать, решается ниже
            if response.status_code != 404:
                return response
        except HTTPException as e:
            if e.status_code != 404:
                raise
        raw = scope.get("raw_path") or scope["path"].encode("utf-8")
        if is_page(scope["path"]):
            return to_page(raw, scope.get("query_string", b"")) or await super().get_response("index.html", scope)
        if "text/html" in Headers(scope=scope).get("accept", ""):
            return self._not_found(raw)
        raise HTTPException(status_code=404)

    def _not_found(self, raw):
        """Страница `404.html` с `<base>` на папку конструктора (`up`): её ссылки относительные."""
        text = Path(self.directory, "404.html").read_text(encoding="utf-8")
        back = up(raw)
        if back:
            text = text.replace("<meta charset", '<base href="%s" />\n    <meta charset' % back, 1)
        return HTMLResponse(text, status_code=404)
