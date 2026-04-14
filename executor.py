"""
⚡ ACTION EXECUTOR — Единая точка выполнения всех действий.
Каждое действие проходит через:
1. Night Mode check
2. Circuit Breaker check
3. Risk Analysis
4. Рекомендуемая пауза
5. ДЕЙСТВИЕ
6. Запись результата
"""

import asyncio
import random
from datetime import datetime
from typing import Callable, Any, Dict, Optional
from colorama import Fore, Style

from core.safety.circuit_breaker import CircuitBreaker
from core.safety.risk_analyzer import RiskAnalyzer, RiskLevel
from core.safety.night_mode import NightMode


class ActionExecutor:
    """⚡ Выполнитель действий с полной защитой"""

    def __init__(
        self,
        circuit_breaker: CircuitBreaker,
        risk_analyzer: RiskAnalyzer,
        night_mode: NightMode,
        logger,
        notifier=None,
    ):
        self.cb = circuit_breaker
        self.risk = risk_analyzer
        self.night = night_mode
        self.logger = logger
        self.notifier = notifier

    async def execute(
        self,
        account_id: str,
        action_name: str,
        callback: Callable,
        *args,
        skip_night_check: bool = False,
        skip_risk_check: bool = False,
        **kwargs,
    ) -> Dict:
        """
        ⚡ Выполнить действие через все фильтры.

        Возвращает:
        {
            "status": "SUCCESS" | "BLOCKED_*" | "ERROR",
            "result": any,
            "duration": float,
            "checks": {...}
        }
        """
        result = {
            "account_id": account_id,
            "action": action_name,
            "timestamp": datetime.now().isoformat(),
            "status": "PENDING",
            "checks": {},
        }

        print(f"\n  {Fore.CYAN}⚡ {action_name} → {account_id}{Style.RESET_ALL}")

        # ── 1. NIGHT MODE ─────────────────────────
        if not skip_night_check:
            can_work = self.night.can_work(account_id)
            result["checks"]["night_mode"] = {"can_work": can_work}

            if not can_work:
                print(f"  {Fore.BLUE}🌙 Ночной режим — действие отложено{Style.RESET_ALL}")
                result["status"] = "BLOCKED_NIGHT"
                self.logger.action(account_id, action_name, "BLOCKED_NIGHT")
                return result

        # ── 2. CIRCUIT BREAKER ────────────────────
        can_proceed = self.cb.can_proceed(account_id)
        result["checks"]["circuit_breaker"] = {"can_proceed": can_proceed}

        if not can_proceed:
            status = self.cb.get_status(account_id)
            recovery = status.get("recovery_minutes")
            print(f"  {Fore.RED}🚨 Circuit Breaker OPEN (восстановление через {recovery} мин){Style.RESET_ALL}")
            result["status"] = "BLOCKED_CIRCUIT_BREAKER"
            self.logger.action(account_id, action_name, "BLOCKED_CB")
            return result

        # ── 3. RISK ANALYSIS ─────────────────────
        if not skip_risk_check:
            risk_level, risk_details = await self.risk.analyze(account_id)
            result["checks"]["risk"] = risk_details

            if risk_level == RiskLevel.CRITICAL:
                print(f"  {Fore.RED}🚨 Риск CRITICAL — действие заблокировано{Style.RESET_ALL}")
                self.cb.record_error(account_id, "CRITICAL risk level", "CRITICAL")
                result["status"] = "BLOCKED_RISK"
                return result

            # Если высокий риск — подождать
            if risk_level == RiskLevel.HIGH:
                pause = await self.risk.get_recommended_pause(account_id)
                if pause > 0:
                    print(f"  {Fore.YELLOW}⏸️  Risk pause: {pause:.0f}с{Style.RESET_ALL}")
                    await asyncio.sleep(pause)

        # ── 4. ПРЕ-ПАУЗА (человеческая) ─────────
        pre_pause = random.uniform(0.5, 2.0)
        await asyncio.sleep(pre_pause)

        # ── 5. ВЫПОЛНЕНИЕ ────────────────────────
        start = datetime.now()
        try:
            if asyncio.iscoroutinefunction(callback):
                action_result = await callback(*args, **kwargs)
            else:
                action_result = callback(*args, **kwargs)

            duration = (datetime.now() - start).total_seconds()

            result["status"] = "SUCCESS"
            result["result"] = action_result
            result["duration"] = duration

            # Записать успех
            self.cb.record_success(account_id)
            self.risk.record_action(account_id)

            print(f"  {Fore.GREEN}✅ {action_name} OK ({duration:.1f}с){Style.RESET_ALL}")
            self.logger.action(account_id, action_name, "SUCCESS", duration=duration)

        except Exception as e:
            duration = (datetime.now() - start).total_seconds()

            result["status"] = "ERROR"
            result["error"] = str(e)
            result["duration"] = duration

            # Записать ошибку
            self.cb.record_error(account_id, str(e), "HIGH")

            print(f"  {Fore.RED}❌ {action_name} ERROR: {e}{Style.RESET_ALL}")
            self.logger.error(account_id, f"{action_name} failed: {e}", severity="HIGH")

        # ── 6. ПОСТ-ПАУЗА ───────────────────────
        post_pause = random.uniform(0.3, 1.5)
        await asyncio.sleep(post_pause)

        return result