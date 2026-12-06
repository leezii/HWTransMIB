"""打包配置守护:随包数据文件必须同时进入 wheel 与 PyInstaller 产物。

v0.8.0 曾因漏配 pysmi 的 .j2 模板导致打包后功能异常。内置模板数据
(kernel/data)同样需要两处配置,用静态断言防止回归。
"""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_SRC = "src/hwtransmib/kernel/data"
DATA_DEST = "hwtransmib/kernel/data"


def test_pyproject_force_include_covers_kernel_data():
    """uv_build 的 force-include 必须包含 kernel/data(wheel 内容)。"""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    force = data["tool"]["uv"]["build-backend"]["force-include"]
    assert force.get(DATA_SRC) == DATA_DEST


def test_spec_datas_covers_kernel_data():
    """PyInstaller spec 的 datas 必须包含 kernel/data(单文件产物内容)。"""
    text = (ROOT / "hwtransmib.spec").read_text(encoding="utf-8")
    assert DATA_SRC in text
    assert DATA_DEST in text


def test_pre_commit_config_covers_lint_and_types():
    """pre-commit 配置存在且包含 ruff + mypy 钩子。"""
    text = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "ruff-pre-commit" in text
    assert "id: ruff" in text
    assert "id: mypy" in text


def test_macos_build_uses_onedir():
    """macOS 必须用 COLLECT + BUNDLE(onefile + .app 在 PyInstaller 7 会报错)。"""
    text = (ROOT / "hwtransmib.spec").read_text(encoding="utf-8")
    assert "COLLECT(" in text
    assert "exclude_binaries=True" in text
    assert "BUNDLE(" in text
