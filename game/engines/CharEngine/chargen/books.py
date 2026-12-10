# -*- coding: utf-8 -*-
"""
Коды книг: перечень кодов с названиями (`TITLES`) и разрезка поля `source` записи справочника на коды (`split`).
Хозяин — этот модуль: книги, которые можно выбрать в конструкторе (`refs.EDITIONS`, `Edition.books`), — его подмножество; движок и
сторожа справочников берут его через `chargen_module('books')` (`CharEngine` движок не импортирует).
"""

# Код книги → название: все коды, которыми справочники пишут `source`. Названия — как в шапке справочника рас.
TITLES = {'PHB': "Player's Handbook", 'DMG': "Dungeon Master's Guide", 'MM': 'Monster Manual',
          'VGM': "Volo's Guide to Monsters", 'TTP': 'The Tortle Package', 'XGE': "Xanathar's Guide to Everything",
          'MToF': "Mordenkainen's Tome of Foes", 'TCE': "Tasha's Cauldron of Everything",
          'FTD': "Fizban's Treasury of Dragons", 'EGW': "Explorer's Guide to Wildemount",
          'BGDA': "Baldur's Gate: Descent into Avernus", 'IDRF': 'Icewind Dale: Rime of the Frostmaiden',
          'JRC': 'Journeys through the Radiant Citadel', 'POTA': 'Princes of the Apocalypse', 'RMR': 'Dungeons & Dragons vs. Rick and Morty',
          'SDQ': 'Dragonlance: Shadow of the Dragon Queen', 'TOA': 'Tomb of Annihilation',
          'WDH': 'Waterdeep: Dragon Heist', 'WDMM': 'Waterdeep: Dungeon of the Mad Mage',
          # книги редакции 2024 (`refs.EDITIONS`): свои коды, у 2014 коды прежние
          'PHB24': "Player's Handbook (2024)", 'DMG24': "Dungeon Master's Guide (2024)",
          'MM24': 'Monster Manual (2024)'}


def split(source):
    """Коды книг строки `source` по порядку: «TTP, XGE» — две; пусто — []."""
    return [x.strip() for x in str(source or '').split(',') if x.strip()]
