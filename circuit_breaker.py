"""
🚨 CIRCUIT BREAKER — Автоматическая защита от бана
Если слишком много ошибок — аккаунт автоматически останавливается.
3 состояния: CLOSED (нормально) → OPEN (стоп) → HALF_OPEN (проверка).
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, Optional
from enum import Enum
from colorama import Fore, Style

from config.settings import settings


class BreakerState(Enum):
    CLOSED = "🟢 CLOSED"         # Всё нормально
    OPEN = "🔴 OPEN"             # Стоп! Слишком много ошибок
    HALF_OPEN = "🟡 HALF_OPEN"   # Пробуем восстановиться


class AccountBreaker:
    """Состояние Circuit Breaker для одного аккаунта"""

    def __init__(self, account_id: str):
        self.account_id = account_id
        self.state = BreakerState.CLOSED

        # Счётчики
        self.error_count = 0
        self.success_count = 0
        self.consecutive_errors = 0

        # Временные метки
        self.last_error_at: Optional[datetime] = None
        self.opened_at: Optional[datetime] = None
        self.last_success_at: Optional[datetime] = None

        # Настройки из конфига
        self.max_errors = settings.circuit_breaker_max_errors
        self.pause_minutes = settings.circuit_breaker_pause_minutes

    @property
    def can_proceed(self) -> bool:
        """Можно ли выполнять действия?"""
        if self.state == BreakerState.CLOSED:
            return True

        if self.state == BreakerState.OPEN:
            # Проверить прошло ли достаточно времени
            if self.opened_at:
                elapsed = (datetime.now() - self.opened_at).total_seconds() / 60
                if elapsed >= self.pause_minutes:
                    self.state = BreakerState.HALF_OPEN
                    return True
            return False

        if self.state == BreakerState.HALF_OPEN:
            return True

        return False

    @property
    def time_until_recovery(self) -> Optional[float]:
        """Минут до восстановления (None если можно работать)"""
        if self.state != BreakerState.OPEN or not self.opened_at:
            return None
        elapsed = (datetime.now() - self.opened_at).total_seconds() / 60
        remaining = self.pause_minutes - elapsed
        return max(0, remaining)


class CircuitBreaker:
    """🚨 Менеджер Circuit Breaker для всех аккаунтов"""

    def __init__(self, logger, notifier=None):
        self.logger = logger
        self.notifier = notifier
        self._breakers: Dict[str, AccountBreaker] = {}

    def _get_breaker(self, account_id: str) -> AccountBreaker:
        """Получить или создать breaker"""
        if account_id not in self._breakers:
            self._breakers[account_id] = AccountBreaker(account_id)
        return self._breakers[account_id]

    def can_proceed(self, account_id: str) -> bool:
        """✅ Можно ли выполнять действие?"""
        breaker = self._get_breaker(account_id)
        return breaker.can_proceed

    def record_success(self, account_id: str):
        """✅ Записать успех"""
        breaker = self._get_breaker(account_id)
        breaker.success_count += 1
        breaker.consecutive_errors = 0
        breaker.last_success_at = datetime.now()

        # Если был HALF_OPEN → закрыть (восстановление)
        if breaker.state == BreakerState.HALF_OPEN:
            breaker.state = BreakerState.CLOSED
            breaker.error_count = 0
            self.logger.system(f"🟢 Circuit Breaker CLOSED: {account_id} (восстановлен)")

    def record_error(self, account_id: str, error: str = "", severity: str = "MEDIUM"):
        """❌ Записать ошибку"""
        breaker = self._get_breaker(account_id)
        breaker.error_count += 1
        breaker.consecutive_errors += 1
        breaker.last_error_at = datetime.now()

        # Критическая ошибка — мгновенный OPEN
        if severity == "CRITICAL":
            self._trip_breaker(breaker, f"CRITICAL error: {error}")
            return

        # Если HALF_OPEN и ошибка → обратно в OPEN
        if breaker.state == BreakerState.HALF_OPEN:
            self._trip_breaker(breaker, f"Failed recovery: {error}")
            return

        # Проверить порог ошибок
        if breaker.consecutive_errors >= breaker.max_errors:
            self._trip_breaker(breaker, f"{breaker.consecutive_errors} consecutive errors")

    def record_threat(self, account_id: str, threat_type: str, details: str = ""):
        """🚨 Записать угрозу (капча, бан, блокировка)"""
        breaker = self._get_breaker(account_id)

        if threat_type in ("block", "captcha", "ban"):
            self._trip_breaker(breaker, f"Threat: {threat_type} — {details}")
        else:
            self.record_error(account_id, f"Threat: {threat_type}", "HIGH")

    def _trip_breaker(self, breaker: AccountBreaker, reason: str):
        """🔴 Открыть Circuit Breaker (стоп!)"""
        breaker.state = BreakerState.OPEN
        breaker.opened_at = datetime.now()

        print(f"\n  {Fore.RED}🚨 CIRCUIT BREAKER OPEN: {breaker.account_id}{Style.RESET_ALL}")
        print(f"  {Fore.RED}   Причина: {reason}{Style.RESET_ALL}")
        print(f"  {Fore.RED}   Пауза: {breaker.pause_minutes} мин{Style.RESET_ALL}\n")

        self.logger.risk(
            breaker.account_id, "CRITICAL",
            f"Circuit Breaker OPEN: {reason}",
        )

        if self.notifier:
            asyncio.create_task(
                self.notifier.send(
                    f"🚨 CIRCUIT BREAKER: {breaker.account_id}\n"
                    f"Причина: {reason}\n"
                    f"Пауза: {breaker.pause_minutes} мин"
                )
            )

    def reset(self, account_id: str):
        """🔄 Принудительный сброс"""
        breaker = self._get_breaker(account_id)
        breaker.state = BreakerState.CLOSED
        breaker.error_count = 0
        breaker.consecutive_errors = 0
        self.logger.system(f"🔄 Circuit Breaker RESET: {account_id}")

    def get_status(self, account_id: str) -> Dict:
        """📊 Статус для дисплея"""
        breaker = self._get_breaker(account_id)
        recovery = breaker.time_until_recovery
        return {
            "state": breaker.state.value,
            "errors": breaker.error_count,
            "consecutive": breaker.consecutive_errors,
            "can_proceed": breaker.can_proceed,
            "recovery_minutes": round(recovery, 1) if recovery else None,
        }

    def print_status(self):
        """📊 Показать все breaker'ы"""
        print(f"\n{Fore.CYAN}{'=' * 50}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'🚨 CIRCUIT BREAKER':^50}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 50}{Style.RESET_ALL}\n")

        if not self._breakers:
            print(f"  {Fore.GREEN}Все аккаунты в норме{Style.RESET_ALL}\n")
            return

        for acc_id, breaker in self._breakers.items():
            status = self.get_status(acc_id)
            print(f"  {Fore.YELLOW}{acc_id}{Style.RESET_ALL}: {status['state']}")
            print(f"    Ошибок: {status['errors']} (подряд: {status['consecutive']})")
            if status['recovery_minutes'] is not None:
                print(f"    Восстановление через: {status['recovery_minutes']} мин")
            print()

        print(f"{Fore.CYAN}{'=' * 50}{Style.RESET_ALL}\n")