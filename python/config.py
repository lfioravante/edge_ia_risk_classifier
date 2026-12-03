import os
import socket
import struct


def resolve_host_gateway() -> str:
    env_host = os.environ.get("LLM_HOST")
    if env_host:
        return env_host.strip()
    try:
        with open("/proc/net/route", "r", encoding="utf-8") as route_file:
            for line in route_file.readlines()[1:]:
                fields = line.strip().split()
                if len(fields) >= 3 and fields[1] == "00000000":
                    gateway_int = int(fields[2], 16)
                    return socket.inet_ntoa(struct.pack("<L", gateway_int))
    except OSError:
        pass
    return "172.20.0.1"


LLM_HOST = resolve_host_gateway()
LLM_URL = f"http://{LLM_HOST}:8081/v1/chat/completions"
LLM_MODEL = "qwen3.5-0.8b"
LLM_TIMEOUT_SEC = 180
LLM_MAX_TOKENS = 48

ENV_CAMERA_INDEX = os.environ.get("CAMERA_INDEX")

# Resolucao mantida em 480p (640x480) para captura e exibicao web
CAM_WIDTH = 640
CAM_HEIGHT = 480
STREAM_JPEG_QUALITY = 65

# Proporcao 4:3 em multiplos exatos de 28 (48 tokens visuais):
# evita timeout na CPU ARM e preserva detalhes de piscinas e agua parada
VLM_IMG_SIZE = (224, 168)
VLM_JPEG_QUALITY = 70

FLASK_HOST = "0.0.0.0"
FLASK_PORT = 7000
DEFAULT_CONTINUOUS = False

SYSTEM_PROMPT = (
    "Aedes aegypti visual inspector. Describe the scene briefly, then check for "
    "standing water, abandoned pools, green/dirty pool water, puddles, buckets, or tires. "
    "Abandoned or stagnant pools are high risk with water_visible=true. "
    "Reply ONLY JSON: "
    '{"scene":"max 6 words","water_visible":true|false,"risk":"low|medium|high"}.'
)

RISK_TO_CODE = {
    "low": 0.0,
    "medium": 1.0,
    "high": 2.0,
}

RISK_DESCRIPTIONS = {
    "low": "Sem indicios visuais de agua parada ou criadouro.",
    "medium": "Possivel recipiente ou superficie propicia a acumulo de agua.",
    "high": "Alto risco: agua parada ou criadouro detectado na imagem.",
}
