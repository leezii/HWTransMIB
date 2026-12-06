"""打包裁剪策略的单元测试:未使用的 Qt 模块必须在进入产物前被剔除。

产物裁剪此前只在构建后靠人工对比体积,缺少回归保护。这里把
`tools/qt_trim.py` 的策略当纯函数测试,spec 只负责接线。
"""
from tools.qt_trim import (
    KEPT_TRANSLATION_LANGUAGES,
    UNUSED_PYSIDE6_MODULES,
    UNUSED_QT_LIBS,
    prune_binaries,
    prune_datas,
    translation_language,
)

FRAMEWORK = "PySide6/Qt/lib/{name}.framework/Versions/A/{name}"


def _binary(name: str) -> tuple[str, str, str]:
    return (FRAMEWORK.format(name=name), f"/venv/{name}", "BINARY")


def test_unused_list_covers_known_bloat_and_keeps_required_modules():
    """清单必须覆盖体积大户,且不得误伤运行所需的模块。"""
    for name in ("QtQml", "QtQuick", "QtPdf", "QtVirtualKeyboard", "QtOpenGL"):
        assert name in UNUSED_QT_LIBS, f"{name} 应被裁剪"
    for name in ("QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtDBus"):
        assert name not in UNUSED_QT_LIBS, f"{name} 运行必需,不应裁剪"

    assert "PySide6.QtQuick" in UNUSED_PYSIDE6_MODULES
    assert "PySide6.QtPdf" in UNUSED_PYSIDE6_MODULES
    assert "PySide6.QtWidgets" not in UNUSED_PYSIDE6_MODULES


def test_prune_binaries_drops_unused_frameworks_and_keeps_required():
    entries = [
        _binary("QtCore"),
        _binary("QtGui"),
        _binary("QtWidgets"),
        _binary("QtQuick"),
        _binary("QtQml"),
        _binary("QtPdf"),
        _binary("QtVirtualKeyboard"),
        # Frameworks 根目录的符号链接条目
        ("QtQuick", FRAMEWORK.format(name="QtQuick"), "BINARY"),
    ]

    kept = [entry[0] for entry in prune_binaries(entries)]

    assert kept == [FRAMEWORK.format(name=name) for name in ("QtCore", "QtGui", "QtWidgets")]


def test_prune_binaries_drops_qml_and_unmaintained_plugins():
    entries = [
        ("PySide6/Qt/plugins/platforms/libqcocoa.dylib", "/p/cocoa", "BINARY"),
        ("PySide6/Qt/plugins/imageformats/libqjpeg.dylib", "/p/jpeg", "BINARY"),
        (
            "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.dylib",
            "/p/vkb",
            "BINARY",
        ),
        ("PySide6/Qt/plugins/imageformats/libqpdf.dylib", "/p/pdf", "BINARY"),
        ("PySide6/Qt/qml/QtQuick/libqtquickplugin.dylib", "/p/qml", "BINARY"),
    ]

    kept = [entry[0] for entry in prune_binaries(entries)]

    assert kept == [
        "PySide6/Qt/plugins/platforms/libqcocoa.dylib",
        "PySide6/Qt/plugins/imageformats/libqjpeg.dylib",
    ]


def test_prune_binaries_keeps_unrelated_entries():
    entries = [
        ("libpython3.11.dylib", "/python/libpython3.11.dylib", "BINARY"),
        ("pysnmp/smi/mibs/SNMPv2-SMI.py", "/venv/pysnmp/SNMPv2-SMI.py", "DATA"),
    ]
    assert prune_binaries(entries) == entries


def test_translation_language_parses_qt_naming():
    assert translation_language("qtbase_zh_CN.qm") == "zh_CN"
    assert translation_language("qt_zh_TW.qm") == "zh_TW"
    assert translation_language("qt_en.qm") == "en"
    assert translation_language("qtbase_de.qm") == "de"
    assert translation_language("qt_help_fr.qm") == "fr"


def test_prune_datas_keeps_only_zh_and_en_translations():
    entries = [
        ("PySide6/Qt/translations/qtbase_zh_CN.qm", "/t/zh_CN", "DATA"),
        ("PySide6/Qt/translations/qt_help_zh_TW.qm", "/t/zh_TW", "DATA"),
        ("PySide6/Qt/translations/qtbase_en.qm", "/t/en", "DATA"),
        ("PySide6/Qt/translations/qtbase_de.qm", "/t/de", "DATA"),
        ("PySide6/Qt/translations/qt_help_fr.qm", "/t/fr", "DATA"),
        ("hwtransmib/kernel/data/templates.json", "/s/templates.json", "DATA"),
    ]

    kept = [entry[0] for entry in prune_datas(entries)]

    assert kept == [
        "PySide6/Qt/translations/qtbase_zh_CN.qm",
        "PySide6/Qt/translations/qt_help_zh_TW.qm",
        "PySide6/Qt/translations/qtbase_en.qm",
        "hwtransmib/kernel/data/templates.json",
    ]
    assert set(KEPT_TRANSLATION_LANGUAGES) == {"en", "zh_CN", "zh_TW"}


def test_prune_datas_drops_unused_framework_metadata():
    """框架的 Info.plist 与符号链接也来自 datas,不清掉会留下空目录骨架。"""
    entries = [
        (
            "PySide6/Qt/lib/QtQuick.framework/Versions/A/Resources/Info.plist",
            "/q/Info.plist",
            "DATA",
        ),
        ("QtQuick", "PySide6/Qt/lib/QtQuick.framework/Versions/A/QtQuick", "SYMLINK"),
        (
            "PySide6/Qt/lib/QtCore.framework/Versions/A/Resources/Info.plist",
            "/core/Info.plist",
            "DATA",
        ),
        ("QtCore", "PySide6/Qt/lib/QtCore.framework/Versions/A/QtCore", "SYMLINK"),
    ]

    kept = [entry[0] for entry in prune_datas(entries)]

    assert kept == [
        "PySide6/Qt/lib/QtCore.framework/Versions/A/Resources/Info.plist",
        "QtCore",
    ]


def test_prune_datas_drops_qml_directory():
    entries = [
        ("PySide6/Qt/qml/QtQuick/Controls/qmldir", "/q/qmldir", "DATA"),
        ("hwtransmib/kernel/standard_mibs/IF-MIB", "/s/IF-MIB", "DATA"),
    ]
    assert [entry[0] for entry in prune_datas(entries)] == [
        "hwtransmib/kernel/standard_mibs/IF-MIB"
    ]
