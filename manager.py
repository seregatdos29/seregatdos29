"""
🌐 PROXY MANAGER — Главный менеджер прокси
Объединяет checker + rotator, предоставляет единый интерфейс.
Health-check в фоне, автопереключение при падении.
"""

import asyncio
from typing import Dict, Optional, List
from datetime import datetime
from colorama import Fore, Style

from config.settings import settings
from core.proxy.checker import check_single_proxy, check_all_proxies, ProxyCheckResult
from core.proxy.rotator import ProxyRotator


class ProxyManager:
    """🌐 Единый менеджер прокси"""

    def __init__(self, logger, notifier=None):
        self.logger = logger
        self.notifier = notifier

        # Прокси из конфига
        self._proxies: Dict[str, dict] = dict(settings.proxies)

        # Результаты проверок
        self._check_results: Dict[str, ProxyCheckResult] = {}

        # Ротатор
        self.rotator = ProxyRotator()

        # Фоновая задача health-check
        self._health_task: Optional[asyncio.Task] = None
        self._health_running = False

    # ──────────────────────────────────────────────
    #  ИНИЦИАЛИЗАЦИЯ
    # ──────────────────────────────────────────────

    async def initialize(self) -> bool:
        """
        🚀 Полная инициализация:
        1. Проверить все прокси
        2. Привязать к аккаунтам
        """
        print(f"\n{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'🌐 ИНИЦИАЛИЗАЦИЯ ПРОКСИ':^60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")

        if not self._proxies:
            print(f"  {Fore.RED}❌ Прокси не найдены в .env{Style.RESET_ALL}\n")
            self.logger.error("proxy_manager", "Прокси не найдены в .env", severity="CRITICAL")
            return False

        # 1. Показать загруженные
        for key, cfg in self._proxies.items():
            host = cfg.get("host", "?")
            port = cfg.get("port", "?")
            proto = cfg.get("protocol", "http")
            print(f"  {Fore.YELLOW}📡 {key}: {proto}://{host}:{port}{Style.RESET_ALL}")

        print()

        # 2. Проверить все параллельно
        print(f"  {Fore.CYAN}🧪 Тестирование...{Style.RESET_ALL}\n")
        try:
            self._check_results = await check_all_proxies(self._proxies)
        except Exception as e:
            self.logger.error("proxy_manager", f"check_all_proxies failed: {e}", severity="CRITICAL")
            return False

        working_keys = []
        for key, result in self._check_results.items():
            cfg = self._proxies[key]
            host = cfg.get("host", "?")

            if result.working:
                print(
                    f"  {Fore.GREEN}✅ {key}: {host} → IP: {result.ip_detected} "
                    f"({result.latency_ms}ms){Style.RESET_ALL}"
                )
                working_keys.append(key)
                self.logger.proxy(key, f"OK — IP: {result.ip_detected}, {result.latency_ms}ms", status="OK")
            else:
                print(
                    f"  {Fore.RED}❌ {key}: {host} → {result.error[:60]}{Style.RESET_ALL}"
                )
                self.logger.proxy(key, f"FAIL — {result.error[:100]}", status="FAIL")

                # Telegram уведомление
                if self.notifier:
                    try:
                        asyncio.create_task(
                            self.notifier.notify_proxy_down(key, host, result.error)
                        )
                    except Exception:
                        pass

        print()

        if not working_keys:
            print(f"  {Fore.RED}🚨 НИ ОДИН ПРОКСИ НЕ РАБОТАЕТ!{Style.RESET_ALL}")
            print(f"  {Fore.RED}   Проверьте .env и прокси-серверы.{Style.RESET_ALL}\n")
            self.logger.error("proxy_manager", "Ни один прокси не работает", severity="CRITICAL")
            return False

        # 3. Привязать прокси к аккаунтам
        account_ids = sorted(settings.accounts.keys())
        self.rotator.auto_bind(account_ids, working_keys)

        print(f"  {Fore.CYAN}🔗 Привязка прокси → аккаунты:{Style.RESET_ALL}")
        for acc_id, proxy_key in self.rotator.bindings.items():
            cfg = self._proxies[proxy_key]
            res = self._check_results.get(proxy_key)
            ip = res.ip_detected if res and res.working else "?"
            print(f"    {acc_id} → {proxy_key} (IP: {ip})")

        print(f"\n  {Fore.GREEN}✅ Прокси готовы: {len(working_keys)}/{len(self._proxies)}{Style.RESET_ALL}\n")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")

        self.logger.system(f"Прокси готовы: {len(working_keys)}/{len(self._proxies)}")

        return True

    # ──────────────────────────────────────────────
    #  ПОЛУЧЕНИЕ ПРОКСИ
    # ──────────────────────────────────────────────

    def get_for_account(self, account_id: str) -> Optional[dict]:
        proxy_key = self.rotator.get_binding(account_id)
        if not proxy_key:
            return None

        cfg = self._proxies.get(proxy_key)
        if not cfg:
            return None

        result = self._check_results.get(proxy_key)
        if result and not result.working:
            working_keys = self.get_working_keys()
            new_key = self.rotator.failover(account_id, proxy_key, working_keys)
            if new_key:
                self.logger.proxy(
                    account_id,
                    f"Failover: {proxy_key} → {new_key}",
                    status="FAILOVER",
                )
                return self._proxies.get(new_key)
            return None

        return cfg

    def get_playwright_proxy(self, account_id: str) -> Optional[dict]:
        cfg = self.get_for_account(account_id)
        if not cfg:
            return None

        protocol = cfg.get("protocol", "http")
        host = cfg["host"]
        port = cfg["port"]

        proxy_dict = {"server": f"{protocol}://{host}:{port}"}

        if cfg.get("username"):
            proxy_dict["username"] = cfg["username"]
        if cfg.get("password"):
            proxy_dict["password"] = cfg["password"]

        return proxy_dict

    def get_working_keys(self) -> List[str]:
        return [
            key
            for key, result in self._check_results.items()
            if result.working
        ]

    def get_ip_for_account(self, account_id: str) -> str:
        proxy_key = self.rotator.get_binding(account_id)
        if proxy_key and proxy_key in self._check_results:
            return self._check_results[proxy_key].ip_detected
        return "?"

    # ──────────────────────────────────────────────
    #  HEALTH CHECK (фоновый) — ИСПРАВЛЕННЫЙ
    # ──────────────────────────────────────────────

    async def start_health_check(self, interval_seconds: int = 300):
        """Запустить фоновую проверку прокси каждые N секунд"""
        if self._health_task and not self._health_task.done():
            return
        self._health_running = True
        self._health_task = asyncio.create_task(self._health_loop(interval_seconds))
        self.logger.system(f"Proxy health-check запущен (каждые {interval_seconds}с)")

    async def _health_loop(self, interval: int):
        """
        Цикл проверки — УСТОЙЧИВЫЙ.
        Ловит ВСЕ исключения кроме явной остановки через _health_running=False.
        Никогда не падает сам.
        """
        while self._health_running:
            try:
                # Спим порциями по 10 сек чтобы быстро реагировать на остановку
                slept = 0
                while slept < interval and self._health_running:
                    await asyncio.sleep(min(10, interval - slept))
                    slept += 10

                if not self._health_running:
                    break

                # Проверяем прокси
                try:
                    new_results = await check_all_proxies(self._proxies)

                    for key, result in new_results.items():
                        old = self._check_results.get(key)
                        self._check_results[key] = result

                        # Если прокси только что упал
                        if old and old.working and not result.working:
                            cfg = self._proxies[key]
                            try:
                                self.logger.risk(
                                    key,
                                    "HIGH",
                                    f"Прокси упал: {cfg['host']}:{cfg['port']}",
                                )
                            except Exception:
                                pass
                            if self.notifier:
                                try:
                                    asyncio.create_task(
                                        self.notifier.notify_proxy_down(
                                            key, cfg["host"], result.error
                                        )
                                    )
                                except Exception:
                                    pass

                        # Если прокси восстановился
                        if old and not old.working and result.working:
                            try:
                                self.logger.proxy(key, "Прокси восстановился", status="RECOVERED")
                            except Exception:
                                pass

                except Exception as e:
                    try:
                        self.logger.error("proxy_health", f"Health-check error: {e}")
                    except Exception:
                        pass

            except asyncio.CancelledError:
                # Явная отмена — выходим тихо
                break
            except Exception:
                # Любая другая ошибка — НЕ падаем, спим и продолжаем
                if self._health_running:
                    await asyncio.sleep(30)

    async def stop_health_check(self):
        """Остановить фоновую проверку"""
        self._health_running = False
        if self._health_task:
            self._health_task.cancel()
            try:
                await self._health_task
            except (asyncio.CancelledError, Exception):
                pass
            self._health_task = None

    # ──────────────────────────────────────────────
    #  ОТЧЁТ О ПАДЕНИИ
    # ──────────────────────────────────────────────

    def report_failure(self, account_id: str, error: str = ""):
        proxy_key = self.rotator.get_binding(account_id)
        if proxy_key and proxy_key in self._check_results:
            self._check_results[proxy_key] = ProxyCheckResult(
                working=False, error=error
            )
            try:
                self.logger.proxy(account_id, f"Reported failure: {error}", status="REPORTED_FAIL")
            except Exception:
                pass

    # ───────────────────────────────��──────────────
    #  ДИСПЛЕЙ
    # ──────────────────────────────────────────────

    def print_status(self):
        print(f"\n{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'🌐 СТАТУС ПРОКСИ':^60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")

        for key, cfg in self._proxies.items():
            result = self._check_results.get(key)
            host = cfg.get("host", "?")
            port = cfg.get("port", "?")

            if result and result.working:
                status = f"{Fore.GREEN}✅ WORKING{Style.RESET_ALL}"
                details = f"IP: {result.ip_detected} | {result.latency_ms}ms"
            elif result:
                status = f"{Fore.RED}❌ DOWN{Style.RESET_ALL}"
                details = f"Ошибка: {result.error[:40]}"
            else:
                status = f"{Fore.YELLOW}⏳ NOT TESTED{Style.RESET_ALL}"
                details = ""

            print(f"  {Fore.YELLOW}{key}{Style.RESET_ALL}")
            print(f"    {status}  |  {host}:{port}")
            if details:
                print(f"    {details}")

            bound_accounts = [
                acc for acc, pk in self.rotator.bindings.items() if pk == key
            ]
            if bound_accounts:
                print(f"    🔗 Аккаунты: {', '.join(bound_accounts)}")
            print()

        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")