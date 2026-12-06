"""单实例保护测试:QLocalServer 占用检测与释放。"""
import uuid

from hwtransmib.ui.single_instance import SingleInstance


def _key() -> str:
    return f"hwtransmib-test-{uuid.uuid4().hex}"


def test_first_instance_acquires(qtbot):
    instance = SingleInstance(_key())
    assert instance.acquire()
    instance.release()


def test_second_instance_detected(qtbot):
    """已有实例占用时,第二次 acquire 返回 False。"""
    key = _key()
    first = SingleInstance(key)
    assert first.acquire()
    try:
        second = SingleInstance(key)
        assert not second.acquire()
    finally:
        first.release()


def test_acquire_after_release_succeeds(qtbot):
    """释放后可再次成为唯一实例。"""
    key = _key()
    first = SingleInstance(key)
    assert first.acquire()
    first.release()

    again = SingleInstance(key)
    assert again.acquire()
    again.release()


def test_release_without_acquire_is_safe(qtbot):
    SingleInstance(_key()).release()  # 不应抛异常


def test_listen_failure_does_not_block_startup(qtbot, monkeypatch):
    """实例锁监听失败(权限等)时仍允许启动,避免应用无法打开。"""
    from PySide6.QtNetwork import QLocalServer

    monkeypatch.setattr(QLocalServer, "listen", lambda self, key: False)
    instance = SingleInstance(_key())
    assert instance.acquire()
    instance.release()
