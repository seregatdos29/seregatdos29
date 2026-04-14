"""
🧠 RISK ANALYZER — Анализ рисков перед каждым действием
Оценивает: скорость, частоту, аномалии, время суток.
"""

import asyncio
from datetime import datetime
from typing import Tuple, Dict
from enum import Enum
from colorama import Fore, Style

from config.settings import settings


class RiskLevel(Enum):
    LOW = "🟢 LOW"
    MEDIUM = "🟡 MEDIUM"
    HIGH = "🔴 HIGH"
    CRITICAL = "🚨 CRITICAL"


class RiskAnalyzer:
    """🧠 Анализатор рисков"""

    def __init__(self, logger):
        self.logger = logger
        self._action_history: Dict[str, list] = {}  # account_id → [timestamps]

    def record_action(self, account_id: str):
        """Записать действие"""
        if account_id not in self._action_history:
            self._action_history[account_id] = []
        self._action_history[account_id].append(datetime.now())

        # Хранить только последние 100
        self._action_history[account_id] = self._action_history[account_id][-100:]

    async def analyze(self, account_id: str) -> Tuple[RiskLevel, Dict]:
        """
        🧠 Полный анализ риска.
        Возвращает (уровень, детали).
        """
        details = {"factors": {}}
        total_score = 0

        # Фактор 1: Скорость ��ействий (actions per hour)
        aph = self._actions_per_hour(account_id)
        aph_score = 0
        if aph > settings.max_actions_per_hour:
            aph_score = 40
        elif aph > settings.max_actions_per_hour * 0.7:
            aph_score = 20
        details["factors"]["actions_per_hour"] = {"value": aph, "score": aph_score}
        total_score += aph_score

        # Фактор 2: Время суток (ночью = рискованнее)
        hour = datetime.now().hour
        time_score = 0
        if settings.night_start <= hour or hour < settings.night_end:
            time_score = 25  # Ночь — подозрительно
        details["factors"]["time_of_day"] = {"hour": hour, "score": time_score}
        total_score += time_score

        # Фактор 3: Паузы между действиями
        min_pause = self._min_pause_minutes(account_id)
        pause_score = 0
        if min_pause is not None:
            if min_pause < 1:
                pause_score = 35
            elif min_pause < 3:
                pause_score = 15
        details["factors"]["min_pause_minutes"] = {"value": min_pause, "score": pause_score}
        total_score += pause_score

        # Итоговый уровень
        if total_score >= 80:
            level = RiskLevel.CRITICAL
        elif total_score >= 50:
            level = RiskLevel.HIGH
        elif total_score >= 25:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        details["total_score"] = total_score
        details["level"] = level.value

        self.logger.risk(account_id, level.name, f"Risk score: {total_score}", score=total_score)

        return level, details

    async def get_recommended_pause(self, account_id: str) -> float:
        """⏸️ Рекомендуемая пауза (секунды)"""
        level, _ = await self.analyze(account_id)

        pauses = {
            RiskLevel.LOW: 0,
            RiskLevel.MEDIUM: 30,
            RiskLevel.HIGH: 120,
            RiskLevel.CRITICAL: 300,
        }
        return pauses.get(level, 0)

    def _actions_per_hour(self, account_id: str) -> int:
        """Дейс��вий за последний час"""
        history = self._action_history.get(account_id, [])
        cutoff = datetime.now().replace(second=0, microsecond=0)
        from datetime import timedelta
        cutoff = cutoff - timedelta(hours=1)
        return sum(1 for ts in history if ts > cutoff)

    def _min_pause_minutes(self, account_id: str) -> float:
        """Минимальная пауза между действиями (минуты)"""
        history = self._action_history.get(account_id, [])
        if len(history) < 2:
            return None
        min_pause = float("inf")
        for i in range(1, len(history)):
            diff = (history[i] - history[i - 1]).total_seconds() / 60
            min_pause = min(min_pause, diff)
        return round(min_pause, 2)