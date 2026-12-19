"""Pre-flight environment checks for MatchLens local deployment."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MIN_PYTHON = (3, 11)
MIN_DISK_GB = 1.0
DEFAULT_SECRETS = ("changeme", "password", "minioadmin", "postgres")


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single pre-flight environment check."""

    name: str
    ok: bool
    detail: str
    warning: bool = False


def check_python_version(version_info: tuple[int, int] | None = None) -> CheckResult:
    """Verify Python meets the 3.11+ requirement."""
    ver = version_info or (sys.version_info.major, sys.version_info.minor)
    ok = ver >= MIN_PYTHON
    label = f"{ver[0]}.{ver[1]}"
    return CheckResult(
        name="Python >= 3.11",
        ok=ok,
        detail=f"detected {label}" if ok else f"detected {label} (requires 3.11+)",
    )


def check_command(cmd: list[str], label: str) -> CheckResult:
    """Verify an external CLI tool runs and exits cleanly."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return CheckResult(name=label, ok=False, detail="command not found")

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()
        msg = err[0] if err else f"exit code {proc.returncode}"
        return CheckResult(name=label, ok=False, detail=msg)

    out = proc.stdout.strip().splitlines()
    return CheckResult(name=label, ok=True, detail=out[0] if out else "available")


def check_disk_space(path: Path = Path("."), min_gb: float = MIN_DISK_GB) -> CheckResult:
    """Verify sufficient free disk space for match datasets and Docker volumes."""
    usage = shutil.disk_usage(path)
    free_gb = usage.free / (1024**3)
    ok = free_gb >= min_gb
    return CheckResult(
        name=f"Free disk >= {min_gb:.1f} GB",
        ok=ok,
        detail=f"{free_gb:.1f} GB available",
    )


def check_env_file(root: Path = Path(".")) -> CheckResult:
    """Check if .env exists and warn if placeholder passwords remain."""
    env_path = root / ".env"
    if not env_path.exists():
        return CheckResult(
            name=".env configuration",
            ok=True,
            warning=True,
            detail="missing (will be created from .env.example on 'make up')",
        )

    weak: list[str] = []
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        _, value = line.split("=", 1)
        normalized_value = value.strip().strip("'\"").lower()
        for token in DEFAULT_SECRETS:
            if token in normalized_value and token not in weak:
                weak.append(token)

    if weak:
        return CheckResult(
            name=".env configuration",
            ok=True,
            warning=True,
            detail=f"present, but default secret token(s) detected: {', '.join(weak)}",
        )
    return CheckResult(name=".env configuration", ok=True, detail="present and customized")


def run_checks(root: Path = Path(".")) -> list[CheckResult]:
    """Run all local environment prerequisite checks."""
    return [
        check_python_version(),
        check_command(["make", "--version"], "GNU Make"),
        check_command(["docker", "compose", "version"], "Docker Compose"),
        check_disk_space(root),
        check_env_file(root),
    ]


def main(root: Path = Path(".")) -> int:
    """Print pre-flight report and return 0 if all required checks pass."""
    results = run_checks(root)
    failed = False
    for res in results:
        if not res.ok:
            tag = "[FAIL]"
            failed = True
        elif res.warning:
            tag = "[WARN]"
        else:
            tag = "[ OK ]"
        print(f"{tag} {res.name}: {res.detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
