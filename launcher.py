# core/browser/launcher.py
"""
core.browser.launcher — надёжный менеджер Playwright браузеров/контекстов.
Задача: запуск контекстов/страниц для аккаунтов, корректное закрытие всех ресурсов.
"""

from __future__ import annotations
import asyncio
from pathlib import Path
from typing import Dict, Optional, TYPE_CHECKING
from colorama import Fore, Style

from config.settings import settings

# Runtime import: если Playwright не установлен, оставляем None и обрабатываем это в runtime.
try:
    from playwright.async_api import async_playwright  # runtime API
except Exception:
    async_playwright = None  # type: ignore

# Импорты типов только для статической проверки — защищаемся через TYPE_CHECKING.
if TYPE_CHECKING:
    from playwright.async_api import Playwright, Browser, BrowserContext, Page


class BrowserLauncher:
    def __init__(self, logger, proxy_manager):
        self.logger = logger
        self.proxy_manager = proxy_manager

        self._pw: Optional["Playwright"] = None
        self._browser: Optional["Browser"] = None
        # contexts per account_id
        self._contexts: Dict[str, "BrowserContext"] = {}
        self._pages: Dict[str, "Page"] = {}
        self._user_dirs_base = Path("storage/sessions")
        self._user_dirs_base.mkdir(parents=True, exist_ok=True)

    async def initialize(self):
        if async_playwright is None:
            self.logger.error("browser_launcher", "playwright not installed", severity="CRITICAL")
            raise RuntimeError("playwright not available")

        # start playwright
        self._pw = await async_playwright().start()
        headless = getattr(settings, "headless", True)
        chromium = self._pw.chromium

        # safe retrieval of playwright args (use empty list if setting absent)
        pw_args = getattr(settings, "playwright_args", []) or []
        try:
            self._browser = await chromium.launch(headless=headless, args=pw_args)
        except TypeError:
            # some versions / environments may not accept args param — try without it
            try:
                self._browser = await chromium.launch(headless=headless)
            except Exception as e:
                self.logger.error("browser_launcher", f"cannot launch browser: {e}", severity="CRITICAL")
                raise
        self.logger.system("Playwright инициализирован")

    async def launch(self, account_id: str) -> Optional["Page"]:
        """
        Создать/вернуть страницу для аккаунта.
        Создаёт отдельный BrowserContext с отдельным userDataDir.
        """
        if not self._browser:
            await self.initialize()

        # return existing page if alive
        existing = self._pages.get(account_id)
        try:
            if existing and not existing.is_closed():
                return existing
        except Exception:
            pass

        # determine proxy for account
        proxy_cfg = self.proxy_manager.get_playwright_proxy(account_id)
        ctx_kwargs = {"viewport": getattr(settings, "default_viewport", {"width": 1366, "height": 768})}
        if proxy_cfg:
            ctx_kwargs["proxy"] = proxy_cfg

        # user data dir per account (optional)
        user_dir = self._user_dirs_base / account_id
        user_dir.mkdir(parents=True, exist_ok=True)

        # create context and page
        try:
            context = await self._browser.new_context(**ctx_kwargs)
            page = await context.new_page()
        except Exception:
            # fall back: try without proxy/context kwargs
            try:
                context = await self._browser.new_context()
                page = await context.new_page()
            except Exception as e:
                self.logger.error("browser_launcher", f"cannot create context/page: {e}")
                return None

        self._contexts[account_id] = context
        self._pages[account_id] = page

        # safe initialization (timeouts)
        try:
            nav_timeout = getattr(settings, "navigation_timeout_ms", None)
            action_timeout = getattr(settings, "action_timeout_ms", None)
            if nav_timeout:
                await page.set_default_navigation_timeout(nav_timeout)
            if action_timeout:
                await page.set_default_timeout(action_timeout)
        except Exception:
            pass

        self.logger.system(f"Браузер запущен: {account_id}")
        return page

    def get_page(self, account_id: str) -> Optional["Page"]:
        return self._pages.get(account_id)

    async def close(self, account_id: str):
        # close page and context for account
        try:
            page = self._pages.pop(account_id, None)
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
            ctx = self._contexts.pop(account_id, None)
            if ctx:
                try:
                    await ctx.close()
                except Exception:
                    pass
            self.logger.system(f"Closed browser context for {account_id}")
        except Exception:
            self.logger.error("browser_launcher", f"close error for {account_id}")

    async def close_all(self):
        """
        Close all contexts and browser, stop playwright.
        Ensures we await browser.close() and playwright.stop() to release subprocesses.
        """
        # close all pages/contexts
        for acc_id in list(self._pages.keys()):
            try:
                await self.close(acc_id)
            except Exception:
                pass

        # close browser
        try:
            if self._browser:
                try:
                    await self._browser.close()
                except Exception:
                    pass
                self._browser = None
        except Exception:
            pass

        # stop playwright
        try:
            if self._pw:
                try:
                    await self._pw.stop()
                except Exception:
                    pass
                self._pw = None
        except Exception:
            pass

        # small wait to let subprocesses die
        try:
            await asyncio.sleep(0.25)
        except Exception:
            pass

        self.logger.system("Playwright closed")

    async def reset_session(self, account_id: str):
        # Close context and remove any saved session data if used
        try:
            await self.close(account_id)
            user_dir = self._user_dirs_base / account_id
            # don't delete by default; if you want to reset remove directory contents (best-effort)
            for child in user_dir.glob("*"):
                try:
                    if child.is_file():
                        child.unlink()
                    else:
                        import shutil
                        shutil.rmtree(child, ignore_errors=True)
                except Exception:
                    pass
        except Exception:
            pass

    def get_fingerprint(self, account_id: str) -> dict:
        # Return a fingerprint object used elsewhere. Keep minimal; don't include bypass logic.
        return {
            "os": "windows",
            "viewport": getattr(settings, "default_viewport", {"width": 1366, "height": 768}),
            "tz": getattr(settings, "default_tz", "Europe/Moscow"),
            "user_agent": getattr(settings, "default_user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        }