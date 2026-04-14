"""
🚀 AVITO BOT PRO v2026 — главный файл
"""

import sys
import asyncio
import warnings
import logging
from pathlib import Path

# ══════════════════════════════════════════════════════════
# FIX: Python 3.14 Windows — подавить ValueError в __del__
# Это баг в ProactorEventLoop, не влияет на работу
# ══════════════════════════════════════════════════════════
warnings.filterwarnings("ignore", category=ResourceWarning)
logging.getLogger("asyncio").setLevel(logging.CRITICAL)

try:
    from asyncio.proactor_events import _ProactorBasePipeTransport
    _original_del = _ProactorBasePipeTransport.__del__

    def _patched_del(self):
        try:
            _original_del(self)
        except (ValueError, OSError, RuntimeError):
            pass

    _ProactorBasePipeTransport.__del__ = _patched_del
except Exception:
    pass
# ══════════════════════════════════════════════════════════

from colorama import Fore, Style, init as colorama_init

sys.path.insert(0, str(Path(__file__).parent))
colorama_init(autoreset=True)

from config.settings import settings
from services.logger import Logger
from services.metrics import MetricsCollector
from services.notifier import TelegramNotifier
from core.proxy.manager import ProxyManager
from core.browser.launcher import BrowserLauncher
from core.safety.circuit_breaker import CircuitBreaker
from core.safety.risk_analyzer import RiskAnalyzer
from core.safety.night_mode import NightMode
from core.warmup.engine import WarmupEngine
from core.account.manager import AccountManager, AccountStatus
from core.engine.executor import ActionExecutor


