"""
🚨 DETECTOR — Обнаружение капчи, бана, блокировок, IP-бана
Проверяет страницу на наличие антифрод-элементов.
Использует innerText вместо textContent чтобы НЕ ловить JS-код.
"""

from typing import Optional
from enum import Enum

from playwright.async_api import Page

from core.avito.selectors import AvitoSelectors


class ThreatType(Enum):
    """Типы угроз"""
    NONE = "none"
    CAPTCHA = "captcha"
    PHONE_VERIFY = "phone_verify"
    BLOCK = "block"
    SUSPICIOUS = "suspicious"
    RATE_LIMIT = "rate_limit"
    SESSION_EXPIRED = "session_expired"


class ThreatInfo:
    """Информация об угрозе"""

    def __init__(self, threat_type: ThreatType = ThreatType.NONE, details: str = ""):
        self.type = threat_type
        self.details = details
        self.is_safe = threat_type == ThreatType.NONE

    def __repr__(self):
        return f"ThreatInfo({self.type.value}, '{self.details}')"


async def _get_visible_text(page: Page) -> str:
    """
    Получить ТОЛЬКО видимый текст страницы.
    innerText НЕ включает содержимое <script> и <style> тегов.
    """
    try:
        return (await page.evaluate("() => document.body.innerText || ''")).lower()
    except Exception:
        return ""


async def check_threats(page: Page) -> ThreatInfo:
    """
    🚨 Проверить страницу на наличие угроз.
    Вызывается ПОСЛЕ каждой навигации.
    """
    try:
        # 1. Капча (только реальная — iframe или видимый текст)
        captcha = await _check_captcha(page)
        if captcha:
            return captcha

        # 2. IP-бан (НОВОЕ — приоритет перед обычной блокировкой)
        ip_block = await _check_ip_block(page)
        if ip_block:
            return ip_block

        # 3. Блокировка аккаунта
        block = await _check_block(page)
        if block:
            return block

        # 4. Подозрительная активность
        suspicious = await _check_suspicious(page)
        if suspicious:
            return suspicious

        # 5. Верификация телефона
        phone_verify = await _check_phone_verify(page)
        if phone_verify:
            return phone_verify

        # 6. Rate limit (403, 429)
        rate_limit = await _check_rate_limit(page)
        if rate_limit:
            return rate_limit

        # 7. Сессия истекла
        session_expired = await _check_session_expired(page)
        if session_expired:
            return session_expired

        return ThreatInfo(ThreatType.NONE)

    except Exception:
        return ThreatInfo(ThreatType.NONE)


async def _check_captcha(page: Page) -> Optional[ThreatInfo]:
    """Проверка капчи — только РЕАЛЬНЫЕ признаки"""
    try:
        # 1. iframe с капчей (самый надёжный)
        captcha_frame = await page.query_selector(AvitoSelectors.CAPTCHA_FRAME)
        if captcha_frame:
            return ThreatInfo(ThreatType.CAPTCHA, "Обнаружена капча (iframe)")

        # 2. Картинка капчи
        captcha_img = await page.query_selector(AvitoSelectors.CAPTCHA_IMAGE)
        if captcha_img:
            return ThreatInfo(ThreatType.CAPTCHA, "Обнаружена капча (image)")

        # 3. Поле ввода капчи
        captcha_input = await page.query_selector(AvitoSelectors.CAPTCHA_INPUT)
        if captcha_input:
            return ThreatInfo(ThreatType.CAPTCHA, "Обнаружена капча (input)")

        # 4. Видимый текст (НЕ JS-код!)
        visible_text = await _get_visible_text(page)
        captcha_phrases = [
            "я не робот",
            "i'm not a robot",
            "verify you are human",
            "введите код с картинки",
            "подтвердите что вы не робот",
        ]
        for phrase in captcha_phrases:
            if phrase in visible_text:
                return ThreatInfo(ThreatType.CAPTCHA, f"Текст капчи: '{phrase}'")

    except Exception:
        pass

    return None


async def _check_ip_block(page: Page) -> Optional[ThreatInfo]:
    """
    🆕 Проверка IP-бана от Avito.
    Фраза с экрана: "Доступ с вашего IP-адреса временно ограничен"
    """
    try:
        visible_text = await _get_visible_text(page)
        ip_block_phrases = [
            "доступ с вашего ip",
            "ip-адреса временно ограничен",
            "ваш ip заблокирован",
            "ваш ip-адрес заблокирован",
            "ip address has been",
            "ip address is blocked",
            "ip address is temporarily",
        ]
        for phrase in ip_block_phrases:
            if phrase in visible_text:
                return ThreatInfo(ThreatType.BLOCK, f"IP-бан Avito: '{phrase}'")

    except Exception:
        pass

    return None


async def _check_block(page: Page) -> Optional[ThreatInfo]:
    """Проверка блокировки аккаунта"""
    try:
        block_el = await page.query_selector(AvitoSelectors.BLOCK_MESSAGE)
        if block_el:
            text = await block_el.text_content() or "Блокировка"
            return ThreatInfo(ThreatType.BLOCK, text[:200])

        visible_text = await _get_visible_text(page)
        block_keywords = [
            "аккаунт заблокирован",
            "account blocked",
            "доступ ограничен",
            "нарушение правил",
        ]
        for keyword in block_keywords:
            if keyword in visible_text:
                return ThreatInfo(ThreatType.BLOCK, f"Текст блокировки: '{keyword}'")

    except Exception:
        pass

    return None


async def _check_suspicious(page: Page) -> Optional[ThreatInfo]:
    """Проверка подозрительной активности"""
    try:
        visible_text = await _get_visible_text(page)
        suspicious_keywords = [
            "подозрительная активность",
            "suspicious activity",
            "необычная активность",
            "слишком много запросов",
        ]
        for keyword in suspicious_keywords:
            if keyword in visible_text:
                return ThreatInfo(ThreatType.SUSPICIOUS, f"Подозрительная активность: '{keyword}'")

    except Exception:
        pass

    return None


async def _check_phone_verify(page: Page) -> Optional[ThreatInfo]:
    """Проверка запроса верификации телефона"""
    try:
        visible_text = await _get_visible_text(page)
        verify_keywords = [
            "подтвердите номер",
            "подтверждение телефона",
            "verify your phone",
        ]
        for keyword in verify_keywords:
            if keyword in visible_text:
                return ThreatInfo(ThreatType.PHONE_VERIFY, f"Требуется верификация: '{keyword}'")

    except Exception:
        pass

    return None


async def _check_rate_limit(page: Page) -> Optional[ThreatInfo]:
    """Проверка rate limit"""
    try:
        visible_text = await _get_visible_text(page)

        if "429" in visible_text[:500] or "too many" in visible_text[:500]:
            return ThreatInfo(ThreatType.RATE_LIMIT, "Rate limit (429)")

        if "403" in visible_text[:200] and "forbidden" in visible_text[:500]:
            return ThreatInfo(ThreatType.RATE_LIMIT, "Forbidden (403)")

    except Exception:
        pass

    return None


async def _check_session_expired(page: Page) -> Optional[ThreatInfo]:
    """Проверка истёкшей сессии"""
    try:
        url = page.url
        if "/login" in url and "avito.ru" in url:
            return ThreatInfo(ThreatType.SESSION_EXPIRED, "Redirect to login page")

    except Exception:
        pass

    return None