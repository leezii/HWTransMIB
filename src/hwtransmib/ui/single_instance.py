"""单实例保护:用 QLocalServer 占用本地 socket,避免多开覆盖配置。"""
from __future__ import annotations

import logging

from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger(__name__)


class SingleInstance:
    """本地 socket 名作为实例锁。

    acquire() 先尝试连接同名 server:能连上说明已有实例在运行;
    连不上则清理残留 socket 并监听。release() 关闭并移除 socket。
    """

    def __init__(self, key: str = "hwtransmib") -> None:
        self._key = key
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """尝试成为唯一实例;返回 False 表示已有实例在运行。"""
        probe = QLocalSocket()
        probe.connectToServer(self._key)
        if probe.waitForConnected(300):
            probe.disconnectFromServer()
            return False

        # 上次异常退出可能残留 socket 文件,先清理再监听
        QLocalServer.removeServer(self._key)
        self._server = QLocalServer()
        if not self._server.listen(self._key):
            # 锁不可用(权限/路径异常)时不应阻止应用启动
            logger.warning(
                "单实例锁监听失败,继续启动: %s",
                self._server.errorString(),
            )
        return True

    def release(self) -> None:
        """释放实例锁(可重复调用)。"""
        if self._server is None:
            return
        self._server.close()
        self._server = None
        QLocalServer.removeServer(self._key)
