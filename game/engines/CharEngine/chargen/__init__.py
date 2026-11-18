# -*- coding: utf-8 -*-
"""
Ядро конструктора персонажа: рецепт героя → пять блоков листа.

Только стандартная библиотека: ядро зовут и веб-конструктор, и движок `dm` — всё на
Python 3.14, одной версии на движок, стол и конструктор. Правила — в полях `build`
справочников, здесь — только как их применить.
"""
from .build import build, build_without_stale
from .refs import Refs, RefError
from .update import update

__all__ = ['build', 'build_without_stale', 'update', 'Refs', 'RefError']
