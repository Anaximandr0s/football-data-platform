"""Unit tests for scripts/check_env.py."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path
from unittest.mock import patch

from scripts import check_env

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])


def test_check_python_version() -> None:
    ok_res = check_env.check_python_version((3, 12))
    assert ok_res.ok is True
    assert "3.12" in ok_res.detail

    bad_res = check_env.check_python_version((3, 10))
    assert bad_res.ok is False


def test_check_command_success_and_missing() -> None:
    with patch("subprocess.run", side_effect=FileNotFoundError):
        missing = check_env.check_command(["nonexistent"], "Missing Tool")
        assert missing.ok is False
        assert missing.detail == "command not found"

    fake_proc = type("Proc", (), {"returncode": 0, "stdout": "Docker Compose v2.29.1\n", "stderr": ""})()
    with patch("subprocess.run", return_value=fake_proc):
        ok_res = check_env.check_command(["docker", "compose", "version"], "Docker Compose")
        assert ok_res.ok is True
        assert "v2.29.1" in ok_res.detail

    fail_proc = type("Proc", (), {"returncode": 1, "stdout": "", "stderr": "daemon not running\n"})()
    with patch("subprocess.run", return_value=fail_proc):
        fail_res = check_env.check_command(["docker", "compose", "version"], "Docker Compose")
        assert fail_res.ok is False
        assert "daemon not running" in fail_res.detail


def test_check_disk_space(tmp_path: Path) -> None:
    enough = DiskUsage(total=10 * 1024**3, used=5 * 1024**3, free=5 * 1024**3)
    with patch("shutil.disk_usage", return_value=enough):
        assert check_env.check_disk_space(tmp_path).ok is True

    low = DiskUsage(total=10 * 1024**3, used=9.8 * 1024**3, free=int(0.2 * 1024**3))
    with patch("shutil.disk_usage", return_value=low):
        assert check_env.check_disk_space(tmp_path).ok is False


def test_check_env_file_and_main(tmp_path: Path, capsys) -> None:
    # Missing .env -> warning, still ok
    missing = check_env.check_env_file(tmp_path)
    assert missing.ok is True
    assert missing.warning is True

    # Default password -> warning
    env_file = tmp_path / ".env"
    env_file.write_text("MINIO_ROOT_PASSWORD=minioadmin\n", encoding="utf-8")
    weak = check_env.check_env_file(tmp_path)
    assert weak.warning is True
    assert "minioadmin" in weak.detail

    # Customized .env -> clean pass
    env_file.write_text("MINIO_ROOT_PASSWORD=super_custom_secret_99\n", encoding="utf-8")
    clean = check_env.check_env_file(tmp_path)
    assert clean.ok is True
    assert clean.warning is False

    with patch("scripts.check_env.run_checks", return_value=[clean, weak]):
        code = check_env.main(tmp_path)
        out = capsys.readouterr().out
        assert code == 0
        assert "[ OK ]" in out
        assert "[WARN]" in out

    bad = check_env.CheckResult(name="Docker Compose", ok=False, detail="missing")
    with patch("scripts.check_env.run_checks", return_value=[bad]):
        assert check_env.main(tmp_path) == 1
