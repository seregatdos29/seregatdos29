"""
🎭 BEHAVIOR — СУПЕР МОЩНЫЙ КООРДИНАТОР ЧЕЛОВЕЧЕСКОГО ПОВЕДЕНИЯ 2027
Максимально реалистичная имитация живого человека.
Усталость, время суток, интерес, Markov-подобные переходы, адаптивные паузы.
"""

import asyncio
import random
import time
from typing import Optional
from datetime import datetime

from playwright.async_api import Page

from core.browser.fingerprint import Fingerprint
from core.human.mouse import move_mouse, click_element, random_mouse_movement
from core.human.keyboard import type_text, type_phone
from core.human.scroll import smooth_scroll, scroll_to_bottom, random_scroll


class HumanBehavior:
    """🎭 Максимально мощная имитация человеческого поведения 2027"""

    def __init__(self, fp: Optional[Fingerprint] = None):
        self.fp = fp
        self.session_start = time.time()
        self.last_action_time = self.session_start
        self.actions_count = 0
        self.tiredness = 0.0          # 0.0 = свежий, 1.0 = очень устал
        self.interest_level = 0.5     # текущий интерес к странице
        self.current_hour = datetime.now().hour

    def _update_state(self):
        """Обновляем внутреннее состояние человека"""
        elapsed = time.time() - self.session_start
        self.tiredness = min(1.0, elapsed / 7200)  # усталость растёт за 2 часа
        self.current_hour = datetime.now().hour
        self.actions_count += 1

    # ── Мышь ──────────────────────────────────────

    async def move_to(self, page: Page, x: int, y: int):
        await move_mouse(page, x, y, self.fp)

    async def click(self, page: Page, selector: str, double: bool = False):
        await click_element(page, selector, self.fp, double_click=double)

    # ── Клавиатура ────────────────────────────────

    async def type(self, page: Page, selector: str, text: str, typos: bool = True):
        await type_text(page, selector, text, self.fp, make_typos=typos)

    async def type_phone_number(self, page: Page, selector: str, phone: str):
        await type_phone(page, selector, phone, self.fp)

    # ── Скролл ────────────────────────────────────

    async def scroll(self, page: Page, distance: int = 500):
        await smooth_scroll(page, distance, self.fp)

    async def scroll_page(self, page: Page, max_scrolls: int = 12):
        await scroll_to_bottom(page, self.fp, max_scrolls)

    # ── Главные мощные методы поведения ─────────────

    async def idle_activity(self, page: Page, duration_seconds: float = 12):
        """Живая idle-активность с учётом усталости и времени суток"""
        self._update_state()
        elapsed = 0.0

        while elapsed < duration_seconds:
            self._update_state()

            # В зависимости от усталости и часа меняем веса
            if self.current_hour < 10 or self.current_hour > 22:  # утро/ночь
                weights = [25, 20, 40, 15]   # больше пауз
            else:
                weights = [35, 28, 25, 12]

            if self.tiredness > 0.7:
                weights = [20, 18, 50, 12]   # очень устал — много пауз

            action = random.choices(
                ["mouse_move", "scroll", "pause", "nothing"],
                weights=weights,
                k=1
            )[0]

            if action == "mouse_move":
                await random_mouse_movement(page, self.fp)
                pause = random.uniform(0.6, 2.8)

            elif action == "scroll":
                dist = random.randint(60, 380)
                await smooth_scroll(page, dist * (1 - self.tiredness * 0.4), self.fp)
                pause = random.uniform(1.2, 4.0)

            elif action == "pause":
                pause = random.uniform(2.5, 9.0)

            else:
                pause = random.uniform(0.8, 2.2)

            await asyncio.sleep(pause)
            elapsed += pause

    async def browse_page(self, page: Page, duration_seconds: float = 45):
        """Полноценный просмотр страницы как живой человек"""
        self._update_state()
        elapsed = 0.0
        scroll_count = 0

        while elapsed < duration_seconds:
            self._update_state()

            # Скролл вниз
            distance = random.randint(220, 720)
            await smooth_scroll(page, distance, self.fp)
            scroll_count += 1

            # Пауза на чтение (зависит от усталости и интереса)
            read_time = random.uniform(3.0, 11.0) * (1 + self.tiredness * 0.7)
            await asyncio.sleep(read_time)
            elapsed += read_time

            # Движение мыши
            if random.random() < (0.65 - self.tiredness * 0.3):
                await random_mouse_movement(page, self.fp)
                await asyncio.sleep(random.uniform(0.4, 1.6))
                elapsed += 1.2

            # Иногда скролл вверх
            if random.random() < 0.14:
                await smooth_scroll(page, -random.randint(120, 420), self.fp)
                await asyncio.sleep(random.uniform(1.5, 5.0))
                elapsed += 3.0

            # Долгая пауза если очень заинтересовался
            if random.random() < 0.11 - self.tiredness * 0.05:
                await asyncio.sleep(random.uniform(10.0, 28.0))
                elapsed += 18.0

            self.actions_count += 1

    async def inspect_images(self, page: Page, max_images: int = 7):
        """Просмотр галереи максимально по-человечески"""
        try:
            await asyncio.sleep(random.uniform(0.5, 1.4))

            for i in range(max_images):
                await asyncio.sleep(random.uniform(0.9, 3.8))
                try:
                    await page.keyboard.press("ArrowRight")
                except Exception:
                    try:
                        nxt = await page.query_selector(".gallery-next, .js-gallery-next, [data-marker*='next']")
                        if nxt:
                            await nxt.click()
                    except Exception:
                        pass

            await asyncio.sleep(random.uniform(0.6, 1.8))
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
        except Exception:
            pass

    async def pre_action_pause(self):
        """Пауза перед важным действием (человек думает)"""
        self._update_state()
        pause = random.uniform(0.7, 3.2) * (1 + self.tiredness * 0.9)
        await asyncio.sleep(pause)

    async def post_action_pause(self):
        """Пауза после действия"""
        self._update_state()
        await asyncio.sleep(random.uniform(0.5, 2.1))

    # ── Новые супер-мощные методы 2027 ─────────────────────────────

    async def random_human_action(self, page: Page):
        """Случайное живое действие для Alive Mode"""
        self._update_state()
        actions = ["scroll", "mouse", "pause", "deep_read", "click_something"]
        choice = random.choices(actions, weights=[30, 25, 20, 15, 10], k=1)[0]

        if choice == "scroll":
            await self.scroll(page, random.randint(150, 650))
        elif choice == "mouse":
            await random_mouse_movement(page, self.fp)
        elif choice == "pause":
            await asyncio.sleep(random.uniform(4, 15))
        elif choice == "deep_read":
            await asyncio.sleep(random.uniform(12, 35))
        elif choice == "click_something":
            try:
                await self.click(page, "a, button, [role='button'], [data-marker]", double=False)
            except Exception:
                pass

    async def simulate_interest(self, page: Page):
        """Имитация сильного интереса к странице"""
        self.interest_level = min(1.0, self.interest_level + 0.3)
        await self.browse_page(page, duration_seconds=random.uniform(25, 55))