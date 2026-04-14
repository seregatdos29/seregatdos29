"""
📊 METRICS COLLECTOR — Сбор статистики по аккаунтам
Действия, ошибки, скорость, успешность.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass, field


@dataclass
class AccountMetrics:
    """Метрики одного аккаунта"""
    total_actions: int = 0
    successful: int = 0
    failed: int = 0
    errors: int = 0
    warmup_phases_done: int = 0
    is_warmed_up: bool = False

    # Скользящее окно — timestamps последних действий
    _action_timestamps: List[datetime] = field(default_factory=list)
    _error_timestamps: List[datetime] = field(default_factory=list)

    def record_action(self, success: bool = True):
        now = datetime.now()
        self.total_actions += 1
        self._action_timestamps.append(now)

        if success:
            self.successful += 1
        else:
            self.failed += 1

        # Чистим старше 1 часа
        cutoff = now - timedelta(hours=1)
        self._action_timestamps = [t for t in self._action_timestamps if t > cutoff]

    def record_error(self):
        now = datetime.now()
        self.errors += 1
        self._error_timestamps.append(now)

        cutoff = now - timedelta(hours=1)
        self._error_timestamps = [t for t in self._error_timestamps if t > cutoff]

    @property
    def actions_per_hour(self) -> int:
        cutoff = datetime.now() - timedelta(hours=1)
        return sum(1 for t in self._action_timestamps if t > cutoff)

    @property
    def errors_per_hour(self) -> int:
        cutoff = datetime.now() - timedelta(hours=1)
        return sum(1 for t in self._error_timestamps if t > cutoff)

    @property
    def success_rate(self) -> float:
        if self.total_actions == 0:
            return 100.0
        return round(self.successful / self.total_actions * 100, 1)

    @property
    def minutes_since_last_action(self) -> float:
        if not self._action_timestamps:
            return 999.0
        delta = datetime.now() - self._action_timestamps[-1]
        return round(delta.total_seconds() / 60, 1)


class MetricsCollector:
    """📊 Сборщик метрик по всем аккаунтам"""

    def __init__(self):
        self._accounts: Dict[str, AccountMetrics] = {}

    def _ensure(self, account_id: str) -> AccountMetrics:
        if account_id not in self._accounts:
            self._accounts[account_id] = AccountMetrics()
        return self._accounts[account_id]

    def record_action(self, account_id: str, success: bool = True):
        self._ensure(account_id).record_action(success)

    def record_error(self, account_id: str):
        self._ensure(account_id).record_error()

    def set_warmup_done(self, account_id: str, phases: int = 4):
        m = self._ensure(account_id)
        m.warmup_phases_done = phases
        m.is_warmed_up = True

    def get(self, account_id: str) -> AccountMetrics:
        return self._ensure(account_id)

    def get_summary(self) -> Dict:
        """Общая сводка для дисплея"""
        total_actions = sum(m.total_actions for m in self._accounts.values())
        total_errors = sum(m.errors for m in self._accounts.values())
        total_success = sum(m.successful for m in self._accounts.values())

        return {
            "total_accounts": len(self._accounts),
            "total_actions": total_actions,
            "total_errors": total_errors,
            "success_rate": round(
                total_success / total_actions * 100, 1
            ) if total_actions > 0 else 100.0,
            "accounts": {
                acc_id: {
                    "total": m.total_actions,
                    "ok": m.successful,
                    "fail": m.failed,
                    "errors": m.errors,
                    "per_hour": m.actions_per_hour,
                    "err_per_hour": m.errors_per_hour,
                    "success_rate": m.success_rate,
                    "warmed_up": m.is_warmed_up,
                }
                for acc_id, m in self._accounts.items()
            },
        }

    @property
    def account_ids(self) -> List[str]:
        return list(self._accounts.keys())