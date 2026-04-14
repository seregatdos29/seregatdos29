"""
scroll.py

Стабильные утилиты скролла для Playwright:
- плавный скролл на дистанцию
- скролл до низа страницы
- скролл к элементу
- случайный скролл
- паттерны чтения страницы

Без завязки на антидетект или маскировку.
"""

from __future__ import annotations

import asyncio
import math
import random
import time
from dataclasses import dataclass
from typing import Any, Optional

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError


@dataclass(slots=True)
class ScrollProfile:
    scroll_speed: float = 1.0


@dataclass(slots=True)
class ScrollState:
    session_start: float
    last_scroll_time: float
    tiredness: float = 0.0
    interest_level: float = 0.5

    def update(self) -> None:
        now = time.time()
        elapsed = now - self.session_start
        self.tiredness = min(1.0, elapsed / 7200.0)
        self.interest_level = max(
            0.2,
            min(1.0, self.interest_level - 0.008 + random.uniform(-0.03, 0.05)),
        )
        self.last_scroll_time = now


def _coerce_profile(fp: Any | None) -> ScrollProfile:
    if fp is None:
        return ScrollProfile()

    if isinstance(fp, ScrollProfile):
        return fp

    if isinstance(fp, dict):
        return ScrollProfile(
            scroll_speed=float(fp.get("scroll_speed", 1.0)),
        )

    return ScrollProfile(
        scroll_speed=float(getattr(fp, "scroll_speed", 1.0)),
    )


def _get_state(page: Page) -> ScrollState:
    state = getattr(page, "_scroll_state", None)
    if state is None:
        now = time.time()
        state = ScrollState(session_start=now, last_scroll_time=now)
        setattr(page, "_scroll_state", state)
    return state


async def _safe_sleep(delay: float) -> None:
    if delay > 0:
        await asyncio.sleep(delay)


async def _safe_wheel(page: Page, delta_y: float) -> bool:
    try:
        await page.mouse.wheel(0, delta_y)
        return True
    except (PlaywrightError, RuntimeError):
        return False


async def smooth_scroll(
    page: Page,
    distance: int = 500,
    fp: Optional[Any] = None,
    *,
    min_steps: int = 10,
    max_steps: int = 22,
) -> bool:
    """
    Плавный скролл на заданную дистанцию.
    Возвращает True, если операция успешно выполнена.
    """
    if distance == 0:
        return True

    profile = _coerce_profile(fp)
    state = _get_state(page)
    state.update()

    fatigue = state.tiredness
    steps_low = max(2, min_steps)
    steps_high = max(steps_low, max_steps)

    num_steps = random.randint(steps_low, steps_high)
    if fatigue >= 0.6:
        num_steps += random.randint(2, 6)

    base_step = distance / num_steps

    for i in range(num_steps):
        t = (i + 1) / num_steps
        easing = math.sin(t * math.pi)
        current_step = base_step * (0.25 + easing * 0.75)
        current_step += random.uniform(-abs(base_step) * 0.12, abs(base_step) * 0.12)

        ok = await _safe_wheel(page, current_step)
        if not ok:
            return False

        delay = random.uniform(0.018, 0.085)
        delay = delay / max(profile.scroll_speed, 0.1)
        delay *= 1 + fatigue * 0.9
        await _safe_sleep(delay)

    await _safe_sleep(random.uniform(0.10, 0.35))
    return True


