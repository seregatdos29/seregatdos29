"""
🌙 NIGHT MODE — Ночной режим с рандомизацией
Бот «спит» ночью, но каждый день в РАЗНОЕ время (±30 мин).
Человек не ложится спать в 23:00:00 каждый день.
"""

import random
from datetime import datetime, timedelta, date
from typing import Dict, Optional, Tuple
from colorama import Fore, Style

from config.settings import settings


class NightMode:
    """🌙 Менеджер ночного режима с рандомизацией"""

    def __init__(self, logger):
        self.logger = logger

        # Базовые часы из конфига
        self.base_start_hour = settings.night_mode_start[0]
        self.base_start_min = settings.night_mode_start[1]
        self.base_end_hour = settings.night_mode_end[0]
        self.base_end_min = settings.night_mode_end[1]

        # Рандомизация: ±30 мин (разная каждый день)
        self.randomize_minutes = 30

        # Кеш рандомизированных времён (на текущий день)
        self._today_cache: Optional[Tuple[date, datetime, datetime]] = None

        # Переопределения: account_id → override_until (datetime)
        self._overrides: Dict[str, datetime] = {}

    def _get_today_times(self) -> Tuple[datetime, datetime]:
        """
        🎲 Получить рандомизированное время сна на СЕГОДНЯ.
        Генерируется один раз в день, потом кешируется.
        Каждый день — другое время (±30 мин от базы).
        """
        today = date.today()

        # Если кеш актуален — вернуть его
        if self._today_cache and self._today_cache[0] == today:
            return self._today_cache[1], self._today_cache[2]

        # Генерируем рандом на основе даты (детерминированный seed)
        # Чтобы при перезапуске в тот же день время не менялось
        seed = today.toordinal()
        rng = random.Random(seed)

        # Рандом ±30 мин для начала
        start_offset = rng.randint(-self.randomize_minutes, self.randomize_minutes)
        # Рандом ±30 мин для конца
        end_offset = rng.randint(-self.randomize_minutes, self.randomize_minutes)

        # Базовое время начала сна
        base_start = datetime(
            today.year, today.month, today.day,
            self.base_start_hour, self.base_start_min
        )
        # Базовое время конца сна (следующий день если через полночь)
        if self.base_end_hour < self.base_start_hour:
            tomorrow = today + timedelta(days=1)
            base_end = datetime(
                tomorrow.year, tomorrow.month, tomorrow.day,
                self.base_end_hour, self.base_end_min
            )
        else:
            base_end = datetime(
                today.year, today.month, today.day,
                self.base_end_hour, self.base_end_min
            )

        actual_start = base_start + timedelta(minutes=start_offset)
        actual_end = base_end + timedelta(minutes=end_offset)

        # Кешировать
        self._today_cache = (today, actual_start, actual_end)

        self.logger.system(
            f"🌙 Ночной режим сегодня: "
            f"{actual_start.strftime('%H:%M')} — {actual_end.strftime('%H:%M')} "
            f"(рандом: {start_offset:+d} / {end_offset:+d} мин)"
        )

        return actual_start, actual_end

    def is_night(self) -> bool:
        """🌙 Сейчас ночь? (с учётом рандомизации)"""
        now = datetime.now()
        sleep_start, sleep_end = self._get_today_times()

        # Если сон через полночь (напр. 23:15 → 07:20)
        if sleep_start > sleep_end:
            return now >= sleep_start or now < sleep_end
        else:
            return sleep_start <= now < sleep_end

    def can_work(self, account_id: str) -> bool:
        """
        ✅ Может ли аккаунт работать?
        True если:
        - Сейчас НЕ ночь, или
        - Есть активный override для этого аккаунта
        """
        # Проверить override
        override_until = self._overrides.get(account_id)
        if override_until and datetime.now() < override_until:
            return True

        # Очистить истёкший override
        if override_until and datetime.now() >= override_until:
            del self._overrides[account_id]

        return not self.is_night()

    def override(self, account_id: str, duration_hours: float = 1.0, reason: str = ""):
        """
        🔓 Снять ночной режим для аккаунта на N часов.
        По умолчанию — 1 час.
        """
        until = datetime.now() + timedelta(hours=duration_hours)
        self._overrides[account_id] = until

        print(f"  {Fore.GREEN}🔓 Ночной режим СНЯТ для {account_id}{Style.RESET_ALL}")
        print(f"  {Fore.GREEN}   До: {until.strftime('%H:%M:%S')} ({duration_hours:.0f}ч){Style.RESET_ALL}")

        self.logger.action(
            account_id, "NIGHT_OVERRIDE", "SUCCESS",
            duration_hours=duration_hours, reason=reason,
        )

    def override_all(self, duration_hours: float = 1.0, accounts: list = None):
        """🔓 Снять ночной режим для ВСЕХ аккаунтов"""
        if accounts:
            for acc_id in accounts:
                self.override(acc_id, duration_hours)

    def reset_override(self, account_id: str):
        """🔒 Вернуть ночной режим"""
        if account_id in self._overrides:
            del self._overrides[account_id]
            print(f"  {Fore.YELLOW}🔒 Ночной режим ВКЛЮЧЁН для {account_id}{Style.RESET_ALL}")

    def get_status(self, account_id: str = None) -> Dict:
        """📊 Статус"""
        is_night = self.is_night()
        sleep_start, sleep_end = self._get_today_times()

        result = {
            "is_night": is_night,
            "today_start": sleep_start.strftime("%H:%M"),
            "today_end": sleep_end.strftime("%H:%M"),
            "base_start": f"{self.base_start_hour:02d}:{self.base_start_min:02d}",
            "base_end": f"{self.base_end_hour:02d}:{self.base_end_min:02d}",
            "current_time": datetime.now().strftime("%H:%M"),
        }

        if account_id:
            can_work = self.can_work(account_id)
            override_until = self._overrides.get(account_id)
            result["can_work"] = can_work
            result["has_override"] = override_until is not None
            if override_until and datetime.now() < override_until:
                remaining = (override_until - datetime.now()).total_seconds() / 60
                result["override_until"] = override_until.strftime("%H:%M")
                result["override_remaining_min"] = int(remaining)

        return result

    def print_status(self, accounts: list = None):
        """📊 Красивый статус"""
        status = self.get_status()
        is_night = status["is_night"]

        print(f"\n{Fore.CYAN}{'=' * 55}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'🌙 НОЧНОЙ РЕЖИМ':^55}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 55}{Style.RESET_ALL}\n")

        if is_night:
            print(f"  {Fore.BLUE}🌙 Сейчас НОЧЬ ({status['current_time']}){Style.RESET_ALL}")
        else:
            print(f"  {Fore.GREEN}☀️  Сейчас ДЕНЬ ({status['current_time']}){Style.RESET_ALL}")

        print(f"  📅 Базовое расписание: {status['base_start']} — {status['base_end']}")
        print(f"  🎲 Сегодня (рандом):   {status['today_start']} — {status['today_end']}")

        if self._overrides:
            print(f"\n  {Fore.LIGHTYELLOW_EX}🔓 Ночь снята:{Style.RESET_ALL}")
            for acc_id, until in list(self._overrides.items()):
                if datetime.now() < until:
                    remaining = (until - datetime.now()).total_seconds() / 60
                    print(f"    {acc_id}: до {until.strftime('%H:%M')} (ещё {int(remaining)} мин)")
                else:
                    del self._overrides[acc_id]
                    print(f"    {acc_id}: истекло (удалён)")

        if accounts:
            print(f"\n  {Fore.LIGHTYELLOW_EX}📊 По аккаунтам:{Style.RESET_ALL}")
            for acc_id in accounts:
                can = self.can_work(acc_id)
                emoji = "✅" if can else "🌙"
                print(f"    {emoji} {acc_id}: {'может работать' if can else 'спит'}")

        print(f"\n{Fore.CYAN}{'=' * 55}{Style.RESET_ALL}\n")