"""导入流程控制器:线程池执行 + 进度条 + 取消。

从 MainWindow 抽出的导入编排。窗口只负责在 loaded/failed 里装配界面;
取消只在文件边界生效(单个 MIB 的编译无法中断)。
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QProgressDialog, QWidget

from hwtransmib.kernel.mib_parser import warm_up_compiler
from hwtransmib.services.import_service import ImportReport, ImportService

logger = logging.getLogger(__name__)


class _ImportSignals(QObject):
    """导入任务回主线程的信号载体(由控制器持有)。"""

    progress = Signal(int, int, str)
    finished = Signal(object)  # ImportReport
    failed = Signal(str)


_stack_lock = threading.Lock()
_IMPORT_THREAD_STACK = 64 * 1024 * 1024


class ImportController(QObject):
    """异步导入:手动导入带进度条,自动重载只更新状态。"""

    #: (report, paths, auto)
    loaded = Signal(object, list, bool)
    #: (错误信息, auto)
    failed = Signal(str, bool)
    #: 状态栏文案
    status_changed = Signal(str)

    def __init__(
        self,
        service: ImportService,
        parent_widget: QWidget,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._widget = parent_widget
        self._worker: threading.Thread | None = None
        self._signals = _ImportSignals(self)
        self._signals.progress.connect(self._on_progress)
        self._signals.finished.connect(self._on_finished)
        self._signals.failed.connect(self._on_failed)
        self._cancel_event = threading.Event()
        self._running = False
        self._auto = False
        self._paths: list[str] = []
        self._dialog: QProgressDialog | None = None
        #: "prepare"(读文件/建解析器) 或 "compile"(编译装载)
        self._phase = "idle"

    # ---- 对外 API ----

    @property
    def running(self) -> bool:
        return self._running

    @property
    def progress_dialog(self) -> QProgressDialog | None:
        return self._dialog

    @property
    def cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def start(self, paths: list[str], *, auto: bool = False) -> bool:
        """派发导入;已有任务在跑时返回 False。"""
        if not paths:
            return False
        if self._running:
            self.status_changed.emit("正在导入中,请稍候…")
            return False
        # 在主线程预热 PySMI 词法器:首次编译巨大正则若发生在工作线程,
        # 曾在 CI 的 CPython 3.11 上触发段错误。
        warm_up_compiler()
        self._running = True
        self._auto = auto
        self._phase = "prepare"
        self._paths = list(paths)
        self._cancel_event.clear()
        self.status_changed.emit("正在重载上次导入的 MIB…" if auto else "正在导入 MIB…")
        if not auto:
            dialog = QProgressDialog(
                "正在解析 MIB…", "取消", 0, max(1, len(paths)), self._widget
            )
            dialog.setWindowTitle("导入 MIB")
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setMinimumDuration(0)
            dialog.setAutoClose(False)
            dialog.setAutoReset(False)
            dialog.canceled.connect(self.cancel)
            dialog.show()
            self._dialog = dialog
        # 读文件与构造 PySMI 解析器留在主线程:PLY 建表不是线程安全的,
        # 在后台线程首次构造曾在 CI(CPython 3.11)触发段错误。
        try:
            prepared = self._service.prepare(
                list(paths),
                progress=self._signals.progress.emit,
                cancelled=self._cancel_event.is_set,
            )
        except Exception as exc:
            logger.exception("导入 MIB 失败")
            self._running = False
            self._phase = "idle"
            self._close_dialog()
            self.failed.emit(str(exc), auto)
            return False

        if prepared.cancelled:
            self._running = False
            self._phase = "idle"
            self._close_dialog()
            self.status_changed.emit("已取消导入")
            return False

        # 编译是 PySMI 的单次阻塞调用,无法按文件汇报进度:切成不确定进度,
        # 避免进度条停在 (n-1)/n 看起来像卡死。
        self._phase = "compile"
        self._show_compiling()
        self._worker = self._spawn_worker(prepared)
        return True

    def _show_compiling(self) -> None:
        """把进度条切到"编译中"的不确定进度。"""
        dialog = self._dialog
        if dialog is None:
            return
        dialog.setLabelText("正在编译 MIB…")
        dialog.setRange(0, 0)

    def _spawn_worker(self, prepared) -> threading.Thread:
        """在线程里编译/装载 MIB(解析器已在主线程构造好)。

        独立线程 + 64MB 栈:PLY 在解析阶段仍有较深调用,Qt 线程池线程在
        CI(CPython 3.11)上出现过段错误;显式大栈也便于信号跨线程排队。
        """
        service = self._service
        signals = self._signals
        is_cancelled = self._cancel_event.is_set

        def _work() -> None:
            try:
                report = service.execute(prepared, cancelled=is_cancelled)
            except Exception as exc:  # 解析异常经信号转为主线程提示
                logger.exception("导入 MIB 失败")
                signals.failed.emit(str(exc))
                return
            signals.finished.emit(report)

        with _stack_lock:
            previous = threading.stack_size()
            try:
                threading.stack_size(_IMPORT_THREAD_STACK)
                worker = threading.Thread(
                    target=_work, name="hwtransmib-import", daemon=True
                )
                worker.start()
            finally:
                threading.stack_size(previous)
        return worker

    def cancel(self) -> None:
        """用户取消。

        编译阶段无法中途打断 PySMI,但会在编译完成后丢弃结果、保留原状态,
        因此取消之后界面与后台仍然一致。
        """
        if not self._running:
            return
        self._cancel_event.set()
        if self._phase == "compile":
            self.status_changed.emit("正在取消导入…(编译完成后丢弃本次结果)")
        else:
            self.status_changed.emit("正在取消导入…")

    # ---- 内部 ----

    def _on_progress(self, index: int, total: int, path: str) -> None:
        name = Path(path).name
        dialog = self._dialog
        if dialog is not None:
            dialog.setMaximum(max(1, total))
            dialog.setValue(index)
            dialog.setLabelText(f"正在解析:{name}")
        elif self._auto:
            self.status_changed.emit(f"正在重载:{name}")

    def _on_finished(self, report: ImportReport) -> None:
        # 先取取消状态再关对话框:关闭 QProgressDialog 会补发 canceled
        cancelled = self._cancel_event.is_set()
        auto = self._auto
        self._running = False
        self._phase = "idle"
        self._close_dialog()
        if cancelled:
            # 取消后 ImportService 不会提交候选解析器,界面保持原样,
            # 因此绝不能再用这份报告去装配树。
            if not auto:
                self.status_changed.emit("已取消导入")
            return
        self.loaded.emit(report, list(self._paths), auto)

    def _on_failed(self, message: str) -> None:
        auto = self._auto
        self._running = False
        self._phase = "idle"
        self._close_dialog()
        self.failed.emit(message, auto)

    def _close_dialog(self) -> None:
        dialog = self._dialog
        self._dialog = None
        if dialog is not None:
            dialog.close()
            dialog.deleteLater()
