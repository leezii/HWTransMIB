"""打包配置守护:随包数据文件必须同时进入 wheel 与 PyInstaller 产物。

v0.8.0 曾因漏配 pysmi 的 .j2 模板导致打包后功能异常。内置模板数据
(kernel/data)同样需要两处配置,用静态断言防止回归。
"""
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA_SRC = "src/hwtransmib/kernel/data"
DATA_DEST = "hwtransmib/kernel/data"
BUNDLE = ROOT / "dist" / "HWTransMIB.app"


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


def test_spec_applies_qt_trim_policy():
    """spec 必须接入 tools/qt_trim:裁剪 Qt 模块不能只靠构建后人工检查。"""
    text = (ROOT / "hwtransmib.spec").read_text(encoding="utf-8")
    assert "tools.qt_trim" in text
    assert "prune_binaries(" in text
    assert "prune_datas(" in text
    assert "UNUSED_PYSIDE6_MODULES" in text


def _translation_language(filename: str) -> str:
    match = re.search(r"_([a-z]{2}(?:_[A-Z]{2})?)\.qm$", filename)
    assert match, f"无法解析翻译文件名: {filename}"
    return match.group(1)


@pytest.mark.skipif(
    sys.platform != "darwin" or not BUNDLE.exists(),
    reason="仅在已构建 macOS 产物时检查产物内容",
)
def test_built_bundle_excludes_unused_qt_modules():
    """构建产物不得包含未使用的 Qt 框架/插件/翻译。"""
    contents = BUNDLE / "Contents"
    qt_lib = contents / "Frameworks" / "PySide6" / "Qt" / "lib"
    plugins = contents / "Frameworks" / "PySide6" / "Qt" / "plugins"

    for name in ("QtCore", "QtGui", "QtWidgets", "QtNetwork"):
        assert (qt_lib / f"{name}.framework").exists(), f"缺少运行必需的 {name}.framework"

    for name in (
        "QtQml",
        "QtQmlMeta",
        "QtQmlModels",
        "QtQmlWorkerScript",
        "QtQuick",
        "QtPdf",
        "QtVirtualKeyboard",
        "QtVirtualKeyboardQml",
        "QtOpenGL",
    ):
        assert not (qt_lib / f"{name}.framework").exists(), f"{name}.framework 应已裁剪"

    assert not (plugins / "platforminputcontexts").exists(), "虚拟键盘插件应已裁剪"
    assert not (plugins / "imageformats" / "libqpdf.dylib").exists(), "PDF 图像插件应已裁剪"

    translations = contents / "Resources" / "PySide6" / "Qt" / "translations"
    if translations.exists():
        languages = {_translation_language(p.name) for p in translations.glob("*.qm")}
        assert languages <= {"en", "zh_CN", "zh_TW"}, f"存在多余翻译: {languages}"



def test_windows_build_uses_ico_icon():
    """PyInstaller 在 Windows 上只接受 .ico(无 Pillow 时不能自动转换 png)。"""
    ico = ROOT / "src" / "hwtransmib" / "ui" / "resources" / "app-icon.ico"
    assert ico.is_file(), "Windows 打包需要 app-icon.ico"

    data = ico.read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00", "不是合法的 ICO 头"

    spec_text = (ROOT / "hwtransmib.spec").read_text(encoding="utf-8")
    assert "app-icon.ico" in spec_text
    assert 'startswith("win")' in spec_text
