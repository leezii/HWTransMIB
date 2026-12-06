"""应用入口。

启动时将内置标准 MIB 库目录加入 PySnmp 搜索路径,
让用户导入私有 MIB 时自动补齐标准依赖(如 SNMPv2-SMI)。
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from hwtransmib.logging_setup import install_excepthook, setup_logging
from hwtransmib.paths import compiled_cache_dir
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui.main_window import MainWindow
from hwtransmib.ui.resources import resource_dir as _resource_dir
from hwtransmib.ui.single_instance import SingleInstance
from hwtransmib.ui.styles import apply_app_style


def _standard_mibs_dir() -> str | None:
    """返回随包分发的标准 MIB 目录。"""
    return _resource_dir("hwtransmib/kernel/standard_mibs")


def _app_icon_path() -> str | None:
    """返回随包分发的应用图标。"""
    path = _resource_dir("hwtransmib/ui/resources")
    if path is None:
        return None
    candidate = Path(path) / "app-icon.png"
    return str(candidate) if candidate.exists() else None


def _compile_cache_dir() -> Path:
    """编译产物持久缓存目录(跨进程复用标准 MIB 编译结果)。"""
    return compiled_cache_dir()


def main() -> int:
    # 单实例保护:已有实例在运行则直接退出,避免并发覆盖用户配置
    instance = SingleInstance()
    if not instance.acquire():
        return 0

    try:
        app = QApplication(sys.argv)

        # 日志落盘 + 全局异常钩子(windowed 打包下 stderr 不可见)
        log_path = setup_logging()

        def _notify_error(message: str) -> None:
            QMessageBox.critical(
                None, "发生未处理的错误",
                f"{message}\n\n详情见日志:{log_path}",
            )

        install_excepthook(on_error=_notify_error)

        # 全局样式(跟随系统深浅)
        apply_app_style(app)
        # 系统切换深浅模式时实时重应用 QSS
        app.styleHints().colorSchemeChanged.connect(
            lambda _: apply_app_style(app)
        )

        # 应用图标(窗口标题栏 + 任务栏)
        icon_path = _app_icon_path()
        if icon_path:
            app.setWindowIcon(QIcon(icon_path))

        sources = []
        std_dir = _standard_mibs_dir()
        if std_dir:
            sources.append(std_dir)

        window = MainWindow(
            import_service=ImportService(
                extra_sources=sources, cache_dir=_compile_cache_dir()
            ),
            user_data=UserData(),
        )
        window.show()
        return app.exec()
    finally:
        instance.release()


if __name__ == "__main__":
    raise SystemExit(main())
