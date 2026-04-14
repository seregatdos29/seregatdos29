"""
🧪 PROXY CHECKER — Проверка работоспособности прокси
Поддержка HTTP и SOCKS5, параллельное тестирование.
"""

import asyncio
import time
from typing import Dict, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

import aiohttp
from aiohttp_socks import ProxyConnector

from config.settings import settings


# URL для проверки (возвращают IP)
_TEST_URLS = [
    "https://api.ipify.org?format=json",
    "https://httpbin.org/ip",
    "https://ifconfig.me/ip",
]


@dataclass
class ProxyCheckResult:
    """Результат проверки одного прокси"""
    working: bool = False
    ip_detected: str = ""
    latency_ms: int = 0
    error: str = ""
    checked_at: datetime = field(default_factory=datetime.now)


async def check_single_proxy(proxy_cfg: dict) -> ProxyCheckResult:
    """
    🧪 Проверить один прокси.
    Поддерживает http:// и socks5://
    """
    protocol = proxy_cfg.get("protocol", "http")
    host = proxy_cfg.get("host", "")
    port = proxy_cfg.get("port", 0)
    username = proxy_cfg.get("username", "")
    password = proxy_cfg.get("password", "")

    if not host or not port:
        return ProxyCheckResult(error="empty host/port")

    # Собрать URL прокси
    if username and password:
        proxy_url = f"{protocol}://{username}:{password}@{host}:{port}"
    else:
        proxy_url = f"{protocol}://{host}:{port}"

    # Попробовать каждый тестовый URL
    for test_url in _TEST_URLS:
        try:
            start = time.monotonic()

            # Для SOCKS5 используем специальный ко��нектор
            if protocol.startswith("socks"):
                connector = ProxyConnector.from_url(proxy_url)
                async with aiohttp.ClientSession(
                    connector=connector,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as session:
                    async with session.get(test_url) as resp:
                        latency = int((time.monotonic() - start) * 1000)
                        if resp.status == 200:
                            body = await resp.text()
                            ip = _extract_ip(body)
                            return ProxyCheckResult(
                                working=True,
                                ip_detected=ip,
                                latency_ms=latency,
                            )
            else:
                # HTTP/HTTPS прокси
                async with aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as session:
                    async with session.get(
                        test_url, proxy=proxy_url, ssl=False
                    ) as resp:
                        latency = int((time.monotonic() - start) * 1000)
                        if resp.status == 200:
                            body = await resp.text()
                            ip = _extract_ip(body)
                            return ProxyCheckResult(
                                working=True,
                                ip_detected=ip,
                                latency_ms=latency,
                            )

        except asyncio.TimeoutError:
            continue
        except Exception as e:
            last_error = str(e)[:200]
            continue

    return ProxyCheckResult(error=last_error if "last_error" in dir() else "all test URLs failed")


async def check_all_proxies(
    proxies: Dict[str, dict],
) -> Dict[str, ProxyCheckResult]:
    """
    🧪 Проверить все прокси параллельно.
    Возвращает {proxy_key: ProxyCheckResult}
    """
    tasks = {}
    for key, cfg in proxies.items():
        tasks[key] = asyncio.create_task(check_single_proxy(cfg))

    results = {}
    for key, task in tasks.items():
        results[key] = await task

    return results


def _extract_ip(body: str) -> str:
    """Извлечь IP из ответа"""
    body = body.strip()

    # JSON формат: {"origin": "1.2.3.4"} или {"ip": "1.2.3.4"}
    if body.startswith("{"):
        import json
        try:
            data = json.loads(body)
            return data.get("origin", data.get("ip", "")).split(",")[0].strip()
        except Exception:
            pass

    # Простой текст — сам IP
    if body.count(".") == 3 and len(body) < 20:
        return body

    return body[:50]