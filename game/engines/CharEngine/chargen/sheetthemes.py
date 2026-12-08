# -*- coding: utf-8 -*-
"""
Темы листа героя: набор `system/templates/sheet-themes.json` (хозяин — он; не в бланке `templates/sheet/` — `campaign`
бланк копирует в каждое приключение). Тема — {id, name, dark, light}: 14 цветов `meta.theme` в тёмном и светлом
вариантах. Рецепт называет тему полем `theme`; сборка кладёт в `meta.theme` листа тёмный вариант (стол тёмный,
`Sheet._sheet_theme`), страница конструктора при светлой схеме показывает светлый (каталог сервера). Тёмный вариант
первой темы — тема бланка (`meta.json`): в наборе его нет, ставит `themes`.
"""
import functools

from .refs import installed, load_json


@functools.cache
def _set():
    """Темы набора как в файле, один раз на процесс."""
    return load_json(installed('system', 'templates', 'sheet-themes.json'))['themes']


def themes(refs):
    """Темы листа по порядку набора, у первой `dark` — тема бланка `refs.blank` (новые записи, набор не меняется)."""
    out = [dict(t) for t in _set()]
    out[0]['dark'] = refs.blank['meta']['theme']
    return out


def dark(refs, theme_id):
    """Тёмный вариант темы `theme_id` или None — такой темы нет."""
    return next((t['dark'] for t in themes(refs) if t['id'] == theme_id), None)