async def scroll_to_bottom(
    page: Page,
    fp: Optional[Any] = None,
    *,
    max_scrolls: int = 14,
    bottom_threshold: int = 120,
) -> bool:
    """
    Скроллит страницу вниз серией шагов, пока не достигнет конца
    или не исчерпает лимит попыток.
    """
    state = _get_state(page)

    for _ in range(max_scrolls):
        state.update()

        distance = random.randint(280, 780)
        ok = await smooth_scroll(page, distance, fp)
        if not ok:
            return False

        read_time = random.uniform(1.2, 4.5) * (1 + state.tiredness * 0.8)
        await _safe_sleep(read_time)

        try:
            at_bottom = await page.evaluate(
                f"""
                () => window.innerHeight + window.scrollY >=
                      document.body.scrollHeight - {int(bottom_threshold)}
                """
            )
        except (PlaywrightError, RuntimeError):
            return False

        if at_bottom:
            return True

        if random.random() < max(0.05, 0.18 - state.tiredness * 0.07):
            up_dist = random.randint(80, 240)
            ok = await smooth_scroll(page, -up_dist, fp)
            if not ok:
                return False
            await _safe_sleep(random.uniform(0.6, 1.8))

    return True


async def scroll_to_element(
    page: Page,
    selector: str,
    fp: Optional[Any] = None,
    *,
    align_offset_min: int = 80,
    align_offset_max: int = 220,
    timeout_ms: int = 5000,
) -> bool:
    """
    Плавно подводит страницу к элементу.
    """
    try:
        element = page.locator(selector).first
        await element.wait_for(state="attached", timeout=timeout_ms)
        box = await element.bounding_box()
        if not box:
            return False

        current_y = await page.evaluate("() => window.scrollY")
        offset = random.randint(align_offset_min, align_offset_max)
        target_y = box["y"] + current_y - offset
        distance = int(target_y - current_y)

        if abs(distance) < 60:
            return True

        return await smooth_scroll(page, distance, fp)

    except (PlaywrightTimeoutError, PlaywrightError, RuntimeError):
        return False


async def random_scroll(
    page: Page,
    fp: Optional[Any] = None,
    *,
    min_distance: int = 90,
    max_distance: int = 520,
) -> bool:
    """
    Случайный короткий скролл вверх или вниз.
    """
    direction = random.choices([1, 1, 1, -1], weights=[65, 65, 65, 35], k=1)[0]
    distance = random.randint(min_distance, max_distance) * direction
    return await smooth_scroll(page, distance, fp)


class ScrollController:
    """
    Нормальный объектный API поверх функций скролла.
    """

    def __init__(self, fp: Optional[Any] = None) -> None:
        self.fp = fp

    async def scroll(self, page: Page, distance: int = 500) -> bool:
        return await smooth_scroll(page, distance=distance, fp=self.fp)

    async def to_bottom(self, page: Page, max_scrolls: int = 14) -> bool:
        return await scroll_to_bottom(page, fp=self.fp, max_scrolls=max_scrolls)

    async def to_element(self, page: Page, selector: str) -> bool:
        return await scroll_to_element(page, selector=selector, fp=self.fp)

    async def random(self, page: Page) -> bool:
        return await random_scroll(page, fp=self.fp)

    async def read_mode(self, page: Page, duration_seconds: float = 25.0) -> bool:
        """
        Медленный режим чтения страницы.
        """
        deadline = time.monotonic() + max(1.0, duration_seconds)
        while time.monotonic() < deadline:
            distance = random.randint(140, 360)
            ok = await smooth_scroll(page, distance, self.fp, min_steps=8, max_steps=18)
            if not ok:
                return False
            await _safe_sleep(random.uniform(2.0, 6.0))
        return True

    async def pattern(self, page: Page) -> bool:
        """
        Несколько типовых паттернов прокрутки.
        """
        pattern = random.choice(["normal", "deep_read", "quick_scan", "backtrack"])

        if pattern == "normal":
            return await self.scroll(page, random.randint(200, 600))

        if pattern == "deep_read":
            ok = await self.scroll(page, random.randint(120, 320))
            if not ok:
                return False
            await _safe_sleep(random.uniform(4.0, 10.0))
            return True

        if pattern == "quick_scan":
            return await self.scroll(page, random.randint(400, 750))

        ok = await self.scroll(page, random.randint(120, 260))
        if not ok:
            return False
        await _safe_sleep(0.3)
        return await self.scroll(page, random.randint(-180, -60))