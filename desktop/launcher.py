"""Desktop launcher for AutoTTVideo.

Runs the exact same FastAPI backend + in-process worker + built React UI (`frontend/dist`)
inside a native desktop window (via pywebview) or opens the default system browser.
"""

from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def _find_free_port(start: int = 8765) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return 0


def main() -> None:
    port = _find_free_port()
    storage_dir = ROOT_DIR / "storage"
    settings = Settings(
        database_url=f"sqlite:///{(storage_dir / 'autottvideo.db').as_posix()}",
        redis_url="",
        storage_dir=str(storage_dir),
        cors_origins=f"http://127.0.0.1:{port},http://localhost:{port}",
    )

    static_dir = FRONTEND_DIST if FRONTEND_DIST.exists() else None
    app = create_app(settings_override=settings, enable_scheduler=True, static_frontend_dir=static_dir)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    time.sleep(1.0)

    try:
        import webview  # type: ignore[import-not-found]

        webview.create_window("AutoTTVideo Studio", url, width=1420, height=900)
        webview.start()
        server.should_exit = True
    except ImportError:
        webbrowser.open(url)
        print(f"AutoTTVideo запущен на {url} (нажмите Ctrl+C для выхода)")
        try:
            thread.join()
        except KeyboardInterrupt:
            server.should_exit = True


if __name__ == "__main__":
    main()
