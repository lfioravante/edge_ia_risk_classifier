import sys
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from bridge_service import register_bridge
from camera import CameraService
from classifier import VisionClassifier
from config import FLASK_HOST, FLASK_PORT, LLM_URL
from state import AppState
from web import create_app


def main() -> None:
    print(f"[Init] Arquitetura modular 480p iniciada -> {LLM_URL}", flush=True)

    state = AppState()
    camera = CameraService(state)
    classifier = VisionClassifier(camera, state)
    app_runner, _bridge = register_bridge(classifier, state)

    camera.start()

    flask_app = create_app(camera, classifier, state)
    web_thread = threading.Thread(
        target=lambda: flask_app.run(
            host=FLASK_HOST,
            port=FLASK_PORT,
            debug=False,
            use_reloader=False,
            threaded=True,
        ),
        daemon=True,
    )
    web_thread.start()

    app_runner.run(user_loop=lambda: None)


if __name__ == "__main__":
    main()
