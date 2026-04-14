"""
⚙️ SETTINGS — Загрузка конфигурации из .env
Единственное место откуда берутся ВСЕ настройки проекта.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from dotenv import load_dotenv

# Загрузить .env из корня проекта
PROJECT_ROOT = Path(__file__).parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(ENV_PATH)


def _parse_time(time_str: str) -> Tuple[int, int]:
    """Парсинг времени формата HH:MM"""
    parts = time_str.strip().split(":")
    return int(parts[0]), int(parts[1])


def _parse_accounts() -> Dict[str, dict]:
    """
    Загрузить аккаунты из .env.
    Поддерживает ОБА формата:
      Формат 1: ACCOUNT_1=phone:password
      Формат 2: ACCOUNT_1_PHONE=phone + ACCOUNT_1_NAME=name
    """
    accounts = {}
    for i in range(1, 11):
        # Формат 1: ACCOUNT_1=phone:password
        raw = os.getenv(f"ACCOUNT_{i}", "").strip()
        if raw and ":" in raw:
            phone, password = raw.split(":", 1)
            accounts[f"account_{i}"] = {
                "id": f"account_{i}",
                "index": i,
                "phone": phone.strip(),
                "password": password.strip(),
                "name": os.getenv(f"ACCOUNT_{i}_NAME", f"Аккаунт #{i}").strip(),
            }
            continue

        # Формат 2: ACCOUNT_1_PHONE=phone
        phone = os.getenv(f"ACCOUNT_{i}_PHONE", "").strip()
        if phone:
            accounts[f"account_{i}"] = {
                "id": f"account_{i}",
                "index": i,
                "phone": phone,
                "password": "",
                "name": os.getenv(f"ACCOUNT_{i}_NAME", f"Аккаунт #{i}").strip(),
            }

    return accounts


def _parse_proxies() -> Dict[str, dict]:
    """
    Загрузить прокси из .env.
    Поддерживаемые форматы:
      http://user:pass@ip:port
      socks5://user:pass@ip:port
      ip:port:user:pass
    """
    proxies = {}
    for i in range(1, 11):
        raw = os.getenv(f"PROXY_{i}", "").strip().strip("'\"")
        if not raw:
            continue

        proxy = _parse_single_proxy(raw, index=i)
        if proxy:
            proxies[f"proxy_{i}"] = proxy
    return proxies


def _parse_single_proxy(raw: str, index: int) -> Optional[dict]:
    """Парсинг одной строки прокси"""
    # Формат: protocol://user:pass@ip:port
    if "://" in raw:
        from urllib.parse import urlparse
        parsed = urlparse(raw)
        return {
            "index": index,
            "protocol": parsed.scheme or "http",
            "host": parsed.hostname or "",
            "port": parsed.port or 0,
            "username": parsed.username or "",
            "password": parsed.password or "",
            "raw": raw,
        }

    # Формат: ip:port:user:pass
    parts = raw.split(":")
    if len(parts) == 4:
        return {
            "index": index,
            "protocol": "http",
            "host": parts[0],
            "port": int(parts[1]),
            "username": parts[2],
            "password": parts[3],
            "raw": raw,
        }

    # Формат: ip:port (без auth)
    if len(parts) == 2:
        return {
            "index": index,
            "protocol": "http",
            "host": parts[0],
            "port": int(parts[1]),
            "username": "",
            "password": "",
            "raw": raw,
        }

    return None


@dataclass
class Settings:
    """Все настройки проекта в одном месте"""

    # === Пути ===
    project_root: Path = PROJECT_ROOT
    storage_dir: Path = PROJECT_ROOT / "storage"
    sessions_dir: Path = PROJECT_ROOT / "storage" / "sessions"
    fingerprints_dir: Path = PROJECT_ROOT / "storage" / "fingerprints"
    logs_dir: Path = PROJECT_ROOT / "storage" / "logs"
    data_dir: Path = PROJECT_ROOT / "storage" / "data"

    # === Аккаунты ===
    accounts: Dict[str, dict] = field(default_factory=_parse_accounts)

    # === Прокси ===
    proxies: Dict[str, dict] = field(default_factory=_parse_proxies)

    # === Telegram ===
    telegram_bot_token: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", "")
    )
    telegram_chat_id: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", "")
    )
    telegram_enabled: bool = False  # вычисляется в __post_init__
    tg_notify_login: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_LOGIN", "true").lower() == "true"
    )
    tg_notify_warmup: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_WARMUP", "true").lower() == "true"
    )
    tg_notify_ban: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_BAN", "true").lower() == "true"
    )
    tg_notify_captcha: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_CAPTCHA", "true").lower() == "true"
    )
    tg_notify_proxy_down: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_PROXY_DOWN", "true").lower() == "true"
    )
    tg_notify_errors: bool = field(
        default_factory=lambda: os.getenv("TG_NOTIFY_ERRORS", "true").lower() == "true"
    )

    # === Прогрев ===
    warmup_duration_minutes: int = field(
        default_factory=lambda: int(os.getenv("WARMUP_DURATION_MINUTES", "90"))
    )
    warmup_categories: List[str] = field(
        default_factory=lambda: [
            c.strip()
            for c in os.getenv(
                "WARMUP_CATEGORIES", "мототехника,питбайки,квадроциклы,мотоциклы"
            ).split(",")
        ]
    )

    # === Безопасность ===
    max_actions_per_hour: int = field(
        default_factory=lambda: int(os.getenv("MAX_ACTIONS_PER_HOUR", "8"))
    )
    max_actions_per_day: int = field(
        default_factory=lambda: int(os.getenv("MAX_ACTIONS_PER_DAY", "100"))
    )
    night_mode_start: Tuple[int, int] = field(
        default_factory=lambda: _parse_time(os.getenv("NIGHT_MODE_START", "23:00"))
    )
    night_mode_end: Tuple[int, int] = field(
        default_factory=lambda: _parse_time(os.getenv("NIGHT_MODE_END", "07:00"))
    )
    # Совместимость: night_start / night_end как int (для модулей которые ожидают int)
    night_start: int = 23
    night_end: int = 7
    circuit_breaker_threshold: int = field(
        default_factory=lambda: int(os.getenv("CIRCUIT_BREAKER_THRESHOLD", "5"))
    )
    circuit_breaker_cooldown_minutes: int = field(
        default_factory=lambda: int(os.getenv("CIRCUIT_BREAKER_COOLDOWN_MINUTES", "30"))
    )
    # Алиасы для совместимости с другими модулями
    circuit_breaker_max_errors: int = 5
    circuit_breaker_pause_minutes: int = 30

    # === Браузер ===
    headless: bool = field(
        default_factory=lambda: os.getenv("HEADLESS", "false").lower() == "true"
    )
    page_load_timeout: int = field(
        default_factory=lambda: int(os.getenv("PAGE_LOAD_TIMEOUT", "30"))
    )
    typing_speed_min: int = field(
        default_factory=lambda: int(os.getenv("TYPING_SPEED_MIN", "5"))
    )
    typing_speed_max: int = field(
        default_factory=lambda: int(os.getenv("TYPING_SPEED_MAX", "12"))
    )

    def __post_init__(self):
        """Создать директории + вычислить зависимые поля"""
        for dir_path in [
            self.storage_dir,
            self.sessions_dir,
            self.fingerprints_dir,
            self.logs_dir,
            self.data_dir,
        ]:
            dir_path.mkdir(parents=True, exist_ok=True)

        # Telegram enabled
        self.telegram_enabled = bool(self.telegram_bot_token and self.telegram_chat_id)

        # Синхронизировать алиасы
        self.night_start = self.night_mode_start[0]
        self.night_end = self.night_mode_end[0]
        self.circuit_breaker_max_errors = self.circuit_breaker_threshold
        self.circuit_breaker_pause_minutes = self.circuit_breaker_cooldown_minutes

    def get_proxy_for_account(self, account_id: str) -> Optional[dict]:
        """
        Получить прокси для аккаунта.
        account_1 → proxy_1, account_2 → proxy_2 и т.д.
        Если прокси нет — None.
        """
        if not self.proxies:
            return None

        acc_index = int(account_id.split("_")[1])
        proxy_key = f"proxy_{acc_index}"

        # Точное совпадение (account_1 → proxy_1)
        if proxy_key in self.proxies:
            return self.proxies[proxy_key]

        # Fallback: ротация по кругу (если прокси меньше чем аккаунтов)
        # ⚠️ НЕ РЕКОМЕНДУЕТСЯ — 2 аккаунта на 1 IP = риск бана
        proxy_keys = sorted(self.proxies.keys())
        if proxy_keys:
            fallback_key = proxy_keys[(acc_index - 1) % len(proxy_keys)]
            return self.proxies[fallback_key]

        return None

    def print_summary(self):
        """Печать сводки настроек"""
        from colorama import Fore, Style

        print(f"\n{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")
        print(f"{Fore.LIGHTYELLOW_EX}{'⚙️  КОНФИГУРАЦИЯ':^60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")
        print(f"  Аккаунтов:       {Fore.GREEN}{len(self.accounts)}{Style.RESET_ALL}")
        for acc_id, acc in self.accounts.items():
            proxy = self.get_proxy_for_account(acc_id)
            proxy_str = f"{proxy['host']}:{proxy['port']}" if proxy else "❌ нет"
            print(f"    {acc_id}: {acc['phone']} → {proxy_str}")
        print(f"  Прокси:           {Fore.GREEN}{len(self.proxies)}{Style.RESET_ALL}")
        print(f"  Telegram:         {'✅' if self.telegram_enabled else '❌'}")
        print(f"  Прогрев:          {self.warmup_duration_minutes} мин")
        print(f"  Категории:        {', '.join(self.warmup_categories)}")
        print(f"  Ночной режим:     {self.night_mode_start[0]:02d}:{self.night_mode_start[1]:02d} — {self.night_mode_end[0]:02d}:{self.night_mode_end[1]:02d}")
        print(f"  Headless:         {'Да' if self.headless else 'Нет'}")
        print(f"  Лимит/час:        {self.max_actions_per_hour}")
        print(f"  Лимит/день:       {self.max_actions_per_day}")
        print(f"  Circuit Breaker:  {self.circuit_breaker_threshold} ошибок → пауза {self.circuit_breaker_cooldown_minutes} мин")
        print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}\n")


# === Единственный экземпляр (singleton) ===
settings = Settings()