class AvitoBotPro:
    def __init__(self):
        self.logger = Logger(settings.logs_dir)
        self.metrics = MetricsCollector()
        self.notifier = TelegramNotifier()

        self.proxy_manager = ProxyManager(self.logger, self.notifier)
        self.browser = BrowserLauncher(self.logger, self.proxy_manager)
        self.circuit_breaker = CircuitBreaker(self.logger, self.notifier)
        self.risk_analyzer = RiskAnalyzer(self.logger)
        self.night_mode = NightMode(self.logger)
        self.warmup_engine = WarmupEngine(self.logger, self.notifier)
        self.executor = ActionExecutor(self.circuit_breaker, self.risk_analyzer, self.night_mode, self.logger, self.notifier)

        self.accounts: dict[str, AccountManager] = {}
        self._warmup_tasks: dict[str, dict] = {}
        self._running = False

    async def initialize(self) -> bool:
        self._print_banner()
        settings.print_summary()

        print(f"  {Fore.YELLOW}[1/3] Инициализация прокси...{Style.RESET_ALL}")
        if not await self.proxy_manager.initialize():
            print(f"\n  {Fore.RED}❌ Прокси не работают!{Style.RESET_ALL}")
            return False

        print(f"  {Fore.YELLOW}[2/3] Инициализация Playwright...{Style.RESET_ALL}")
        await self.browser.initialize()
        print(f"  {Fore.GREEN}✅ Playwright готов{Style.RESET_ALL}\n")

        print(f"  {Fore.YELLOW}[3/3] Создание аккаунтов...{Style.RESET_ALL}")
        for acc_id, acc_config in settings.accounts.items():
            self.accounts[acc_id] = AccountManager(acc_id, acc_config, self.logger, self.notifier)
            proxy = settings.get_proxy_for_account(acc_id)
            proxy_str = f"{proxy['host']}:{proxy['port']}" if proxy else "нет"
            print(f"  {Fore.GREEN}✅ {acc_id}: {acc_config['phone']} → {proxy_str}{Style.RESET_ALL}")

        print(f"\n  {Fore.GREEN}✅ СИСТЕМА ГОТОВА!{Style.RESET_ALL}\n")

        if settings.telegram_enabled:
            tg_ok = await self.notifier.test_connection()
            if tg_ok:
                print(f"  {Fore.GREEN}✅ Telegram подключён{Style.RESET_ALL}\n")
            else:
                print(f"  {Fore.YELLOW}⚠️  Telegram не отвечает{Style.RESET_ALL}\n")

        await self.proxy_manager.start_health_check(interval_seconds=300)
        self.logger.system("Система инициализирована")
        return True

    # ── LOGIN ──────────────────────────────────────
    async def cmd_login(self, num: int) -> bool:
        acc_id = f"account_{num}"
        account = self.accounts.get(acc_id)
        if not account:
            print(f"  {Fore.RED}❌ Аккаунт #{num} не найден{Style.RESET_ALL}")
            return False

        page = await self.browser.launch(acc_id)
        if not page:
            print(f"  {Fore.RED}❌ Браузер не запустился{Style.RESET_ALL}")
            return False

        fp = self.browser.get_fingerprint(acc_id)
        account.set_page(page, fp)

        result = await self.executor.execute(acc_id, "LOGIN", account.login, skip_risk_check=True)
        success = result.get("status") == "SUCCESS" and result.get("result") is True
        if success:
            self.metrics.record_action(acc_id, True)
            asyncio.create_task(self.notifier.notify_login(acc_id, "SUCCESS"))
        else:
            self.metrics.record_action(acc_id, False)
        return success

    async def cmd_login_all(self):
        for acc_id in self.accounts:
            num = int(acc_id.split("_")[1])
            print(f"\n  {Fore.CYAN}{'─' * 40}{Style.RESET_ALL}")
            await self.cmd_login(num)

    # ── WARMUP ─────────────────────────────────────
    async def cmd_warmup(self, num: int) -> bool:
        acc_id = f"account_{num}"
        account = self.accounts.get(acc_id)
        if not account:
            print(f"  {Fore.RED}❌ Аккаунт #{num} не найден{Style.RESET_ALL}")
            return False
        if not account.state.is_authenticated:
            print(f"  {Fore.RED}❌ Сначала: login {num}{Style.RESET_ALL}")
            return False

        existing = self._warmup_tasks.get(acc_id)
        if existing and not existing["task"].done():
            print(f"  {Fore.YELLOW}⚠️  Прогрев уже запущен для {acc_id}{Style.RESET_ALL}")
            return False

        page = self.browser.get_page(acc_id)
        fp = self.browser.get_fingerprint(acc_id)
        if not page:
            print(f"  {Fore.RED}❌ Браузер не запущен{Style.RESET_ALL}")
            return False

        stop_flag = {"stop": False}
        task = asyncio.create_task(self._warmup_worker(acc_id, page, fp, stop_flag))
        self._warmup_tasks[acc_id] = {"task": task, "stop": stop_flag}
        print(f"  {Fore.GREEN}▶️  Прогрев запущен в фоне для {acc_id}{Style.RESET_ALL}")
        return True

    async def cmd_warmup_all(self):
        for acc_id, account in self.accounts.items():
            if account.state.is_authenticated:
                num = int(acc_id.split("_")[1])
                await self.cmd_warmup(num)

    async def cmd_stop_warmup(self, num: int):
        acc_id = f"account_{num}"
        entry = self._warmup_tasks.get(acc_id)
        if entry:
            entry["stop"]["stop"] = True
            print(f"  {Fore.YELLOW}⏹️  Остановлен запрос на прогрев для {acc_id}{Style.RESET_ALL}")
        else:
            print(f"  {Fore.YELLOW}⚠️  Прогрев не запущен для {acc_id}{Style.RESET_ALL}")

    async def _warmup_worker(self, acc_id: str, page, fp, stop_flag: dict):
        account = self.accounts.get(acc_id)
        try:
            account.state.status = AccountStatus.WARMING_UP
            result = await self.executor.execute(
                acc_id, "WARMUP",
                self.warmup_engine.run_full_warmup,
                page, acc_id, fp, stop_flag, self.night_mode,
                skip_risk_check=True,
            )
            success = result.get("status") == "SUCCESS" and result.get("result") is True
            if success:
                account.state.is_warmed_up = True
                account.state.status = AccountStatus.READY
                self.metrics.set_warmup_done(acc_id)
                asyncio.create_task(self.notifier.notify_warmup_complete(acc_id, settings.warmup_duration_minutes))
                print(f"  {Fore.GREEN}✅ Прогрев завершён для {acc_id}{Style.RESET_ALL}")
            else:
                account.state.status = AccountStatus.ONLINE
                print(f"  {Fore.YELLOW}ℹ️  Прогрев не завершён для {acc_id}{Style.RESET_ALL}")
        except Exception as e:
            account.state.status = AccountStatus.ONLINE
            self.logger.error(acc_id, f"Warmup worker exception: {e}")
            print(f"  {Fore.RED}❌ Ошибка в прогреве {acc_id}: {e}{Style.RESET_ALL}")
        finally:
            entry = self._warmup_tasks.get(acc_id)
            if entry and entry.get("task") and entry["task"].done():
                self._warmup_tasks.pop(acc_id, None)

    # ── ALIVE ──────────────────────────────────────
    async def cmd_alive(self, num: int):
        acc_id = f"account_{num}"
        account = self.accounts.get(acc_id)
        if not account:
            print(f"  {Fore.RED}❌ Аккаунт #{num} не найден{Style.RESET_ALL}")
            return
        if not account.state.is_authenticated:
            print(f"  {Fore.RED}❌ Сначала: login {num}{Style.RESET_ALL}")
            return

        page = self.browser.get_page(acc_id)
        fp = self.browser.get_fingerprint(acc_id)
        if not page:
            print(f"  {Fore.RED}❌ Браузер не запущен{Style.RESET_ALL}")
            return

        await self.warmup_engine.alive.start(page, acc_id, fp, self.night_mode)

    async def cmd_alive_stop(self, num: int):
        acc_id = f"account_{num}"
        await self.warmup_engine.alive.stop(acc_id)

    async def cmd_alive_all(self):
        for acc_id, account in self.accounts.items():
            if account.state.is_authenticated:
                num = int(acc_id.split("_")[1])
                await self.cmd_alive(num)

    async def cmd_alive_stop_all(self):
        for acc_id in list(self.accounts.keys()):
            if self.warmup_engine.alive.is_running(acc_id):
                await self.warmup_engine.alive.stop(acc_id)

    # ── CLOSE / RESET ──────────────────────────────
    async def cmd_close(self, num: int):
        acc_id = f"account_{num}"
        if self.warmup_engine.alive.is_running(acc_id):
            await self.warmup_engine.alive.stop(acc_id)
        entry = self._warmup_tasks.get(acc_id)
        if entry:
            entry["stop"]["stop"] = True
        await self.browser.close(acc_id)
        account = self.accounts.get(acc_id)
        if account:
            account.state.status = AccountStatus.OFFLINE
            account.page = None
        print(f"  {Fore.GREEN}✅ Браузер #{num} закрыт (сессия сохранена){Style.RESET_ALL}")

    async def cmd_close_all(self):
        for acc_id in list(self.accounts.keys()):
            num = int(acc_id.split("_")[1])
            await self.cmd_close(num)

    async def cmd_reset(self, num: int):
        acc_id = f"account_{num}"
        if self.warmup_engine.alive.is_running(acc_id):
            await self.warmup_engine.alive.stop(acc_id)
        entry = self._warmup_tasks.get(acc_id)
        if entry:
            entry["stop"]["stop"] = True
        await self.browser.reset_session(acc_id)
        account = self.accounts.get(acc_id)
        if account:
            account.state.is_authenticated = False
            account.state.is_warmed_up = False
            account.state.status = AccountStatus.OFFLINE

    # ── NIGHT MODE ─────────────────────────────────
    def cmd_night_off(self, num: int, hours: float = 1.0):
        acc_id = f"account_{num}"
        if acc_id not in self.accounts:
            print(f"  {Fore.RED}❌ Аккаунт #{num} не найден{Style.RESET_ALL}")
            return
        self.night_mode.override(acc_id, hours)

    def cmd_night_off_all(self, hours: float = 1.0):
        for acc_id in self.accounts:
            self.night_mode.override(acc_id, hours)
        print(f"\n  {Fore.GREEN}✅ Ночь снята для всех на {hours:.0f}ч{Style.RESET_ALL}")

    def cmd_night_on(self, num: int):
        acc_id = f"account_{num}"
        self.night_mode.reset_override(acc_id)

    def cmd_cb_reset(self, num: int):
        acc_id = f"account_{num}"
        self.circuit_breaker.reset(acc_id)
        print(f"  {Fore.GREEN}✅ Circuit Breaker сброшен для #{num}{Style.RESET_ALL}")

    # ── STATUS ─────────────────────────────────────
    def cmd_status(self):
        print(f"\n{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'📊 СТАТУС АККАУНТОВ':^60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")

        for acc_id, account in self.accounts.items():
            report = account.get_status_report()
            num = acc_id.split("_")[1]
            cb = self.circuit_breaker.get_status(acc_id)
            night = self.night_mode.get_status(acc_id)
            proxy = settings.get_proxy_for_account(acc_id)
            proxy_str = f"{proxy['host']}:{proxy['port']}" if proxy else "❌"
            alive_status = "🫀 живёт" if self.warmup_engine.alive.is_running(acc_id) else "⏹️ нет"
            warmup_task = self._warmup_tasks.get(acc_id)
            warmup_running = warmup_task and not warmup_task["task"].done()

            print(f"  {Fore.YELLOW}┃┃┃ Аккаунт #{num}: {report['name']} ┃┃┃{Style.RESET_ALL}")
            print(f"    📞 Телефон:       {report['phone']}")
            print(f"    📊 Статус:        {report['status']}")
            print(f"    🔐 Авторизован:   {'✅' if report['is_authenticated'] else '❌'}")
            print(f"    🔥 Прогрет:       {'✅' if report['is_warmed_up'] else '❌'}")
            print(f"    🫀 Alive Mode:    {alive_status}")
            print(f"    ♻️ Прогрев:        {'в процессе' if warmup_running else 'нет'}")
            print(f"    ⚡ Действий:      {report['total_actions']} (✅{report['successful']} ❌{report['failed']})")
            print(f"    🚨 Circuit:       {cb['state']}")
            print(f"    🌙 Ночь:          {'может работать' if night.get('can_work', True) else 'спит'}")
            print(f"    🌐 Прокси:        {proxy_str}")
            print()

        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")

    # ── SHUTDOWN ───────────────────────────────────
    async def shutdown(self):
        """Graceful shutdown"""
        try:
            await self.cmd_alive_stop_all()
        except Exception:
            pass

        for acc_id, entry in list(self._warmup_tasks.items()):
            entry["stop"]["stop"] = True
            t = entry.get("task")
            if t and not t.done():
                t.cancel()
                try:
                    await asyncio.wait_for(t, timeout=2.0)
                except Exception:
                    pass
        self._warmup_tasks.clear()

        try:
            await asyncio.wait_for(self.proxy_manager.stop_health_check(), timeout=5.0)
        except Exception:
            pass

        try:
            current = asyncio.current_task()
            tasks = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
            for t in tasks:
                t.cancel()
            if tasks:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=5.0)
        except Exception:
            pass

        try:
            await asyncio.wait_for(self.browser.close_all(), timeout=10.0)
        except Exception:
            pass

        try:
            await asyncio.wait_for(self.notifier.close(), timeout=8.0)
        except Exception:
            pass

        try:
            import gc
            import aiohttp
            gc.collect()
            for obj in gc.get_objects():
                try:
                    if isinstance(obj, aiohttp.ClientSession) and not getattr(obj, "closed", True):
                        await asyncio.wait_for(obj.close(), timeout=2.0)
                except Exception:
                    pass
        except Exception:
            pass

    # ── RUN (CLI loop) ─────────────────────────────
    async def run(self):
        if not await self.initialize():
            return

        self._print_commands()
        self._running = True

        while self._running:
            try:
                raw = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: input(f"\n{Fore.CYAN}➜ {Style.RESET_ALL}")
                )
                cmd = raw.strip()
                if not cmd:
                    continue

                parts = cmd.lower().split()
                action = parts[0]

                if action == "exit":
                    self._running = False
                    print(f"\n  {Fore.YELLOW}Останавливаю всё...{Style.RESET_ALL}")
                    await self.shutdown()
                    print(f"  {Fore.GREEN}👋 До свидания!{Style.RESET_ALL}\n")
                    break

                elif action == "login":
                    if len(parts) > 1 and parts[1] == "all":
                        await self.cmd_login_all()
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_login(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: login <1-10> или login all{Style.RESET_ALL}")

                elif action == "warmup":
                    if len(parts) > 1 and parts[1] == "all":
                        await self.cmd_warmup_all()
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_warmup(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: warmup <1-10> или warmup all{Style.RESET_ALL}")

                elif action == "stop":
                    if len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_stop_warmup(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: stop <1-10>{Style.RESET_ALL}")

                elif action == "alive":
                    if len(parts) > 1 and parts[1] == "all":
                        await self.cmd_alive_all()
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_alive(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: alive <1-10> или alive all{Style.RESET_ALL}")

                elif action == "alive-stop":
                    if len(parts) > 1 and parts[1] == "all":
                        await self.cmd_alive_stop_all()
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_alive_stop(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: alive-stop <1-10> или alive-stop all{Style.RESET_ALL}")

                elif action == "close":
                    if len(parts) > 1 and parts[1] == "all":
                        await self.cmd_close_all()
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_close(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: close <1-10> или close all{Style.RESET_ALL}")

                elif action == "reset":
                    if len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            await self.cmd_reset(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: reset <1-10>{Style.RESET_ALL}")

                elif action == "night":
                    self.night_mode.print_status(list(self.accounts.keys()))

                elif action == "night-off":
                    if len(parts) > 1 and parts[1] == "all":
                        hours = float(parts[2]) if len(parts) > 2 else 1.0
                        self.cmd_night_off_all(hours)
                    elif len(parts) > 1:
                        num = self._parse_num(parts[1])
                        hours = float(parts[2]) if len(parts) > 2 else 1.0
                        if num:
                            self.cmd_night_off(num, hours)
                    else:
                        print(f"  {Fore.YELLOW}Формат: night-off <1-10> [часы] или night-off all [часы]{Style.RESET_ALL}")

                elif action == "night-on":
                    if len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            self.cmd_night_on(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: night-on <1-10>{Style.RESET_ALL}")

                elif action == "status":
                    self.cmd_status()

                elif action == "proxy":
                    self.proxy_manager.print_status()

                elif action == "cb":
                    self.circuit_breaker.print_status()

                elif action == "cb-reset":
                    if len(parts) > 1:
                        num = self._parse_num(parts[1])
                        if num:
                            self.cmd_cb_reset(num)
                    else:
                        print(f"  {Fore.YELLOW}Формат: cb-reset <1-10>{Style.RESET_ALL}")

                elif action == "test-tg":
                    print(f"  {Fore.YELLOW}Отправляю тест...{Style.RESET_ALL}")
                    ok = await self.notifier.test_connection()
                    print(f"  {'✅ Telegram OK!' if ok else '❌ Ошибка'}")

                elif action == "config":
                    settings.print_summary()

                elif action == "help":
                    self._print_commands()

                else:
                    print(f"  {Fore.YELLOW}⚠️  Команда не найдена. Введите help{Style.RESET_ALL}")

            except KeyboardInterrupt:
                self._running = False
                print(f"\n  {Fore.YELLOW}Ctrl+C — выхожу...{Style.RESET_ALL}")
                try:
                    await self.shutdown()
                except Exception:
                    pass
                break
            except EOFError:
                self._running = False
                break
            except Exception as e:
                print(f"  {Fore.RED}❌ {e}{Style.RESET_ALL}")

    @staticmethod
    def _parse_num(s: str) -> int:
        try:
            n = int(s)
            if 1 <= n <= 10:
                return n
            print(f"  {Fore.RED}Номер от 1 до 10{Style.RESET_ALL}")
        except ValueError:
            print(f"  {Fore.RED}Укажите номер{Style.RESET_ALL}")
        return 0

    @staticmethod
    def _print_banner():
        print(f"""
{Fore.CYAN}╔══════════════════════════════════════════════════════════╗
║                                                          ║
║   {Fore.LIGHTYELLOW_EX}🚀 AVITO BOT PRO v2026{Fore.CYAN}                                 ║
║   {Fore.WHITE}Полный антидетект • 13 слоёв stealth{Fore.CYAN}                 ║
║   {Fore.WHITE}Мышь Безье • Опечатки • 5-фазный прогрев{Fore.CYAN}             ║
║   {Fore.WHITE}Circuit Breaker • Risk Analyzer • Alive Mode{Fore.CYAN}          ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝{Style.RESET_ALL}
""")

    def _print_commands(self):
        print(f"""
{Fore.LIGHTGREEN_EX}📋 КОМАНДЫ:{Style.RESET_ALL}

  {Fore.LIGHTBLUE_EX}🔐 ВХОД{Style.RESET_ALL}
    {Fore.YELLOW}login 1{Style.RESET_ALL}              Войти в аккаунт #1
    {Fore.YELLOW}login all{Style.RESET_ALL}            Войти во все аккаунты
    {Fore.YELLOW}close 1{Style.RESET_ALL}              Закрыть браузер (сессия сохраняется)
    {Fore.YELLOW}close all{Style.RESET_ALL}            Закрыть все браузеры
    {Fore.YELLOW}reset 1{Style.RESET_ALL}              Сбросить сессию (новая личность)

  {Fore.LIGHTBLUE_EX}🔥 ПРОГРЕВ{Style.RESET_ALL}
    {Fore.YELLOW}warmup 1{Style.RESET_ALL}             Прогрев аккаунта #1 (5 фаз → Alive авто)
    {Fore.YELLOW}warmup all{Style.RESET_ALL}           Прогрев всех авторизованных
    {Fore.YELLOW}stop 1{Style.RESET_ALL}               Остановить прогрев

  {Fore.LIGHTBLUE_EX}🫀 ЖИВОЙ РЕЖИМ{Style.RESET_ALL}
    {Fore.YELLOW}alive 1{Style.RESET_ALL}              Запустить Alive Mode вручную
    {Fore.YELLOW}alive all{Style.RESET_ALL}            Alive для всех авторизованных
    {Fore.YELLOW}alive-stop 1{Style.RESET_ALL}         Остановить Alive
    {Fore.YELLOW}alive-stop all{Style.RESET_ALL}       Остановить Alive для всех

  {Fore.LIGHTBLUE_EX}🌙 НОЧНОЙ РЕЖИМ{Style.RESET_ALL}
    {Fore.YELLOW}night{Style.RESET_ALL}                Статус ночного режима
    {Fore.YELLOW}night-off 1{Style.RESET_ALL}          Снять ночь для #1 на 1 час
    {Fore.YELLOW}night-off 1 2{Style.RESET_ALL}        Снять ночь для #1 на 2 часа
    {Fore.YELLOW}night-off all{Style.RESET_ALL}        Снять ночь для всех на 1 час
    {Fore.YELLOW}night-off all 3{Style.RESET_ALL}      Снять ночь для всех на 3 часа
    {Fore.YELLOW}night-on 1{Style.RESET_ALL}           Вернуть ночной режим для #1

  {Fore.LIGHTBLUE_EX}📊 ИНФОРМАЦИЯ{Style.RESET_ALL}
    {Fore.YELLOW}status{Style.RESET_ALL}               Статус всех аккаунтов
    {Fore.YELLOW}proxy{Style.RESET_ALL}                Статус прокси
    {Fore.YELLOW}cb{Style.RESET_ALL}                   Circuit Breaker статус
    {Fore.YELLOW}cb-reset 1{Style.RESET_ALL}           Сбросить Circuit Breaker для #1
    {Fore.YELLOW}config{Style.RESET_ALL}               Показать конфигурацию
    {Fore.YELLOW}test-tg{Style.RESET_ALL}              Тест Telegram

  {Fore.LIGHTBLUE_EX}🚪{Style.RESET_ALL}
    {Fore.YELLOW}exit{Style.RESET_ALL}                 Выход
    {Fore.YELLOW}help{Style.RESET_ALL}                 Справка
""")


async def main():
    bot = AvitoBotPro()
    await bot.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except SystemExit:
        pass
    except Exception:
        pass