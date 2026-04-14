"""
🧭 NAVIGATOR — Навигация по Avito с защитой
Каждый переход проверяется на угрозы.
Автоматические паузы, retry, обработка ошибок.
"""

import asyncio
import random
import time
import urllib.parse
from typing import Optional
from pathlib import Path

from playwright.async_api import Page

from core.avito.selectors import AvitoSelectors, AvitoUrls
from core.avito.detector import check_threats, ThreatType, ThreatInfo
from core.human.behavior import HumanBehavior
from core.browser.fingerprint import Fingerprint
from config.settings import settings


class AvitoNavigator:
    """🧭 Безопасная навигация по Avito"""

    def __init__(self, logger, notifier=None, proxy_manager=None):
        self.logger = logger
        self.notifier = notifier
        self.proxy_manager = proxy_manager
        # directory for error artifacts
        self._errors_dir = Path(settings.project_root) / "storage" / "errors"
        self._errors_dir.mkdir(parents=True, exist_ok=True)

    async def goto(
        self,
        page: Page,
        url: str,
        account_id: str,
        fp: Optional[Fingerprint] = None,
        check_threats_after: bool = True,
        wait_after: float = 0,
        attempts: int = 2,
        timeout_ms: Optional[int] = None,
    ) -> ThreatInfo:
        """
        🧭 Надёжный переход с retry, threat detection, fallback.
        БЕЗ pre-warm (убран — экономит 8-15 сек на каждый переход).
        """
        # таймаут: по умолчанию 20 сек, максимум 25 сек
        if timeout_ms is None:
            timeout_ms = 20000
        else:
            timeout_ms = int(min(timeout_ms, 25000))

        last_exc = None

        for attempt in range(1, max(1, attempts) + 1):
            start_ts = time.time()
            try:
                # основной переход
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)

                # короткая пауза для рендера
                await asyncio.sleep(random.uniform(0.3, 0.7))

                # networkidle — быстро, не блокируем надолго
                try:
                    await page.wait_for_load_state("networkidle", timeout=4000)
                except Exception:
                    pass

                # закрыть попапы
                await self._dismiss_popups(page)

                # проверить HTTP статус
                status = None
                try:
                    if resp is not None and hasattr(resp, "status"):
                        status = resp.status
                except Exception:
                    status = None

                if status is not None and status >= 400:
                    raise Exception(f"http status {status}")

                # проверить реальный 404 (только точные фразы в title/h1)
                if await self._is_page_not_found(page):
                    try:
                        self.logger.warning(account_id, f"Navigation: real 404 page: {url}")
                    except Exception:
                        pass
                    raise Exception("page detected as not found")

                # детекция угроз
                threat = ThreatInfo()
                if check_threats_after:
                    try:
                        threat = await check_threats(page)
                    except Exception:
                        threat = ThreatInfo()

                    if not threat.is_safe:
                        # логируем
                        try:
                            self.logger.risk(
                                account_id,
                                "HIGH" if threat.type in (ThreatType.BLOCK, ThreatType.CAPTCHA) else "MEDIUM",
                                f"Угроза: {threat.type.value} — {threat.details}",
                            )
                        except Exception:
                            pass

                        # уведомляем
                        if self.notifier:
                            try:
                                if threat.type == ThreatType.CAPTCHA:
                                    asyncio.create_task(self.notifier.notify_captcha(account_id, threat.details))
                                elif threat.type == ThreatType.BLOCK:
                                    asyncio.create_task(self.notifier.notify_ban_detected(account_id, "block", threat.details))
                            except Exception:
                                pass

                        # если IP-бан — сообщить proxy_manager
                        if threat.type == ThreatType.BLOCK and self.proxy_manager:
                            ip_keywords = ["ip", "ip-адрес", "ip адрес"]
                            details_lower = (threat.details or "").lower()
                            if any(kw in details_lower for kw in ip_keywords):
                                try:
                                    self.proxy_manager.report_failure(account_id, f"IP blocked: {threat.details}")
                                except Exception:
                                    pass

                # успех
                elapsed = time.time() - start_ts
                try:
                    self.logger.action(account_id, "NAVIGATE", "SUCCESS", duration=elapsed, url=(url[:200] if url else ""))
                except Exception:
                    pass

                if wait_after > 0:
                    await asyncio.sleep(wait_after)
                else:
                    await asyncio.sleep(random.uniform(0.2, 0.7))
                return threat

            except Exception as e:
                last_exc = e
                elapsed = time.time() - start_ts
                try:
                    self.logger.error(account_id, f"Navigation attempt {attempt} error: {url} — {e} (took {elapsed:.1f}s)")
                except Exception:
                    pass

                # скриншот только на последней попытке
                if attempt == attempts:
                    await self._save_error_artifact(page, account_id, url)

                # короткий backoff
                await asyncio.sleep(min(1.0 + attempt * 0.5, 3.0))

        # все попытки провалились — fallback
        return await self._fallback_navigate(page, url, account_id, check_threats_after, timeout_ms)

    async def _fallback_navigate(self, page, url, account_id, check_threats_after, timeout_ms) -> ThreatInfo:
        """Fallback: попробовать категорию, потом главную"""
        try:
            parts = url.split("/")
            if len(parts) >= 4 and parts[3]:
                candidate = f"https://www.avito.ru/{parts[3]}"
                try:
                    self.logger.warning(account_id, f"Navigation: trying fallback to category {candidate}")
                except Exception:
                    pass
                try:
                    await page.goto(candidate, wait_until="domcontentloaded", timeout=timeout_ms)
                    await asyncio.sleep(random.uniform(0.5, 1.2))
                    await self._dismiss_popups(page)
                    if not await self._is_page_not_found(page):
                        threat = await check_threats(page) if check_threats_after else ThreatInfo()
                        try:
                            self.logger.action(account_id, "NAVIGATE_FALLBACK", "SUCCESS", url=candidate[:120])
                        except Exception:
                            pass
                        return threat
                except Exception as e:
                    try:
                        self.logger.error(account_id, f"Fallback category error: {e}")
                    except Exception:
                        pass

            # финальный fallback — главная
            try:
                self.logger.warning(account_id, f"Navigation: final fallback to {AvitoUrls.BASE}")
            except Exception:
                pass
            try:
                await page.goto(AvitoUrls.BASE, wait_until="domcontentloaded", timeout=timeout_ms)
                await asyncio.sleep(random.uniform(0.5, 1.2))
                await self._dismiss_popups(page)
                threat = await check_threats(page) if check_threats_after else ThreatInfo()
                try:
                    self.logger.action(account_id, "NAVIGATE_FALLBACK_MAIN", "SUCCESS", url=AvitoUrls.BASE)
                except Exception:
                    pass
                return threat
            except Exception as e:
                try:
                    self.logger.error(account_id, f"Final fallback error: {e}")
                except Exception:
                    pass
        except Exception:
            pass

        return ThreatInfo()

    async def _save_error_artifact(self, page, account_id, url):
        """Сохранить скриншот и HTML при ошибке навигации"""
        try:
            ts = int(time.time())
            screenshot_path = str(self._errors_dir / f"nav_err_{account_id}_{ts}.png")
            html_path = str(self._errors_dir / f"nav_err_{account_id}_{ts}.html")

            img_bytes = None
            try:
                img_bytes = await page.screenshot(full_page=False)
                with open(screenshot_path, "wb") as f:
                    f.write(img_bytes)
            except Exception:
                pass

            try:
                html = await page.content()
                with open(html_path, "w", encoding="utf-8") as fh:
                    fh.write(html)
            except Exception:
                pass

            if self.notifier and getattr(settings, "tg_notify_screenshots", True):
                try:
                    if img_bytes:
                        asyncio.create_task(self.notifier.notify_screenshot(image_bytes=img_bytes, caption=f"Navigation error: {url}"))
                    else:
                        asyncio.create_task(self.notifier.notify_screenshot(image_path=screenshot_path, caption=f"Navigation error: {url}"))
                except Exception:
                    pass
        except Exception:
            pass

    # ── Быстрые переходы ─────────────────────────

    async def goto_home(self, page: Page, account_id: str, fp=None) -> ThreatInfo:
        """🏠 На главную"""
        return await self.goto(page, AvitoUrls.BASE, account_id, fp)

    async def goto_profile(self, page: Page, account_id: str, fp=None) -> ThreatInfo:
        """👤 В профиль"""
        return await self.goto(page, AvitoUrls.PROFILE, account_id, fp)

    async def goto_messenger(self, page: Page, account_id: str, fp=None) -> ThreatInfo:
        """💬 В мессенджер"""
        return await self.goto(page, AvitoUrls.MESSENGER, account_id, fp)

    async def goto_category(self, page: Page, url: str, account_id: str, fp=None) -> ThreatInfo:
        """📂 В категорию"""
        return await self.goto(page, url, account_id, fp)

    async def is_logged_in(self, page: Page) -> bool:
        """✅ Проверить авторизован ли пользователь"""
        try:
            profile = await page.query_selector(AvitoSelectors.PROFILE_LINK)
            if profile:
                return True

            avatar = await page.query_selector(AvitoSelectors.PROFILE_AVATAR)
            if avatar:
                return True

            current_url = page.url
            if "/profile" in current_url and "/login" not in current_url:
                return True

            return False

        except Exception:
            return False

    async def search(
        self,
        page: Page,
        query: str,
        account_id: str,
        fp: Optional[Fingerprint] = None,
    ) -> ThreatInfo:
        """🔍 Поиск на Avito"""
        human = HumanBehavior(fp)

        try:
            await human.click(page, AvitoSelectors.SEARCH_INPUT)
            await asyncio.sleep(random.uniform(0.3, 0.8))

            await human.type(page, AvitoSelectors.SEARCH_INPUT, query, typos=False)
            await asyncio.sleep(random.uniform(0.5, 1.0))

            await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(2.0, 3.5))

            await self._dismiss_popups(page)

            threat = await check_threats(page)
            self.logger.action(account_id, "SEARCH", "SUCCESS", query=query)
            return threat

        except Exception as e:
            try:
                self.logger.error(account_id, f"Search error: {e}")
            except Exception:
                pass
            return ThreatInfo()

    async def click_listing(
        self,
        page: Page,
        index: int,
        account_id: str,
        fp: Optional[Fingerprint] = None,
    ) -> bool:
        """👆 Кликнуть по объявлению из списка и выполнить post-view поведение"""
        human = HumanBehavior(fp)
        try:
            items = page.locator(AvitoSelectors.LISTING_ITEM)
            count = await items.count()

            if count == 0:
                return False

            if index >= count:
                index = count - 1

            item = items.nth(index)
            link = item.locator("a").first

            # Скролл к элементу
            await item.scroll_into_view_if_needed()
            await asyncio.sleep(random.uniform(0.3, 0.8))

            # Клик
            box = await link.bounding_box()
            if box:
                from core.human.mouse import move_mouse
                await move_mouse(
                    page,
                    int(box["x"] + box["width"] / 2 + random.uniform(-5, 5)),
                    int(box["y"] + box["height"] / 2 + random.uniform(-3, 3)),
                    fp,
                )
                await asyncio.sleep(random.uniform(0.1, 0.3))
                await page.mouse.click(
                    box["x"] + box["width"] / 2,
                    box["y"] + box["height"] / 2,
                )
            else:
                await link.click()

            # Подождём загрузки объявления
            await asyncio.sleep(random.uniform(2.0, 4.0))

            # Имитируем поведение покупателя
            await human.browse_page(page, duration_seconds=random.uniform(8, 25))

            # Попытаться открыть галерею и пролистать фото
            try:
                opened = await self.open_gallery(page, account_id)
                if opened:
                    for _ in range(random.randint(1, 4)):
                        await asyncio.sleep(random.uniform(1.0, 3.0))
                        await self.next_photo(page)
                    try:
                        await page.keyboard.press("Escape")
                    except Exception:
                        pass
            except Exception:
                pass

            # редкие действия: добавить в избранное
            if random.random() < 0.08:
                try:
                    await self.add_to_favorites(page, account_id, fp)
                except Exception:
                    pass

            # иногда перейти по похожим объявлениям
            if random.random() < 0.25:
                try:
                    clicked = await self.click_similar_listing(page, account_id, fp)
                    if clicked:
                        await human.browse_page(page, duration_seconds=random.uniform(6, 18))
                        await self.go_back(page, account_id)
                except Exception:
                    pass

            self.logger.action(account_id, "CLICK_LISTING", "SUCCESS", index=index)
            return True

        except Exception as e:
            try:
                self.logger.error(account_id, f"Click listing error: {e}")
            except Exception:
                pass
            return False

    async def click_similar_listing(self, page, account_id: str, fp: Optional[Fingerprint] = None) -> bool:
        """Попытаться кликнуть похожее объявление"""
        try:
            similar_items = page.locator(AvitoSelectors.LISTING_ITEM)
            count = await similar_items.count()
            if count == 0:
                return False
            idx = random.randint(0, min(4, count - 1))
            item = similar_items.nth(idx)
            await item.scroll_into_view_if_needed()
            await asyncio.sleep(random.uniform(0.3, 0.8))
            link = item.locator("a").first
            box = await link.bounding_box()
            if box:
                await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            else:
                await link.click()
            await asyncio.sleep(random.uniform(2.0, 4.0))
            self.logger.action(account_id, "CLICK_SIMILAR", "SUCCESS", index=idx)
            return True
        except Exception as e:
            try:
                self.logger.error(account_id, f"click_similar_listing error: {e}")
            except Exception:
                pass
            return False

    async def add_to_favorites(self, page: Page, account_id: str, fp: Optional[Fingerprint] = None) -> bool:
        """Нажать кнопку 'в избранное'"""
        try:
            btn = await page.query_selector(AvitoSelectors.AD_FAVORITE_BUTTON)
            if not btn:
                btn = await page.query_selector("[data-marker='favorite-button'], .favorite-btn")
            if btn:
                await btn.click()
                await asyncio.sleep(random.uniform(0.6, 1.5))
                self.logger.action(account_id, "FAVORITE", "SUCCESS")
                return True
            return False
        except Exception as e:
            try:
                self.logger.error(account_id, f"add_to_favorites error: {e}")
            except Exception:
                pass
            return False

    async def open_gallery(self, page: Page, account_id: str) -> bool:
        """Попытаться открыть галерею фотографий"""
        try:
            photo = await page.query_selector(AvitoSelectors.AD_PHOTOS)
            if photo:
                await photo.click()
                await asyncio.sleep(random.uniform(0.8, 1.5))
                return True
            main_img = await page.query_selector(AvitoSelectors.LISTING_IMAGE)
            if main_img:
                await main_img.click()
                await asyncio.sleep(random.uniform(0.8, 1.5))
                return True
            return False
        except Exception as e:
            try:
                self.logger.error(account_id, f"open_gallery error: {e}")
            except Exception:
                pass
            return False

    async def next_photo(self, page: Page) -> bool:
        """Перейти к следующему фото"""
        try:
            await page.keyboard.press("ArrowRight")
            await asyncio.sleep(random.uniform(0.3, 0.9))
            return True
        except Exception:
            try:
                nxt = await page.query_selector(".gallery-next, .js-gallery-next")
                if nxt:
                    await nxt.click()
                    await asyncio.sleep(random.uniform(0.3, 0.9))
                    return True
            except Exception:
                pass
            return False

    async def go_back(self, page: Page, account_id: str):
        """⬅️ Назад"""
        try:
            await page.go_back(wait_until="domcontentloaded")
            await asyncio.sleep(random.uniform(1.5, 3.0))
        except Exception:
            pass

    async def _dismiss_popups(self, page: Page):
        """Закрыть попапы/баннеры"""
        try:
            cookie_btn = await page.query_selector(AvitoSelectors.COOKIE_ACCEPT)
            if cookie_btn:
                try:
                    await cookie_btn.click()
                except Exception:
                    try:
                        await page.evaluate("el => el.click()", cookie_btn)
                    except Exception:
                        pass
                await asyncio.sleep(0.3)

            close_btn = await page.query_selector(AvitoSelectors.POPUP_CLOSE)
            if close_btn:
                try:
                    await close_btn.click()
                except Exception:
                    try:
                        await page.evaluate("el => el.click()", close_btn)
                    except Exception:
                        pass
                await asyncio.sleep(0.2)
        except Exception:
            pass

    async def _is_page_not_found(self, page: Page) -> bool:
        """
        Проверка РЕАЛЬНОЙ 404 страницы.
        ТОЛЬКО точные фразы в <title> или <h1>.
        НЕ проверяем body text (слишком много ложных срабатываний).
        НЕ проверяем BLOCK_MESSAGE (это делает detector.py).
        """
        try:
            # 1. Проверяем title
            try:
                title = (await page.title()).lower()
                title_404_phrases = [
                    "такой страницы не существует",
                    "страница не найдена",
                    "page not found",
                ]
                for ph in title_404_phrases:
                    if ph in title:
                        return True
            except Exception:
                pass

            # 2. Проверяем h1
            try:
                h1_elements = await page.query_selector_all("h1")
                for h1 in h1_elements:
                    try:
                        h1_text = ((await h1.inner_text()) or "").lower().strip()
                        h1_404_phrases = [
                            "такой страницы не существует",
                            "страница не найдена",
                            "объявление удалено",
                            "объявление снято с публикации",
                        ]
                        for ph in h1_404_phrases:
                            if ph in h1_text:
                                return True
                    except Exception:
                        pass
            except Exception:
                pass

            return False
        except Exception:
            return False