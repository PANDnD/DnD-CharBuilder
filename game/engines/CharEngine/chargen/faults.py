# -*- coding: utf-8 -*-
"""
Ошибка сборки — запись `Fault`: где, что и чем место названо в строке. Кладёт её одна функция сборки
(`Faults.put_faults`), строку людям (`dm char`, командная строка, отказы сервера) собирает `str(запись)`, вид для
страницы — `Fault.record`. Текст ошибки никто не разбирает.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Fault:
    """
    `paths` — места ошибки: путь выбора (`запись[@ур]#…`) или поля рецепта (`order`, `order/<i>`, `tomes/<i>`); места в
    рецепте нет (битая запись справочника) — пусто. `text` — что не так, без путей: страница ставит его к месту и
    называет выбор сама. `where` — чем место названо в строке людям перед текстом: None — путями, '' — ничем (место
    называет сам текст). `same` — тот же текст без пометок места и номеров вещей (`slots.base_name`): тождество ошибки
    вещи до и после правки снаряжения (`key`); None — сам текст.
    """
    text: str
    paths: tuple = ()
    where: str | None = None
    same: str | None = None

    def __str__(self):
        where = ' и '.join(self.paths) if self.where is None else self.where
        return '%s: %s' % (where, self.text) if where else self.text

    @property
    def key(self):
        """Тождество ошибки: места и текст без пометок и номеров вещей (`same`)."""
        return self.paths, self.text if self.same is None else self.same

    def record(self):
        """Запись для страницы: {paths, text}."""
        return {'paths': list(self.paths), 'text': self.text}


class Faults:
    """Примесь сборки: ошибки (`errors_`) кладутся только здесь."""

    def put_faults(self, faults):
        """Записи `faults` — в ошибки сборки."""
        self.errors_ += faults

    def fault(self, text, *paths, where=None, once=False):
        """Ошибка сборки: текст, места и чем место названо в строке (поля `Fault`); `once` — если такой ещё нет."""
        x = Fault(text, paths, where)
        if not (once and x in self.errors_):
            self.put_faults([x])
