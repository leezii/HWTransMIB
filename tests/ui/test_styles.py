"""styles.py 全局样式加载测试。"""
from PySide6.QtWidgets import QApplication

from hwtransmib.ui.styles import apply_app_style


def test_apply_app_style_does_not_crash(qtbot):
    """应用全局样式不抛异常(随包 styles.qss 必然存在)。"""
    app = QApplication.instance()
    apply_app_style(app)
    assert app.styleSheet() != ""


def test_apply_app_style_silent_when_missing(qtbot, monkeypatch):
    """QSS 文件解析失败时静默跳过,不抛异常。"""
    from hwtransmib.ui import styles as styles_mod
    monkeypatch.setattr(styles_mod, "_qss_path", lambda: None)
    app = QApplication.instance()
    app.setStyleSheet("")  # 重置:避免上一用例残留样式(session 级共享 app)
    apply_app_style(app)
    assert app.styleSheet() == ""
