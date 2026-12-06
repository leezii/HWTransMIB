"""PyInstaller 产物的 Qt 裁剪策略。

PySide6 的 PyInstaller hook 会把 Qt/lib 下的框架整批带进产物,即使应用从未
导入 QtQml/QtQuick/QtPdf/QtVirtualKeyboard。本项目只用到 QtCore/QtGui/
QtWidgets/QtNetwork(以及 QtGui 依赖的 QtDBus),其余框架、对应插件与多语言
翻译都应在进入产物前剔除。

策略保持为纯函数,spec 只负责接线;单元测试见 tests/test_qt_trim.py,
产物级断言见 tests/test_packaging.py。
"""
from __future__ import annotations

import re
from collections.abc import Sequence

#: 明确未使用、且体积较大的 Qt 框架名(不带 .framework)。
UNUSED_QT_LIBS: tuple[str, ...] = (
    "QtOpenGL",
    "QtPdf",
    "QtQml",
    "QtQmlMeta",
    "QtQmlModels",
    "QtQmlWorkerScript",
    "QtQuick",
    "QtQuick3D",
    "QtQuickControls2",
    "QtQuickWidgets",
    "QtVirtualKeyboard",
    "QtVirtualKeyboardQml",
)

#: 交给 Analysis(excludes=...) 的 Python 模块名,避免 hook 再把它们拉回来。
UNUSED_PYSIDE6_MODULES: tuple[str, ...] = tuple(
    f"PySide6.{name}" for name in UNUSED_QT_LIBS
)

#: 保留的 Qt 翻译语言(中英);其余语言每种约 100–200KB。
KEPT_TRANSLATION_LANGUAGES: tuple[str, ...] = ("en", "zh_CN", "zh_TW")

#: 只服务虚拟键盘/Qt Quick 的插件目录。
UNUSED_PLUGIN_DIRS: tuple[str, ...] = ("platforminputcontexts",)

#: 依赖 QtPdf 的图像格式插件。
UNUSED_PLUGIN_FILES: tuple[str, ...] = ("imageformats/libqpdf.dylib",)

_FRAMEWORK_RE = re.compile(r"(?:^|/)(Qt[A-Za-z0-9_]+)\.framework(?:/|$)")
_TRANSLATION_RE = re.compile(r"_([a-z]{2}(?:_[A-Z]{2})?)\.qm$")

TocEntry = tuple[str, str, str]


def _framework_name(entry: TocEntry) -> str | None:
    """从 (dest, src, typecode) 中识别框架名,同时覆盖根目录符号链接。"""
    for part in entry[:2]:
        match = _FRAMEWORK_RE.search(part or "")
        if match:
            return match.group(1)
    return None


def _is_unused_framework(entry: TocEntry) -> bool:
    dest = entry[0]
    if dest in UNUSED_QT_LIBS:  # Frameworks 根目录的符号链接,如 "QtQuick"
        return True
    return _framework_name(entry) in UNUSED_QT_LIBS


def _is_unused_pyside_module(entry: TocEntry) -> bool:
    """PySide6/QtQuick.abi3.so 这类绑定模块。"""
    name = entry[0].rsplit("/", 1)[-1]
    stem = name.split(".", 1)[0]
    return name.endswith((".so", ".pyd")) and stem in UNUSED_QT_LIBS


def _is_unused_plugin(entry: TocEntry) -> bool:
    dest = entry[0]
    if any(f"/plugins/{directory}/" in f"/{dest}" for directory in UNUSED_PLUGIN_DIRS):
        return True
    return any(dest.endswith(path) for path in UNUSED_PLUGIN_FILES)


def _is_qml_asset(entry: TocEntry) -> bool:
    dest = entry[0]
    return dest.startswith("PySide6/Qt/qml/") or "/qml/" in dest


def translation_language(filename: str) -> str:
    """从 qtbase_zh_CN.qm 这类文件名解析语言标记;无法识别时返回空串。"""
    match = _TRANSLATION_RE.search(filename)
    return match.group(1) if match else ""


def _is_unkept_translation(entry: TocEntry) -> bool:
    dest = entry[0]
    if "/translations/" not in dest:
        return False
    return translation_language(dest.rsplit("/", 1)[-1]) not in KEPT_TRANSLATION_LANGUAGES


def prune_binaries(entries: Sequence[TocEntry]) -> list[TocEntry]:
    """剔除未使用的 Qt 框架、绑定模块与插件。"""
    return [
        entry
        for entry in entries
        if not (
            _is_unused_framework(entry)
            or _is_unused_pyside_module(entry)
            or _is_unused_plugin(entry)
            or _is_qml_asset(entry)
        )
    ]


def prune_datas(entries: Sequence[TocEntry]) -> list[TocEntry]:
    """剔除未保留语言的翻译、QML 资源,以及已裁剪框架残留的元数据/符号链接。"""
    return [
        entry
        for entry in entries
        if not (
            _is_unused_framework(entry)
            or _is_unkept_translation(entry)
            or _is_qml_asset(entry)
        )
    ]
