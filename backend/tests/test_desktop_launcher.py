from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from desktop.launcher import load_or_create_secret_key, parse_args, resolve_runtime_paths  # noqa: E402


def test_resolve_runtime_paths_dev_mode(tmp_path: Path) -> None:
    paths = resolve_runtime_paths(frozen=False, data_dir_override=str(tmp_path / "appdata"))
    assert paths.frontend_dist.name == "dist"
    assert paths.data_root == (tmp_path / "appdata").resolve()
    assert paths.storage_dir == paths.data_root / "storage"
    assert paths.log_file == paths.data_root / "app.log"


def test_resolve_runtime_paths_frozen_mode(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "meipass"
    (bundle_dir / "frontend_dist").mkdir(parents=True)
    paths = resolve_runtime_paths(
        frozen=True,
        meipass=str(bundle_dir),
        data_dir_override=str(tmp_path / "localdata"),
    )
    assert paths.frontend_dist == (bundle_dir / "frontend_dist").resolve()
    assert paths.storage_dir == (tmp_path / "localdata" / "storage").resolve()


def test_load_or_create_secret_key_persists(tmp_path: Path) -> None:
    key1 = load_or_create_secret_key(tmp_path)
    key2 = load_or_create_secret_key(tmp_path)
    assert len(key1) >= 32
    assert key1 == key2
    assert (tmp_path / "secret.key").exists()


def test_parse_args_defaults_and_overrides() -> None:
    default_args = parse_args([])
    assert default_args.headless is False
    assert default_args.port == 0 or default_args.port >= 8765

    custom = parse_args(["--headless", "--port", "18765", "--data-dir", "C:/temp/data"])
    assert custom.headless is True
    assert custom.port == 18765
    assert custom.data_dir == "C:/temp/data"
