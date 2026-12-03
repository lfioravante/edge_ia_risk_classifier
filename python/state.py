import threading
from datetime import datetime
from config import DEFAULT_CONTINUOUS


class AppState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._continuous_enabled = DEFAULT_CONTINUOUS
        self._status = {
            "code": 0.0,
            "risk": "aguardando",
            "breeding_site_detected": False,
            "reason": "Sistema pronto em 480p. Use o botao para analisar ou ative o modo continuo.",
            "latency_ms": 0.0,
            "source": "init",
            "timestamp": "--:--:--",
            "busy": False,
            "continuous_enabled": DEFAULT_CONTINUOUS,
        }

    def get_status(self) -> dict:
        with self._lock:
            data = dict(self._status)
            data["continuous_enabled"] = self._continuous_enabled
            return data

    def is_busy(self) -> bool:
        with self._lock:
            return bool(self._status.get("busy", False))

    def set_busy(self, busy: bool) -> None:
        with self._lock:
            self._status["busy"] = bool(busy)

    def is_continuous(self) -> bool:
        with self._lock:
            return self._continuous_enabled

    def set_continuous(self, enabled: bool | None = None) -> bool:
        with self._lock:
            if enabled is None:
                self._continuous_enabled = not self._continuous_enabled
            else:
                self._continuous_enabled = bool(enabled)
            self._status["continuous_enabled"] = self._continuous_enabled
            return self._continuous_enabled

    def get_last_code(self) -> float:
        with self._lock:
            code = self._status.get("code", 0.0)
            return float(code if code is not None else 0.0)

    def update_result(self, result: dict) -> dict:
        with self._lock:
            result["timestamp"] = datetime.now().strftime("%H:%M:%S")
            result["busy"] = False
            result["continuous_enabled"] = self._continuous_enabled
            self._status.update(result)
            return dict(self._status)
