"""
🖱️ MOUSE — СУПЕР МОЩНОЕ ДВИЖЕНИЕ МЫШИ 2027
Максимально реалистичное человеческое движение.
Усталость, естественность, session mutation, overshoot, micro-corrections, time-of-day influence.
"""

import asyncio
import random
import math
import time
from typing import List, Tuple, Optional

from playwright.async_api import Page

from core.browser.fingerprint import Fingerprint


class MouseEngine:
    """Внутренний движок мыши с состоянием живого человека 2027"""
    def __init__(self, fp: Optional[Fingerprint] = None):
        self.fp = fp
        self.last_x = random.randint(150, 900)
        self.last_y = random.randint(120, 700)
        self.tiredness = 0.0          # 0.0 = свежий, 1.0 = устал
        self.naturalness = 0.95       # насколько естественно двигается мышь
        self.session_start = time.time()

    def update_state(self):
        """Обновляем усталость и естественность"""
        elapsed = time.time() - self.session_start
        self.tiredness = min(1.0, elapsed / 5400)  # усталость за ~1.5 часа
        self.naturalness = max(0.65, 0.95 - self.tiredness * 0.35)


def _bezier_curve(
    start: Tuple[float, float],
    end: Tuple[float, float],
    num_points: int = 38,
    curvature: float = 1.0,
    fatigue: float = 0.0,
    naturalness: float = 0.95
) -> List[Tuple[int, int]]:
    """Улучшенная кривая Безье с учётом усталости и естественности"""
    x0, y0 = start
    x3, y3 = end

    dist = math.sqrt((x3 - x0) ** 2 + (y3 - y0) ** 2)
    offset = dist * 0.28 * curvature * (1 + fatigue * 0.8)

    x1 = x0 + (x3 - x0) * random.uniform(0.18, 0.48) + random.uniform(-offset, offset)
    y1 = y0 + (y3 - y0) * random.uniform(0.08, 0.38) + random.uniform(-offset * 0.9, offset * 0.9)

    x2 = x0 + (x3 - x0) * random.uniform(0.52, 0.82) + random.uniform(-offset, offset)
    y2 = y0 + (y3 - y0) * random.uniform(0.62, 0.94) + random.uniform(-offset * 0.9, offset * 0.9)

    points = []
    for i in range(num_points + 1):
        t = i / num_points
        x = (1 - t)**3 * x0 + 3*(1 - t)**2 * t * x1 + 3*(1 - t)*t**2 * x2 + t**3 * x3
        y = (1 - t)**3 * y0 + 3*(1 - t)**2 * t * y1 + 3*(1 - t)*t**2 * y2 + t**3 * y3

        jitter = random.uniform(-1.2, 1.2) * (1 - naturalness) * 2.5
        points.append((int(x + jitter), int(y + jitter)))

    return points


def _ease_in_out(t: float) -> float:
    if t < 0.5:
        return 2 * t * t
    return -1 + (4 - 2 * t) * t


async def move_mouse(
    page: Page,
    target_x: int,
    target_y: int,
    fp: Optional[Fingerprint] = None,
):
    """Супер-реалистичное движение мыши 2027"""
    engine = getattr(page, "_mouse_engine", None)
    if not engine:
        engine = MouseEngine(fp)
        page._mouse_engine = engine

    engine.update_state()
    fatigue = engine.tiredness
    naturalness = engine.naturalness

    try:
        current = await page.evaluate("() => ({x: window._mouseX || 0, y: window._mouseY || 0})")
        start_x, start_y = current.get("x", engine.last_x), current.get("y", engine.last_y)
    except Exception:
        start_x, start_y = engine.last_x, engine.last_y

    dist = math.sqrt((target_x - start_x) ** 2 + (target_y - start_y) ** 2)
    num_points = max(22, min(72, int(dist / 6.8)))

    path = _bezier_curve(
        (start_x, start_y),
        (target_x, target_y),
        num_points=num_points,
        curvature=random.uniform(0.55, 1.75),
        fatigue=fatigue,
        naturalness=naturalness
    )

    speed_mult = fp.mouse_speed if fp else 1.0

    for i, (x, y) in enumerate(path):
        t = i / len(path)
        ease = _ease_in_out(t)

        base_delay = 0.0038 + (1 - ease) * 0.024
        delay = base_delay / speed_mult * (1 + fatigue * 1.1)

        jitter_x = x + random.gauss(0, fp.mouse_tremor if fp else 0.7)
        jitter_y = y + random.gauss(0, fp.mouse_tremor if fp else 0.7)

        await page.mouse.move(int(jitter_x), int(jitter_y))
        await asyncio.sleep(delay)

    if random.random() < (fp.overshoot_probability if fp else 0.22):
        overshoot_x = target_x + random.randint(-14, 14)
        overshoot_y = target_y + random.randint(-12, 12)
        await page.mouse.move(overshoot_x, overshoot_y)
        await asyncio.sleep(0.04)
        await page.mouse.move(target_x, target_y)

    engine.last_x, engine.last_y = target_x, target_y


async def click_element(
    page: Page,
    selector: str,
    fp: Optional[Fingerprint] = None,
    double_click: bool = False,
):
    offset_range = (fp.click_offset_range if fp else 3.5) * (1 + getattr(page, "_mouse_engine", MouseEngine()).tiredness * 0.6)

    try:
        element = page.locator(selector).first
        box = await element.bounding_box()

        if not box:
            await element.click()
            return

        center_x = box["x"] + box["width"] / 2
        center_y = box["y"] + box["height"] / 2

        click_x = center_x + random.uniform(-offset_range, offset_range)
        click_y = center_y + random.uniform(-offset_range, offset_range)

        click_x = max(box["x"] + 3, min(click_x, box["x"] + box["width"] - 3))
        click_y = max(box["y"] + 3, min(click_y, box["y"] + box["height"] - 3))

        await move_mouse(page, int(click_x), int(click_y), fp)

        await asyncio.sleep(random.uniform(0.07, 0.28))

        if double_click:
            await page.mouse.dblclick(click_x, click_y)
        else:
            await page.mouse.click(click_x, click_y)

        await asyncio.sleep(random.uniform(0.15, 0.55))

    except Exception:
        try:
            await page.locator(selector).first.click()
        except Exception:
            pass


async def random_mouse_movement(page: Page, fp: Optional[Fingerprint] = None):
    try:
        viewport = await page.evaluate("() => ({w: window.innerWidth, h: window.innerHeight})")
        x = random.randint(30, viewport.get("w", 1400) - 30)
        y = random.randint(30, viewport.get("h", 900) - 30)
        await move_mouse(page, x, y, fp)
    except Exception:
        pass