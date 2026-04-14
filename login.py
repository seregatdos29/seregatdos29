"""
🔐 LOGIN — Надёжная авторизация
Поддержка:
- проверка сохранённой сессии
- вход через SMS с ручным подтверждением

Принципы:
- успех только после подтверждённой авторизации
- редиректы и fallback не считаются авторизацией
- все этапы логируются предсказуемо
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from colorama import Fore, Style
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from core.avito.detector import ThreatType, check_threats
from core.avito.navigator import AvitoNavigator
from core.avito.selectors import AvitoSelectors, AvitoUrls
from core.browser.fingerprint import Fingerprint
from core.human.behavior import HumanBehavior


class LoginStage(str, Enum):
    INIT = "INIT"
    CHECK_SESSION = "CHECK_SESSION"
    OPEN_HOME = "OPEN_HOME"
    OPEN_LOGIN = "OPEN_LOGIN"
    CLICK_LOGIN = "CLICK_LOGIN"
    ENTER_PHONE = "ENTER_PHONE"
    SUBMIT_PHONE = "SUBMIT_PHONE"
    WAIT_SMS = "WAIT_SMS"
    VERIFY_AUTH = "VERIFY_AUTH"
    DONE = "DONE"
    FAILED = "FAILED"


@dataclass(slots=True)
class LoginResult:
    ok: bool
    stage: LoginStage
    message: str
    requires_user_action: bool = False


async def _safe_sleep(a: float, b: float | None = None) -> None:
    delay = a if b is None else random.uniform(a, b)
    if delay > 0:
        await asyncio.sleep(delay)


def _print_info(msg: str) -> None:
    print(f"  {Fore.CYAN}{msg}{Style.RESET_ALL}")


def _print_ok(msg: str) -> None:
    print(f"  {Fore.GREEN}✅ {msg}{Style.RESET_ALL}")


def _print_warn(msg: str) -> None:
    print(f"  {Fore.YELLOW}⚠️  {msg}{Style.RESET_ALL}")


def _print_err(msg: str) -> None:
    print(f"  {Fore.RED}❌ {msg}{Style.RESET_ALL}")


async def _log_action(logger, account_id: str, action: str, status: str) -> None:
    try:
        logger.action(account_id, action, status)
    except Exception:
        pass


async def _log_error(logger, account_id: str, message: str, severity: str = "MEDIUM") -> None:
    try:
        logger.error(account_id, message, severity=severity)
    except TypeError:
        try:
            logger.error(account_id, message)
        except Exception:
            pass
    except Exception:
        pass


async def _notify_safe(notifier, method_name: str, *args) -> None:
    if not notifier:
        return
    try:
        method = getattr(notifier, method_name, None)
        if method:
            asyncio.create_task(method(*args))
    except Exception:
        pass


async def _goto_soft(
    page: Page,
    url: str,
    *,
    timeout_ms: int = 12000,
) -> bool:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        return True
    except (PlaywrightTimeoutError, PlaywrightError):
        return False


async def _click_first_visible(
    page: Page,
    selectors: tuple[str, ...] | list[str],
    human: HumanBehavior | None = None,
    timeout_ms: int = 2200,
) -> bool:
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=timeout_ms):
                if human:
                    await human.click(page, selector)
                else:
                    await loc.click(timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


async def _type_into_first_visible(
    page: Page,
    selectors: tuple[str, ...] | list[str],
    value: str,
    human: HumanBehavior | None = None,
    timeout_ms: int = 2200,
) -> bool:
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=timeout_ms):
                if human and hasattr(human, "type_phone_number"):
                    await human.type_phone_number(page, selector, value)
                else:
                    await loc.fill("")
                    await loc.fill(value, timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


async def _page_text(page: Page) -> str:
    try:
        return ((await page.text_content("body")) or "").lower()
    except Exception:
        return ""


async def is_logged_in_strict(page: Page, navigator: AvitoNavigator) -> bool:
    """
    Строгая проверка авторизации.

    Условия успеха:
    1) navigator.is_logged_in(page) подтверждает вход
    2) профиль открывается как профиль, а не как логин
    3) на главной есть устойчивые признаки авторизованного состояния
    """
    try:
        if await navigator.is_logged_in(page):
            return True
    except Exception:
        pass

    try:
        ok = await _goto_soft(page, AvitoUrls.PROFILE, timeout_ms=12000)
        if ok:
            await _safe_sleep(0.5, 0.9)
            url = page.url.lower()
            text = await _page_text(page)
            if "/profile" in url and "/login" not in url:
                positive = (
                    "профиль",
                    "мои объявления",
                    "избранное",
                    "сообщения",
                    "настройки",
                    "кошелек",
                )
                if any(token in text for token in positive):
                    return True
    except Exception:
        pass

    try:
        ok = await _goto_soft(page, AvitoUrls.BASE, timeout_ms=12000)
        if ok:
            await _safe_sleep(0.4, 0.8)

            selectors = (
                '[data-marker="header/profile"]',
                'a[href*="/profile"]',
                'a[href*="/favorites"]',
                'a[href*="/messages"]',
            )

            for selector in selectors:
                try:
                    loc = page.locator(selector).first
                    if await loc.count() > 0 and await loc.is_visible(timeout=1000):
                        return True
                except Exception:
                    continue

            text = await _page_text(page)
            positive = ("избранное", "сообщения", "профиль", "мои объявления")
            negative = ("войти", "вход", "зарегистрироваться")

            if any(x in text for x in positive):
                return True

            if any(x in text for x in negative) and not any(x in text for x in positive):
                return False
    except Exception:
        pass

    return False


async def _check_threats_soft(page: Page) -> ThreatType | None:
    try:
        threat = await check_threats(page)
        if threat and not threat.is_safe:
            return threat.type
    except Exception:
        pass
    return None


async def login_with_session(
    page: Page,
    account_id: str,
    navigator: AvitoNavigator,
    logger,
) -> bool:
    """
    Проверка сохранённой сессии.
    """
    _print_info(f"🔐 Проверяю сохранённую сессию: {account_id}")

    try:
        threat = await navigator.goto(page, AvitoUrls.BASE, account_id, attempts=1, timeout_ms=15000)
    except Exception as e:
        threat = None
        await _log_error(logger, account_id, f"goto_home error: {e}")

    if threat and (not threat.is_safe) and threat.type == ThreatType.BLOCK:
        _print_err("Аккаунт/IP заблокирован")
        await _log_action(logger, account_id, "LOGIN_SESSION", "BLOCKED")
        return False

    is_logged = await is_logged_in_strict(page, navigator)
    if is_logged:
        _print_ok("Сессия подтверждена")
        await _log_action(logger, account_id, "LOGIN_SESSION", "SUCCESS")
        return True

    try:
        cookies = await page.context.cookies()
        avito_session_cookies = [
            c for c in cookies
            if "avito" in c.get("domain", "") and c.get("name") in {
                "sessid",
                "auth",
                "u",
                "buyer_laas_target_id",
                "buyer_local_priority_v2",
                "luri",
            }
        ]
        if len(avito_session_cookies) >= 2:
            ok = await _goto_soft(page, AvitoUrls.BASE, timeout_ms=9000)
            if ok:
                await _safe_sleep(0.4, 0.7)
                is_logged = await is_logged_in_strict(page, navigator)
                if is_logged:
                    _print_ok("Сессия подтверждена по cookies")
                    await _log_action(logger, account_id, "LOGIN_SESSION", "SUCCESS")
                    return True
    except Exception:
        pass

    _print_warn("Сессия не подтверждена — нужен новый вход")
    await _log_action(logger, account_id, "LOGIN_SESSION", "FAILED")
    return False


async def _open_login_flow(
    page: Page,
    navigator: AvitoNavigator,
    account_id: str,
    logger,
    human: HumanBehavior,
) -> LoginResult:
    """
    Открывает форму входа.
    """
    try:
        threat = await navigator.goto(page, AvitoUrls.BASE, account_id, attempts=1, timeout_ms=15000)
    except Exception as e:
        threat = None
        await _log_error(logger, account_id, f"goto_home error: {e}")

    if threat and threat.type == ThreatType.BLOCK:
        return LoginResult(False, LoginStage.OPEN_HOME, "Аккаунт/IP заблокирован")

    await _safe_sleep(0.8, 1.4)

    clicked = await _click_first_visible(
        page,
        (AvitoSelectors.LOGIN_BUTTON, AvitoSelectors.LOGIN_BUTTON_ALT),
        human=human,
    )
    if clicked:
        await _safe_sleep(1.0, 1.8)
        return LoginResult(True, LoginStage.CLICK_LOGIN, "Кнопка входа нажата")

    ok = await _goto_soft(page, AvitoUrls.LOGIN, timeout_ms=12000)
    if ok:
        await _safe_sleep(0.8, 1.2)
        return LoginResult(True, LoginStage.OPEN_LOGIN, "Страница входа открыта")

    return LoginResult(False, LoginStage.OPEN_LOGIN, "Не удалось открыть вход")


async def _enter_phone_and_submit(
    page: Page,
    phone: str,
    human: HumanBehavior,
) -> LoginResult:
    phone_entered = await _type_into_first_visible(
        page,
        (AvitoSelectors.LOGIN_PHONE_INPUT, AvitoSelectors.LOGIN_PHONE_ALT),
        phone,
        human=human,
    )
    if not phone_entered:
        return LoginResult(False, LoginStage.ENTER_PHONE, "Не найдено поле телефона")

    await _safe_sleep(0.8, 1.5)

    submitted = await _click_first_visible(
        page,
        (AvitoSelectors.LOGIN_SUBMIT, AvitoSelectors.LOGIN_SUBMIT_ALT),
        human=human,
    )

    if not submitted:
        return LoginResult(False, LoginStage.SUBMIT_PHONE, "Не найдена кнопка продолжения")

    await _safe_sleep(1.2, 2.0)
    return LoginResult(True, LoginStage.SUBMIT_PHONE, "Телефон отправлен")


async def login_with_sms(
    page: Page,
    account_id: str,
    phone: str,
    navigator: AvitoNavigator,
    logger,
    notifier=None,
    fp: Optional[Fingerprint] = None,
) -> bool:
    """
    Вход через SMS.
    """
    human = HumanBehavior(fp)

    _print_info(f"📱 Вход через SMS: {account_id}")
    print(f"  {Fore.YELLOW}📞 Телефон: {phone}{Style.RESET_ALL}")

    try:
        already_logged = await is_logged_in_strict(page, navigator)
        if already_logged:
            _print_ok("Аккаунт уже авторизован")
            await _log_action(logger, account_id, "LOGIN_SESSION", "SUCCESS")
            return True

        flow_result = await _open_login_flow(page, navigator, account_id, logger, human)
        if not flow_result.ok:
            _print_err(flow_result.message)
            await _log_error(logger, account_id, flow_result.message, severity="HIGH")
            return False

        _print_ok(flow_result.message)

        already_logged = await is_logged_in_strict(page, navigator)
        if already_logged:
            _print_ok("Аккаунт уже авторизован")
            await _log_action(logger, account_id, "LOGIN_SESSION", "SUCCESS")
            return True

        phone_result = await _enter_phone_and_submit(page, phone, human)
        if not phone_result.ok:
            _print_err(phone_result.message)
            await _log_error(logger, account_id, phone_result.message, severity="HIGH")

            already_logged = await is_logged_in_strict(page, navigator)
            if already_logged:
                _print_ok("Аккаунт уже авторизован")
                await _log_action(logger, account_id, "LOGIN_SESSION", "SUCCESS")
                return True

            return False

        _print_ok("Телефон введён и отправлен")

        threat_type = await _check_threats_soft(page)
        if threat_type == ThreatType.CAPTCHA:
            print(f"\n  {Fore.RED}🧩 КАПЧА! Решите её вручную в браузере.{Style.RESET_ALL}")
            await _notify_safe(notifier, "notify_captcha", account_id)

        print(f"\n  {Fore.LIGHTYELLOW_EX}{'=' * 50}{Style.RESET_ALL}")
        print(f"  {Fore.LIGHTYELLOW_EX}📱 ВВЕДИТЕ SMS КОД В БРАУЗЕРЕ{Style.RESET_ALL}")
        print(f"  {Fore.LIGHTYELLOW_EX}После ввода нажмите Enter здесь{Style.RESET_ALL}")
        print(f"  {Fore.LIGHTYELLOW_EX}{'=' * 50}{Style.RESET_ALL}\n")

        await _notify_safe(notifier, "notify_system", f"📱 {account_id}: ожидаю SMS код — введите в браузере")

        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: input(f"  {Fore.CYAN}>>> Нажмите Enter после ввода кода: {Style.RESET_ALL}"),
        )

        await _safe_sleep(1.2, 2.0)

        _print_info("🔍 Проверяю авторизацию...")
        is_logged = await is_logged_in_strict(page, navigator)

        if is_logged:
            _print_ok("АВТОРИЗАЦИЯ ПОДТВЕРЖДЕНА")
            await _log_action(logger, account_id, "LOGIN_SMS", "SUCCESS")
            await _notify_safe(notifier, "notify_login", account_id, "SUCCESS")
            return True

        _print_warn("Авторизация не подтверждена")
        print(f"  {Fore.YELLOW}💡 Если вы уже вошли вручную в браузере — нажмите Enter для повторной проверки{Style.RESET_ALL}\n")

        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: input(f"  {Fore.CYAN}>>> Нажмите Enter для повторной проверки: {Style.RESET_ALL}"),
        )

        await _safe_sleep(0.8, 1.5)

        is_logged = await is_logged_in_strict(page, navigator)
        if is_logged:
            _print_ok("АВТОРИЗАЦИЯ ПОДТВЕРЖДЕНА")
            await _log_action(logger, account_id, "LOGIN_MANUAL", "SUCCESS")
            return True

        _print_err("Авторизация не удалась")
        await _log_error(logger, account_id, "Login failed after SMS/manual check", severity="HIGH")
        await _notify_safe(notifier, "notify_login", account_id, "FAILED")
        return False

    except Exception as e:
        _print_err(f"Ошибка входа: {e}")
        await _log_error(logger, account_id, f"Login error: {e}", severity="CRITICAL")
        return False