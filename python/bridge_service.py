import threading
import time

try:
    from arduino.app_utils import App, Bridge
except ImportError:
    from arduino_app_cli_bridge import App, Bridge

AUTO_INTERVAL_SEC = 60.0
CODE_THINKING = 9.0


def register_bridge(classifier, state):
    bridge = Bridge()
    auto_lock = threading.Lock()
    last_auto_ts = 0.0

    def _run_auto_inference(temp_c: float, humidity_pct: float) -> None:
        result = classifier.classify(
            temp_c=temp_c,
            humidity_pct=humidity_pct,
            source="mcu-continuous",
            non_blocking=True,
        )
        print(
            f"[Bridge-Auto] risk={result['risk']} ({result['code']}) "
            f"em {result['latency_ms']} ms | {result['reason']}",
            flush=True,
        )

    def sync_state(temp_c, humidity_pct) -> float:
        nonlocal last_auto_ts

        if state.is_busy():
            return CODE_THINKING

        if state.is_continuous():
            now = time.monotonic()
            with auto_lock:
                should_trigger = (now - last_auto_ts) >= AUTO_INTERVAL_SEC
                if should_trigger:
                    last_auto_ts = now

            if should_trigger:
                state.set_busy(True)
                threading.Thread(
                    target=_run_auto_inference,
                    args=(temp_c, humidity_pct),
                    daemon=True,
                ).start()
                return CODE_THINKING

        return state.get_last_code()

    bridge.provide("sync_state", sync_state)
    bridge.provide("classify_vision", sync_state)
    return App, bridge
