"""Paths and worker commands shared by source and portable builds."""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_worker_state_dir: ContextVar[Path | None] = ContextVar("worker_state_dir", default=None)


def data_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ROKauto"
    return Path(__file__).resolve().parents[1]


def instance_state_dir(base: Path, index: int | None) -> Path:
    return base if index in (None, 0) else base / "instances" / str(index)


def base_state_dir() -> Path:
    return Path(os.environ.get("ROK_STATE_DIR") or data_root() / "state")


def worker_state_dir(index: int) -> Path:
    base = base_state_dir()
    return base if os.environ.get("ROK_STATE_DIR") else instance_state_dir(base, index)


@contextmanager
def use_worker_state(index: int) -> Iterator[None]:
    token = _worker_state_dir.set(worker_state_dir(index))
    try:
        yield
    finally:
        _worker_state_dir.reset(token)


def worker_state_file(default: Path) -> Path:
    directory = _worker_state_dir.get()
    return directory / default.name if directory is not None else default


def worker_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).with_name("ROKauto-worker.exe"))]
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        candidate = str(Path(exe).with_name("python.exe"))
        if Path(candidate).is_file():
            exe = candidate
    return [exe, "-u", "-m", "rok_automation"]
