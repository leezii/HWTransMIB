"""""日志初始化:写入用户数据目录下的 hwtransmib.log(滚动),并安装全局异常钩子。""

打包产物为 windowed 模式(无控制台),stderr 不可见,因此把关键日志与未捕获
异常落到用户数据目录,便于用户反馈问题。日志初始化是幂等的:重复调用不会
叠加 handler。
"""
from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from hwtransmib import paths

LOG_FILENAME = "hwtransmib.log"
_MAX_BYTES = 1_000_000
_BACKUP_COUNT = 3
_HANDLER_MARKER = "_hwtransmib_handler"
_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def default_log_path(base_dir: Path | None = None) -> Path:
    """返回日志文件路径(默认在 paths.data_dir() 下)。"""
    base = Path(base_dir) if base_dir else paths.data_dir()
    return base / LOG_FILENAME


def setup_logging(base_dir: Path | None = None,
                  level: int = logging.INFO) -> Path:
    """初始化滚动日志文件,返回日志路径。重复调用只保留一个文件 handler。"""
    log_path = default_log_path(base_dir)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    for handler in root.handlers:
        if getattr(handler, _HANDLER_MARKER, False):
            return log_path

    handler = RotatingFileHandler(
        log_path, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    setattr(handler, _HANDLER_MARKER, True)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    root.addHandler(handler)
    # INFO 级别才记录项目日志;root 已有更详细级别时保持不动
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    return log_path


def install_excepthook(
    on_error: Callable[[str], None] | None = None,
) -> None:
    """安装全局异常钩子:写日志,并通过 on_error 回调通知用户(如弹窗)。

    KeyboardInterrupt 交回默认处理,避免 Ctrl+C 也弹错误框。
    """
    logger = logging.getLogger("hwtransmib")

    def _hook(exc_type: type[BaseException], exc_value: BaseException,
              exc_tb: TracebackType | None) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("未捕获异常", exc_info=(exc_type, exc_value, exc_tb))
        if on_error is None:
            return
        try:
            on_error(f"{exc_type.__name__}: {exc_value}")
        except Exception:
            logger.debug("异常提示回调执行失败", exc_info=True)

    sys.excepthook = _hook
