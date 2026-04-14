"""
⌨️ KEYBOARD — СУПЕР МОЩНАЯ ПЕЧАТЬ ТЕКСТА КАК ЧЕЛОВЕК 2027
Переменная скорость, умные опечатки, ритм, усталость, bigram timing, паузы.
"""

import asyncio
import random
import time
from typing import Optional

from playwright.async_api import Page

from core.browser.fingerprint import Fingerprint
from config.settings import settings


class KeyboardEngine:
    """Внутренний движок клавиатуры с состоянием живого человека 2027"""
    def __init__(self, fp: Optional[Fingerprint] = None):
        self.fp = fp
        self.session_start = time.time()
        self.tiredness = 0.0          # 0.0 = свежий, 1.0 = устал
        self.last_key_time = self.session_start

    def update_state(self):
        """Обновляем усталость"""
        elapsed = time.time() - self.session_start
        self.tiredness = min(1.0, elapsed / 5400)  # усталость за ~1.5 часа


async def type_text(
    page: Page,
    selector: str,
    text: str,
    fp: Optional[Fingerprint] = None,
    make_typos: bool = True,
):
    """
    ⌨️ Напечатать текст «по-человечески» — максимальная версия 2027.
    - Адаптивная скорость с учётом усталости и времени суток
    - Умные опечатки с исправлением
    - Реалистичные паузы между буквами, словами и предложениями
    - Использование bigram_timings из fingerprint
    """
    engine = getattr(page, "_keyboard_engine", None)
    if not engine:
        engine = KeyboardEngine(fp)
        page._keyboard_engine = engine

    engine.update_state()
    speed_mult = fp.typing_speed if fp else 1.0
    min_speed = settings.typing_speed_min
    max_speed = settings.typing_speed_max

    # Клик по полю
    try:
        element = page.locator(selector).first
        await element.click()
        await asyncio.sleep(random.uniform(0.25, 0.65))

        await element.fill("")
        await asyncio.sleep(random.uniform(0.12, 0.38))
    except Exception:
        pass

    # Печатаем посимвольно
    for i, char in enumerate(text):
        engine.update_state()

        # Опечатка
        if make_typos and char.isalpha() and random.random() < (fp.typo_probability if fp else 0.05) * (1 + engine.tiredness * 1.4):
            wrong_char = _nearby_key(char)
            await page.keyboard.press(wrong_char)
            await asyncio.sleep(random.uniform(0.12, 0.35))

            # Исправление
            await page.keyboard.press("Backspace")
            await asyncio.sleep(random.uniform(0.15, 0.45))

        # Основной символ
        await page.keyboard.press(char)

        # Задержка между символами (очень реалистичная)
        if char == " ":
            delay = random.uniform(0.18, 0.45) * (1 + engine.tiredness * 0.8)
        elif char in ".,!?:;":
            delay = random.uniform(0.25, 0.65) * (1 + engine.tiredness * 0.6)
        elif char in "–—":
            delay = random.uniform(0.35, 0.75)
        else:
            # Используем bigram timing если есть
            if fp and fp.bigram_timings and i > 0:
                prev_char = text[i-1].lower()
                bigram = prev_char + char.lower()
                base_delay = fp.bigram_timings.get(bigram, 1.0 / random.uniform(min_speed, max_speed))
            else:
                base_delay = 1.0 / random.uniform(min_speed, max_speed)

            # Влияние усталости и естественности
            delay = base_delay / speed_mult * (1 + engine.tiredness * 0.9)

        await asyncio.sleep(delay)

    # Финальная пауза после всего текста
    await asyncio.sleep(random.uniform(0.4, 1.2))


async def type_phone(
    page: Page,
    selector: str,
    phone: str,
    fp: Optional[Fingerprint] = None,
):
    """Ввод телефона без опечаток, но с человеческой скоростью"""
    await type_text(page, selector, phone, fp=fp, make_typos=False)


def _nearby_key(char: str) -> str:
    """Улучшенная функция соседних клавиш"""
    keyboard_neighbors = {
        "q": "wae", "w": "qsed", "e": "wrdf", "r": "etfg",
        "t": "rygf", "y": "tuhg", "u": "yijh", "i": "uokj",
        "o": "iplk", "p": "ol",
        "a": "qwsz", "s": "wdxza", "d": "sefc", "f": "drgv",
        "g": "ftbh", "h": "gynj", "j": "hukm", "k": "jiol",
        "l": "kop",
        "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb",
        "b": "vghn", "n": "bhjm", "m": "njk",
        "й": "цфы", "ц": "йуыв", "у": "цкав", "к": "уеап",
        "е": "кнпр", "н": "егро", "г": "ншол", "ш": "гщлд",
        "щ": "шздж", "з": "щхжэ", "х": "зъэ",
        "ф": "йыяч", "ы": "цвяч", "в": "увчс", "а": "кпсм",
        "п": "ерми", "р": "ноит", "о": "глтб", "л": "шдбю",
        "д": "щжюэ", "ж": "здэ",
        "я": "фыч", "ч": "ывс", "с": "вам", "м": "апи",
        "и": "прт", "т": "роь", "ь": "олб", "б": "лдю",
        "ю": "джэ",
    }

    lower = char.lower()
    neighbors = keyboard_neighbors.get(lower, "")

    if neighbors:
        wrong = random.choice(neighbors)
        return wrong.upper() if char.isupper() else wrong

    return char