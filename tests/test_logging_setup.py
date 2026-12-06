"""日志初始化与全局异常钩子测试。"""
import logging
import sys

import pytest

from hwtransmib.logging_setup import install_excepthook, setup_logging


@pytest.fixture(autouse=True)
def _reset_root_logger():
    """测试后移除本模块新增的 root handler,避免污染其他用例。"""
    root = logging.getLogger()
    before = list(root.handlers)
    before_level = root.level
    yield
    for handler in list(root.handlers):
        if handler not in before:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(before_level)


def test_setup_logging_writes_file(tmp_path):
    """setup_logging 创建日志文件并写入日志。"""
    path = setup_logging(tmp_path)
    assert path == tmp_path / "hwtransmib.log"

    logging.getLogger("hwtransmib.test").info("hello-log-line")

    assert "hello-log-line" in path.read_text(encoding="utf-8")


def test_setup_logging_is_idempotent(tmp_path):
    """重复调用只保留一个文件 handler(不会重复写日志)。"""
    setup_logging(tmp_path)
    setup_logging(tmp_path)

    handlers = [
        h for h in logging.getLogger().handlers
        if getattr(h, "_hwtransmib_handler", False)
    ]
    assert len(handlers) == 1


def test_install_excepthook_logs_and_notifies(tmp_path):
    """全局异常钩子:写日志 + 调用 UI 回调(附带异常摘要)。"""
    path = setup_logging(tmp_path)
    messages: list[str] = []
    old_hook = sys.excepthook
    try:
        install_excepthook(on_error=messages.append)
        try:
            raise RuntimeError("boom-exc")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
    finally:
        sys.excepthook = old_hook

    assert "boom-exc" in path.read_text(encoding="utf-8")
    assert messages and "RuntimeError" in messages[0]


def test_install_excepthook_ignores_keyboard_interrupt(tmp_path, monkeypatch):
    """Ctrl+C 走默认处理,不弹错误提示、不写 error 日志。"""
    path = setup_logging(tmp_path)
    messages: list[str] = []
    called: list[bool] = []
    monkeypatch.setattr(
        sys, "__excepthook__",
        lambda *_: called.append(True),
    )
    old_hook = sys.excepthook
    try:
        install_excepthook(on_error=messages.append)
        try:
            raise KeyboardInterrupt
        except KeyboardInterrupt:
            sys.excepthook(*sys.exc_info())
    finally:
        sys.excepthook = old_hook

    assert called == [True]
    assert messages == []
    assert "KeyboardInterrupt" not in path.read_text(encoding="utf-8")
