# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。可复现,跨平台。

本地(macOS): pyinstaller hwtransmib.spec
CI: 各平台用本 spec(datas 自动适配,无需分隔符)。
"""
import sys

from PyInstaller.utils.hooks import collect_data_files

# Qt 裁剪策略放在 tools/qt_trim.py(纯函数,有单元测试与产物断言)。
# SPECPATH 由 PyInstaller 注入,指向本文件所在目录。
sys.path.insert(0, globals().get("SPECPATH", "."))
from tools.qt_trim import (  # noqa: E402
    UNUSED_PYSIDE6_MODULES,
    prune_binaries,
    prune_datas,
)

block_cipher = None


def _icon_path() -> str:
    """按平台选择图标格式:macOS .icns、Windows .ico、其余 .png。

    PyInstaller 在 Windows 只接受 .ico;Pillow 已从开发依赖移除,不能再
    依赖它把 png 自动转 ico。
    """
    base = "src/hwtransmib/ui/resources"
    if sys.platform == "darwin":
        return f"{base}/app-icon.icns"
    if sys.platform.startswith("win"):
        return f"{base}/app-icon.ico"
    return f"{base}/app-icon.png"

a = Analysis(
    ["src/hwtransmib/ui/app.py"],
    pathex=["src"],
    binaries=[],
    datas=[
        ("src/hwtransmib/kernel/standard_mibs", "hwtransmib/kernel/standard_mibs"),
        # 公共 OID 模板数据(索引列预填),运行时经 resource_dir 定位。
        ("src/hwtransmib/kernel/data", "hwtransmib/kernel/data"),
        ("src/hwtransmib/ui/resources", "hwtransmib/ui/resources"),
        # pysmi 的 Jinja2 模板(.j2):运行时编译纯文本 MIB 时需要。
        # PySnmpCodeGen 用 FileSystemLoader 按 __file__/templates 查找模板,
        # 缺失会导致导入外部 MIB 时报 "找不到 mib-definitions.j2"。
        # collect_data_files 自动收集 pysmi 包内所有非 .py 数据文件并保持目录结构。
        *collect_data_files("pysmi"),
    ],
    hiddenimports=["PySide6"],
    hookspath=[],
    runtime_hooks=[],
    excludes=list(UNUSED_PYSIDE6_MODULES),
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# 未使用的 Qt 框架、绑定模块、插件与多余语言翻译在打包前剔除。
a.binaries = prune_binaries(a.binaries)
a.datas = prune_datas(a.datas)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# macOS 用 onedir(.app bundle);其他平台单文件
# 注:PyInstaller 6.16+ 已弃用 onefile + macOS .app 组合(v7 将报错),
# 故 macOS 改为 COLLECT + BUNDLE(产物仍是单个 .app 目录,可直接分发)。
if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="hwtransmib",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        runtime_tmpdir=None,
        console=False,
        icon=_icon_path(),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name="hwtransmib",
    )
    app = BUNDLE(
        coll,
        name="HWTransMIB.app",
        icon=_icon_path(),
        bundle_identifier="com.hwtransmib.app",
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name="hwtransmib",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        runtime_tmpdir=None,
        console=False,
        icon=_icon_path(),
    )
