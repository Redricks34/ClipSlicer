"""Desktop launcher and PyInstaller onefile entrypoint for ClipSlicer.

Runs the FastAPI backend + in-process worker + built React UI (`frontend/dist`)
inside a native desktop window (via pywebview, Edge/Chrome --app, or system browser).
"""

from __future__ import annotations

import argparse
import faulthandler
import logging
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RuntimePaths:
    frontend_dist: Path
    data_root: Path
    storage_dir: Path
    db_file: Path
    log_file: Path


def resolve_runtime_paths(
    *,
    frozen: bool | None = None,
    meipass: str | None = None,
    data_dir_override: str | None = None,
) -> RuntimePaths:
    is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if is_frozen:
        base_dir = Path(meipass or getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)).resolve()
        frontend_dist = base_dir / "frontend_dist"
        local_base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        new_data_root = local_base / "ClipSlicer"
        legacy_data_root = local_base / "AutoTTVideo"
        default_data_root = (
            legacy_data_root
            if (not new_data_root.exists() and legacy_data_root.exists())
            else new_data_root
        )
    else:
        root_dir = Path(__file__).resolve().parent.parent
        frontend_dist = root_dir / "frontend" / "dist"
        default_data_root = root_dir

    data_root = Path(data_dir_override).resolve() if data_dir_override else default_data_root.resolve()
    storage_dir = data_root / "storage"
    new_db = storage_dir / "clipslicer.db"
    legacy_db = storage_dir / "autottvideo.db"
    db_file = legacy_db if (not new_db.exists() and legacy_db.exists()) else new_db
    return RuntimePaths(
        frontend_dist=frontend_dist.resolve(),
        data_root=data_root,
        storage_dir=storage_dir,
        db_file=db_file,
        log_file=data_root / "app.log",
    )


def load_or_create_secret_key(data_root: Path) -> str:
    data_root.mkdir(parents=True, exist_ok=True)
    key_file = data_root / "secret.key"
    if key_file.exists():
        existing = key_file.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    generated = secrets.token_urlsafe(48)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ClipSlicer Studio Launcher")
    parser.add_argument("--port", type=int, default=0, help="Port for local web/API server (0 = auto)")
    parser.add_argument("--headless", action="store_true", help="Run server without opening GUI window")
    parser.add_argument("--data-dir", type=str, default="", help="Override application data directory")
    return parser.parse_args(argv)


def _find_free_port(start: int = 8765) -> int:
    for port in range(start, start + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return 8765


def _setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    # In PyInstaller --windowed mode, sys.stdout/sys.stderr can be None.
    # Redirect them to the log file so libraries calling .isatty() never crash.
    log_stream = log_file.open("a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_stream
    if sys.stderr is None:
        sys.stderr = log_stream
    try:
        faulthandler.enable(file=log_stream)
    except (OSError, RuntimeError, ValueError):
        log_stream.write("faulthandler.enable skipped\n")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
        force=True,
    )


def _wait_for_health(base_url: str, timeout_sec: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/v1/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except (OSError, urllib.error.URLError, TimeoutError):
            time.sleep(0.25)
    return False


def _find_chromium_app_browser() -> str | None:
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    return None


def _open_ui(url: str, server, server_thread: threading.Thread, data_root: Path) -> None:
    try:
        import webview  # type: ignore[import-not-found]

        webview.create_window("ClipSlicer Studio", url, width=1420, height=900, min_size=(1100, 700))
        webview.start()
        server.should_exit = True
        return
    except (ImportError, RuntimeError, OSError) as exc:
        logging.getLogger("launcher").info("pywebview unavailable (%s), trying Chromium app window", exc)

    browser = _find_chromium_app_browser()
    if browser:
        profile_dir = data_root / "browser_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [
                browser,
                f"--app={url}",
                "--window-size=1420,900",
                f"--user-data-dir={profile_dir}",
            ]
        )
        proc.wait()
        server.should_exit = True
        return

    webbrowser.open(url)
    try:
        server_thread.join()
    except KeyboardInterrupt:
        server.should_exit = True


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    paths = resolve_runtime_paths(data_dir_override=args.data_dir or None)
    paths.storage_dir.mkdir(parents=True, exist_ok=True)
    _setup_logging(paths.log_file)

    secret_key = load_or_create_secret_key(paths.data_root)
    port = args.port if args.port > 0 else _find_free_port()

    # Configure environment BEFORE importing app.main so module-level create_app()
    # does not touch any relative ./storage folder in the current working directory.
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    os.environ["APP_SECRET_KEY"] = secret_key
    os.environ["STORAGE_DIR"] = str(paths.storage_dir)
    os.environ["DATABASE_URL"] = f"sqlite:///{paths.db_file.as_posix()}"
    os.environ["REDIS_URL"] = ""
    os.environ["CORS_ORIGINS"] = f"http://127.0.0.1:{port},http://localhost:{port}"

    if not getattr(sys, "frozen", False):
        backend_dir = Path(__file__).resolve().parent.parent / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))

    import uvicorn
    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        app_secret_key=secret_key,
        database_url=os.environ["DATABASE_URL"],
        redis_url="",
        storage_dir=str(paths.storage_dir),
        cors_origins=os.environ["CORS_ORIGINS"],
    )

    static_dir = paths.frontend_dist if paths.frontend_dist.exists() else None
    app = create_app(settings_override=settings, enable_scheduler=True, static_frontend_dir=static_dir)

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, log_level="info")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    _wait_for_health(url, timeout_sec=25.0)
    logging.getLogger("launcher").info("ClipSlicer started on %s (storage=%s)", url, paths.storage_dir)

    if args.headless:
        try:
            thread.join()
        except KeyboardInterrupt:
            server.should_exit = True
        return

    _open_ui(url, server, thread, paths.data_root)


if __name__ == "__main__":
    main()
