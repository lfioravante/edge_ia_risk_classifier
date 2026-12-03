import json
import re
import threading
import time
import requests
from config import (
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_TIMEOUT_SEC,
    LLM_URL,
    RISK_DESCRIPTIONS,
    RISK_TO_CODE,
    SYSTEM_PROMPT,
)

HIGH_RISK_TERMS = (
    "abandoned pool",
    "swimming pool",
    "pool",
    "piscina",
    "stagnant",
    "standing water",
    "dirty water",
    "green water",
    "murky water",
    "algae",
    "puddle",
    "pond",
    "waterlogged",
    "agua parada",
    "agua suja",
    "agua verde",
    "criadouro",
    "larva",
)

MEDIUM_RISK_TERMS = (
    "bucket",
    "tire",
    "tyre",
    "barrel",
    "tank",
    "basin",
    "container",
    "bottle",
    "flowerpot",
    "saucer",
    "balde",
    "pneu",
    "garrafa",
    "vaso",
    "water",
    "agua",
    "wet",
    "damp",
)


class VisionClassifier:
    def __init__(self, camera, state) -> None:
        self._camera = camera
        self._state = state
        self._session = requests.Session()
        self._inference_lock = threading.Lock()

    @staticmethod
    def _parse_bool(value) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "yes", "sim")
        return False

    @classmethod
    def parse_verdict(cls, raw_text: str) -> tuple[float, str, bool, str]:
        cleaned = raw_text.strip()
        data = None

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            match = re.search(r"\{.*?\}", cleaned, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, dict):
                        data = parsed
                except json.JSONDecodeError:
                    data = None

        scene = ""
        water_visible = False
        risk_str = ""

        if data is not None:
            scene = str(data.get("scene") or data.get("reason") or "").strip()
            water_visible = cls._parse_bool(
                data.get("water_visible", data.get("breeding_site_detected", False))
            )
            raw_risk = str(data.get("risk", "")).strip().lower()
            m_risk = re.search(r"\b(high|medium|low)\b", raw_risk)
            risk_str = m_risk.group(1) if m_risk else ""
        else:
            scene = cleaned[:120]
            m_risk = re.search(r"\b(high|medium|low)\b", cleaned.lower())
            risk_str = m_risk.group(1) if m_risk else ""

        scene_lower = scene.lower()
        has_high_term = any(term in scene_lower for term in HIGH_RISK_TERMS)
        has_medium_term = any(term in scene_lower for term in MEDIUM_RISK_TERMS)

        if water_visible or has_high_term:
            risk_str = "high"
            detected = True
        elif risk_str == "high":
            detected = True
        elif has_medium_term and risk_str in ("", "low"):
            risk_str = "medium"
            detected = False
        elif risk_str in RISK_TO_CODE:
            detected = False
        else:
            return -1.0, "invalid", False, f"Saida inesperada: {cleaned[:60]}"

        reason_text = scene if scene else RISK_DESCRIPTIONS[risk_str]
        return RISK_TO_CODE[risk_str], risk_str, detected, reason_text

    def classify(
        self,
        temp_c: float | None = None,
        humidity_pct: float | None = None,
        image_b64: str | None = None,
        source: str = "web",
        non_blocking: bool = False,
    ) -> dict:
        acquired = self._inference_lock.acquire(blocking=not non_blocking)
        if not acquired:
            return self._state.get_status()

        try:
            vlm_b64 = (
                self._camera.get_vlm_frame_base64()
                if image_b64 is None
                else self._camera.encode_uploaded_base64(image_b64)
            )

            if not vlm_b64:
                return self._state.update_result(
                    {
                        "code": -1.0,
                        "risk": "camera_error",
                        "breeding_site_detected": False,
                        "reason": "Camera ainda nao forneceu quadro valido.",
                        "latency_ms": 0.0,
                        "source": source,
                    }
                )

            # Sinaliza inferencia ativa para pausar a camera e o polling de imagem
            self._state.set_busy(True)

            has_dht = (
                temp_c is not None
                and humidity_pct is not None
                and float(temp_c) > -100.0
                and float(humidity_pct) >= 0.0
            )
            user_text = (
                f"Describe the scene and check for pools, stagnant water, or mosquito breeding sites. "
                f"Ambient data: {float(temp_c):.0f}C, {float(humidity_pct):.0f}% humidity. Return JSON only."
                if has_dht
                else "Describe the scene and check for pools, stagnant water, or mosquito breeding sites. Return JSON only."
            )

            req_body = {
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_text},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{vlm_b64}"},
                            },
                        ],
                    },
                ],
                "max_tokens": LLM_MAX_TOKENS,
                "temperature": 0.0,
                "cache_prompt": True,
                "response_format": {"type": "json_object"},
            }

            t0 = time.perf_counter()
            try:
                response = self._session.post(
                    LLM_URL, json=req_body, timeout=LLM_TIMEOUT_SEC
                )
                response.raise_for_status()
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                raw_content = response.json()["choices"][0]["message"]["content"]
                print(f"[VLM-RAW] {raw_content}", flush=True)
                code, risk_str, detected, reason = self.parse_verdict(raw_content)
                result = {
                    "code": code,
                    "risk": risk_str,
                    "breeding_site_detected": detected,
                    "reason": reason,
                    "latency_ms": latency_ms,
                    "source": source,
                }
            except Exception as exc:
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                print(f"[VLM-ERR] {exc}", flush=True)
                result = {
                    "code": -1.0,
                    "risk": "error",
                    "breeding_site_detected": False,
                    "reason": str(exc),
                    "latency_ms": latency_ms,
                    "source": source,
                }

            return self._state.update_result(result)
        finally:
            self._state.set_busy(False)
            self._inference_lock.release()
