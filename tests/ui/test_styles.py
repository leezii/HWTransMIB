"""styles.py 全局样式 + 主题变量替换测试。"""
from PySide6.QtWidgets import QApplication

from hwtransmib.ui import styles as styles_mod
from hwtransmib.ui.styles import apply_app_style, _resolve_qss, _read_theme


def test_apply_app_style_does_not_crash(qtbot):
    """应用全局样式不抛异常。"""
    app = QApplication.instance()
    apply_app_style(app)
    assert app.styleSheet() != ""


def test_apply_app_style_silent_when_missing(qtbot, monkeypatch):
    """QSS 模板解析失败时静默跳过,样式表为空。"""
    monkeypatch.setattr(styles_mod, "_read_qss_template", lambda: None)
    app = QApplication.instance()
    app.setStyleSheet("")  # 重置(session 级共享 app)
    apply_app_style(app)
    assert app.styleSheet() == ""


def test_resolve_qss_no_at_residuals():
    """_resolve_qss 替换后无残留 @变量。"""
    qss = _resolve_qss()
    assert qss != ""
    assert "@" not in qss  # 所有 @变量都已替换


def test_resolve_qss_uses_light_when_forced_light(monkeypatch):
    """强制浅色时,QSS 含浅色背景值。"""
    monkeypatch.setattr(styles_mod, "_is_dark", lambda: False)
    qss = _resolve_qss()
    assert "#f8f9fa" in qss  # 浅色 bg


def test_resolve_qss_uses_dark_when_forced_dark(monkeypatch):
    """强制深色时,QSS 含深色背景值。"""
    monkeypatch.setattr(styles_mod, "_is_dark", lambda: True)
    qss = _resolve_qss()
    assert "#1e1e2e" in qss  # 深色 bg


def test_read_theme_light():
    """浅色主题文件可读,含全部 13 个变量。"""
    theme = _read_theme(False)
    assert theme is not None
    expected_keys = {"bg", "surface", "zebra", "primary", "primary-hover",
                     "primary-pressed", "text", "border", "gridline",
                     "header-bg", "selected", "muted-fill", "error"}
    assert expected_keys <= set(theme.keys())


def test_read_theme_dark():
    """深色主题文件可读,含全部 13 个变量。"""
    theme = _read_theme(True)
    assert theme is not None
    expected_keys = {"bg", "surface", "zebra", "primary", "primary-hover",
                     "primary-pressed", "text", "border", "gridline",
                     "header-bg", "selected", "muted-fill", "error"}
    assert expected_keys <= set(theme.keys())


def test_read_theme_missing_returns_none(monkeypatch):
    """主题文件不存在时返回 None。"""
    monkeypatch.setattr(styles_mod, "_resource_base", lambda: None)
    assert _read_theme(False) is None
