"""测试共用工具(不依赖 pytest fixture)。

此前 `_patch_dialog` 在 3 个 UI 测试文件里各写一份,统一放这里。
窗口工厂 `make_window` 是 fixture,放在 tests/conftest.py。
"""
from __future__ import annotations

from hwtransmib.ui import main_window as mw


def patch_dialog(monkeypatch, paths, record_dirs=None):
    """替换 QFileDialog.getOpenFileNames,返回给定 paths。"""

    def _dialog(parent, caption, directory, file_filter):
        if record_dirs is not None:
            record_dirs.append(directory)
        return paths, ""

    monkeypatch.setattr(mw.QFileDialog, "getOpenFileNames", staticmethod(_dialog))
