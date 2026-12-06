"""构建产物启动冒烟:打包后必须真的能起来,而不只是文件体积变小。

用 offscreen 平台 + 临时 HOME 运行 dist 里的可执行文件,确认进程能活过初始化
并写出日志文件;CI 未构建 dist 时自动跳过。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist" / "HWTransMIB.app"
BUNDLE_EXE = BUNDLE / "Contents" / "MacOS" / "hwtransmib"
SMOKE_HOME = ROOT / "build" / "smoke-home"
STARTUP_GRACE_SECONDS = 20  # 上限
MIN_ALIVE_SECONDS = 3  # 日志出现后再确认存活一小段时间


def _another_instance_running() -> bool:
    if shutil.which("pgrep") is None:
        return False
    result = subprocess.run(
        ["pgrep", "-f", "HWTransMIB.app/Contents/MacOS/hwtransmib"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


pytestmark = [
    pytest.mark.skipif(
        sys.platform != "darwin" or not BUNDLE_EXE.exists(),
        reason="仅在已构建 macOS 产物时运行",
    ),
    pytest.mark.skipif(
        _another_instance_running(),
        reason="本机已有 HWTransMIB 实例在运行(单实例锁会让它立即退出)",
    ),
]


def test_bundle_starts_and_logs(tmp_path: Path) -> None:
    home = SMOKE_HOME
    home.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "HOME": str(home),
        "QT_QPA_PLATFORM": "offscreen",
    }

    process = subprocess.Popen(
        [str(BUNDLE_EXE)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        started = time.monotonic()
        deadline = started + STARTUP_GRACE_SECONDS
        log_path = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            # 日志文件出现即说明已进入初始化;再确认存活几秒即可收工,
            # 不必固定等满宽限期(启动通常 2-3 秒)。
            log_files = list(home.rglob("hwtransmib.log"))
            if log_files and time.monotonic() - started >= MIN_ALIVE_SECONDS:
                log_path = log_files[0]
                break
            time.sleep(0.1)
        assert process.poll() is None, (
            "打包产物启动后立即退出(退出码 "
            f"{process.poll()})。\nstderr:\n{process.stderr.read() if process.stderr else ''}"
        )

        assert log_path is not None, "启动后未生成日志文件,可能未进入应用初始化流程"
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
        assert "Traceback" not in log_text, f"启动日志出现异常:\n{log_text[-2000:]}"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
