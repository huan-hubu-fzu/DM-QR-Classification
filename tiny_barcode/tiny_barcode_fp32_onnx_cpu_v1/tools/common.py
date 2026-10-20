from __future__ import annotations

import contextlib
import json
import os
import platform
import shutil
import sys
import time
from pathlib import Path


class TeeStream:
    """Write terminal output to both console and a log file."""

    def __init__(self, *streams) -> None:
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            stream.write(data)
            stream.flush()
        return len(data)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()

    def isatty(self) -> bool:
        return any(getattr(stream, "isatty", lambda: False)() for stream in self.streams)


@contextlib.contextmanager
def tee_to_log(log_path: Path):
    """Mirror stdout/stderr into log_path.

    This implementation is robust on Windows. If a .bat file or an editor has locked
    the target log file, it automatically falls back to a process-specific log file
    instead of crashing with PermissionError.
    """
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    actual_log_path = log_path
    try:
        f = actual_log_path.open("w", encoding="utf-8")
    except PermissionError:
        actual_log_path = log_path.with_name(f"{log_path.stem}_python_{os.getpid()}{log_path.suffix}")
        print(
            f"[warn] log file is locked: {log_path}\n"
            f"[warn] writing Python tee log to: {actual_log_path}",
            file=getattr(sys, "__stderr__", sys.stderr),
        )
        f = actual_log_path.open("w", encoding="utf-8")

    try:
        tee_out = TeeStream(sys.stdout, f)
        tee_err = TeeStream(sys.stderr, f)
        with contextlib.redirect_stdout(tee_out), contextlib.redirect_stderr(tee_err):
            yield actual_log_path
    finally:
        f.close()


def project_root_from_tools_file(file_path: str | Path) -> Path:
    return Path(file_path).resolve().parents[1]


def ensure_dir(path: str | Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def archive_latest_and_create(result_root: str | Path, latest_name: str = "latest") -> tuple[Path, dict | None]:
    result_root = ensure_dir(result_root)
    latest = result_root / latest_name
    archived = None
    if latest.exists():
        ts = time.strftime("%Y%m%d_%H%M%S")
        target = result_root / f"{latest_name}_{ts}"
        i = 1
        while target.exists():
            target = result_root / f"{latest_name}_{ts}_{i:02d}"
            i += 1
        shutil.move(str(latest), str(target))
        archived = {"from": str(latest), "to": str(target)}
        print(f"Archived previous result: {latest} -> {target}")
    latest.mkdir(parents=True, exist_ok=False)
    print(f"New result dir: {latest}")
    return latest, archived


def current_result_dir(project_dir: str | Path, subdir: str = "results") -> Path:
    result_dir = Path(project_dir) / subdir / "latest"
    result_dir.mkdir(parents=True, exist_ok=True)
    return result_dir


def save_json(obj, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def env_report() -> dict:
    info = {
        "python": sys.version.replace("\n", " "),
        "platform": sys.platform,
        "platform_detail": platform.platform(),
    }
    try:
        import torch
        info["torch"] = torch.__version__
    except Exception as exc:
        info["torch"] = f"unavailable: {exc}"
    try:
        import onnxruntime as ort
        info["onnxruntime"] = ort.__version__
        info["ort_available_providers"] = ort.get_available_providers()
    except Exception as exc:
        info["onnxruntime"] = f"unavailable: {exc}"
        info["ort_available_providers"] = []
    return info


def print_env_report(project_dir: Path | None = None) -> None:
    info = env_report()
    if project_dir is not None:
        print(f"Project dir    : {project_dir}")
    print(f"Python         : {info['python'].split()[0]}")
    print(f"Platform       : {info['platform']}")
    print(f"PyTorch        : {info['torch']}")
    print(f"ONNX Runtime   : {info['onnxruntime']}")
    print(f"ORT providers  : {info['ort_available_providers']}")
