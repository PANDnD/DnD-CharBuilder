"""
Страница конструктора по любому адресу. Конструктор — одна страница, шаг в адресе после `#` (`/#race`); всё прочее в
пути для него лишнее. Неизвестный адрес, похожий на страницу (без расширения или `.html`: `/sdfsd`, `/race`, `/a/b/`),
получает ту же страницу, и она сама открывает шаг по адресу или первый (`route.svelte.js`). Страница `404.html`
сборки — только браузеру (запрос страницы, `Accept: text/html`) на адрес файла (`/x.php`, `/old.png`) и неизвестный
`/api/…` и `/assets/…`; запрос кода страницы и прочие получают 404 как есть, текстом ошибки.
"""
from pathlib import Path, PurePosixPath

from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
# ошибку бросает `StaticFiles` старлетта: `fastapi.HTTPException` — её наследник, её он не ловит
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse

# первые слова пути, которые страницей не бывают: ручки сервера и файлы сборки
NOT_PAGES = ("api", "assets")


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
        if is_page(scope["path"]):
            return await super().get_response("index.html", scope)
        if "text/html" in Headers(scope=scope).get("accept", ""):
            return FileResponse(Path(self.directory, "404.html"), status_code=404)
        raise HTTPException(status_code=404)
