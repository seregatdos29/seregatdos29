"""
🔄 PROXY ROTATOR — Ротация прокси между аккаунтами
Если прокси меньше чем аккаунтов — распределяет по кругу.
Если прокси падает — переключает на резервный.
"""

from typing import Dict, Optional, List
from datetime import datetime


class ProxyRotator:
    """🔄 Ротация и распределение прокси"""

    def __init__(self):
        # Привязка: account_id → proxy_key
        self._bindings: Dict[str, str] = {}

        # История ротаций
        self._history: List[dict] = []

    def bind(self, account_id: str, proxy_key: str):
        """Привязать прокси к аккаунту"""
        old = self._bindings.get(account_id)
        self._bindings[account_id] = proxy_key

        if old and old != proxy_key:
            self._history.append({
                "ts": datetime.now().isoformat(),
                "account": account_id,
                "from": old,
                "to": proxy_key,
                "reason": "rotation",
            })

    def get_binding(self, account_id: str) -> Optional[str]:
        """Получить текущий proxy_key для аккаунта"""
        return self._bindings.get(account_id)

    def auto_bind(
        self,
        account_ids: List[str],
        available_proxy_keys: List[str],
    ):
        """
        Автоматически распределить прокси по аккаунтам.
        Если прокси меньше — по кругу.
        """
        if not available_proxy_keys:
            return

        for i, acc_id in enumerate(sorted(account_ids)):
            proxy_key = available_proxy_keys[i % len(available_proxy_keys)]
            self.bind(acc_id, proxy_key)

    def failover(
        self,
        account_id: str,
        failed_proxy_key: str,
        available_proxy_keys: List[str],
    ) -> Optional[str]:
        """
        Переключить аккаунт на другой прокси (если текущий упал).
        Возвращает новый proxy_key или None если вариантов нет.
        """
        # Найти альтернативу
        for key in available_proxy_keys:
            if key != failed_proxy_key:
                self.bind(account_id, key)
                self._history.append({
                    "ts": datetime.now().isoformat(),
                    "account": account_id,
                    "from": failed_proxy_key,
                    "to": key,
                    "reason": "failover",
                })
                return key

        return None

    @property
    def bindings(self) -> Dict[str, str]:
        return dict(self._bindings)

    @property
    def history(self) -> List[dict]:
        return list(self._history)