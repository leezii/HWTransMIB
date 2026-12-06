"""主窗口:MIB 树(上) + 可折叠详情区(下,含属性面板与收藏/历史 Tab)。

布局(规格第 2 节):
- 顶部工具栏:导入按钮 + 搜索框 + 详情切换按钮
- 上下 QSplitter:上半 = MIB 树(占多数空间),下半 = 详情区
- 详情区:左 = 属性面板,右 = 收藏/历史 Tab
- 详情区默认可由工具栏按钮切换显隐,双击树节点自动展开
- 状态栏:加载 MIB 数、节点数、就绪状态
"""
from __future__ import annotations

import base64
import logging
import threading
from pathlib import Path

from PySide6.QtCore import (
    QMimeData,
    QObject,
    QRunnable,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from hwtransmib.kernel.model import MibNode
from hwtransmib.kernel.search_index import SEARCH_LIMIT
from hwtransmib.kernel.string_templates import StringTemplateStore
from hwtransmib.logging_setup import default_log_path
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportReport, ImportService
from hwtransmib.services.oid_build_service import OidBuildService
from hwtransmib.services.search_service import SearchService
from hwtransmib.ui.detail_panels import (
    PanelCallbacks,
    on_fav_context_menu,
    on_fav_double_click,
    on_hist_context_menu,
    on_hist_double_click,
    refresh_favorites,
    refresh_history,
)
from hwtransmib.ui.icons import icon
from hwtransmib.ui.layout_persistence import (
    apply_detail_split,
    apply_table_widths,
    apply_tree_widths,
)
from hwtransmib.ui.mib_tree_model import MibTreeModel
from hwtransmib.ui.oid_builder_dialog import OidBuilderDialog
from hwtransmib.ui.persistent_tree_view import PersistentTreeView
from hwtransmib.ui.property_panel import PropertyPanel
from hwtransmib.ui.resources import resource_dir
from hwtransmib.ui.search_box import SearchBox

logger = logging.getLogger(__name__)


class _ImportSignals(QObject):
    """导入任务回主线程的信号载体(由窗口持有)。"""

    progress = Signal(int, int, str)
    finished = Signal(object)  # ImportReport
    failed = Signal(str)


class _ImportTask(QRunnable):
    """在线程池中执行一次 MIB 导入,避免解析期间 UI 假死。"""

    def __init__(
        self,
        service: ImportService,
        paths: list[str],
        signals: _ImportSignals,
        cancel_event: threading.Event,
    ) -> None:
        super().__init__()
        self._service = service
        self._paths = paths
        self._signals = signals
        self._cancel_event = cancel_event

    def run(self) -> None:
        try:
            report = self._service.import_files(
                self._paths,
                progress=self._signals.progress.emit,
                cancelled=self._cancel_event.is_set,
            )
        except Exception as exc:  # 解析异常经信号转为主线程提示
            logger.exception("导入 MIB 失败")
            self._signals.failed.emit(str(exc))
            return
        self._signals.finished.emit(report)


class _SearchSignals(QObject):
    """搜索任务回主线程用的信号载体(由窗口持有,避免随任务析构)。"""

    finished = Signal(int, list)


class _SearchTask(QRunnable):
    """在线程池中执行一次搜索,结果通过信号排队回主线程。

    搜索是纯 CPU 计算(遍历 SearchIndex),不触碰 Qt 对象;带回的
    SearchResult 只在主线程被使用。generation 用于丢弃过期任务的结果。
    """

    def __init__(
        self,
        service: SearchService,
        query: str,
        generation: int,
        signals: _SearchSignals,
    ) -> None:
        super().__init__()
        self._service = service
        self._query = query
        self._generation = generation
        self._signals = signals

    def run(self) -> None:
        try:
            results = self._service.search(self._query)
        except Exception:  # 搜索失败不应拖垮应用,降级为空结果
            logger.exception("搜索失败: %s", self._query)
            results = []
        self._signals.finished.emit(self._generation, results)

# 搜索命中维度 → 中文标签
_DIM_LABEL = {"name": "名称", "oid": "OID", "description": "描述"}

# 节点图例:图标名 + 文字
_LEGEND_ITEMS = [
    ("module", "模块"), ("subtree", "子树"), ("scalar", "标量"),
    ("table", "表"), ("row", "行"), ("column", "列"),
]


def _default_bundled_templates_path() -> Path | None:
    """返回随包分发的公共模板文件(kernel/data/templates.json)。"""
    data_dir = resource_dir("hwtransmib/kernel/data")
    return Path(data_dir) / "templates.json" if data_dir else None


class MainWindow(QMainWindow):
    """主窗口。"""

    def __init__(self, import_service: ImportService,
                 user_data: UserData,
                 bundled_templates_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("🌲 HWTransMIB")
        self.resize(1000, 700)
        # 支持把 MIB 文件直接拖进窗口导入
        self.setAcceptDrops(True)
        # 窗口图标(部分平台需在窗口对象上设置)
        try:
            from PySide6.QtGui import QIcon

            from hwtransmib.ui.app import _app_icon_path
            icon_path = _app_icon_path()
            if icon_path:
                self.setWindowIcon(QIcon(icon_path))
        except Exception:
            logger.debug("窗口图标加载失败", exc_info=True)
        self._import = import_service
        self._ud = user_data
        # 公共模板(随包分发)默认自动解析;测试/外部可显式注入路径
        self._bundled_templates_path = (
            bundled_templates_path
            if bundled_templates_path is not None
            else _default_bundled_templates_path()
        )
        self._oid_svc: OidBuildService | None = None
        self._templates: StringTemplateStore | None = None
        self._search_svc: SearchService | None = None
        self._model: MibTreeModel | None = None
        self._last_search_results: list = []
        # 搜索在线程池执行;generation 用于丢弃过期结果
        self._search_generation = 0
        self._search_pool = QThreadPool(self)
        self._search_pool.setMaxThreadCount(1)
        self._search_signals = _SearchSignals(self)
        self._search_signals.finished.connect(self._on_search_finished)
        # 导入同样在线程池执行;进度经信号回主线程
        self._import_pool = QThreadPool(self)
        self._import_pool.setMaxThreadCount(1)
        self._import_signals = _ImportSignals(self)
        self._import_signals.progress.connect(self._on_import_progress)
        self._import_signals.finished.connect(self._on_import_finished)
        self._import_signals.failed.connect(self._on_import_failed)
        self._import_cancel = threading.Event()
        self._import_running = False
        self._import_auto = False
        self._import_paths_pending: list[str] = []
        self._import_progress_dialog: QProgressDialog | None = None

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(6, 6, 6, 6)

        # 顶部工具栏
        toolbar = QHBoxLayout()
        self._import_btn = QPushButton("导入 MIB")
        self._import_btn.setIcon(icon("import"))
        self._import_btn.clicked.connect(self._on_import)
        self._search = SearchBox()
        self._search.search_requested.connect(self._on_search)
        self._detail_btn = QPushButton("详情")
        self._detail_btn.setIcon(icon("detail"))
        self._detail_btn.setCheckable(True)
        self._detail_btn.toggled.connect(self._toggle_detail)
        toolbar.addWidget(self._import_btn)
        toolbar.addWidget(self._search, 1)
        toolbar.addWidget(self._detail_btn)
        outer.addLayout(toolbar)

        # 键盘快捷键
        self._setup_shortcuts()

        # 搜索结果列表(工具栏下方,默认隐藏)
        self._search_results = QListWidget()
        self._search_results.setMaximumHeight(160)
        self._search_results.setVisible(False)
        self._search_results.itemClicked.connect(
            lambda *_: self._on_search_result_activated()
        )
        self._search_results.itemActivated.connect(
            lambda *_: self._on_search_result_activated()
        )
        # 节点图例栏(在搜索结果之前:搜索展开时图例仍在顶部)
        self._legend_bar = self._build_legend()
        outer.addWidget(self._legend_bar)

        outer.addWidget(self._search_results)

        # 上下分割:树 + 详情
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._tree = PersistentTreeView()
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setHeaderHidden(False)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        self._tree.doubleClicked.connect(self._on_activate_node)
        self._connect_tree_signals()
        # 树区:空状态(page 0)+ 树(page 1),用 QStackedWidget 切换
        self._tree_stack = QStackedWidget()
        self._empty_state = self._build_empty_state()
        self._tree_stack.addWidget(self._empty_state)   # index 0
        self._tree_stack.addWidget(self._tree)          # index 1
        self._tree_stack.setCurrentIndex(0)             # 默认空状态
        self._splitter.addWidget(self._tree_stack)

        self._detail = self._build_detail()
        self._splitter.addWidget(self._detail)
        self._splitter.setStretchFactor(0, 4)
        self._splitter.setStretchFactor(1, 1)
        outer.addWidget(self._splitter, 1)

        # 状态栏
        self._status = QLabel("就绪 — 点击「导入 MIB」开始")
        self.statusBar().addWidget(self._status)

        # 应用持久化的显隐状态 + 窗口几何 + 分割比例
        cfg = self._ud.config()
        self._detail_btn.setChecked(cfg.get("detail_visible", True))
        if cfg.get("window_geometry"):
            self.restoreGeometry(
                base64.b64decode(cfg["window_geometry"])
            )
        if cfg.get("split_sizes") and all(s > 0 for s in cfg["split_sizes"]):
            self._splitter.setSizes(cfg["split_sizes"])
        # 启动自动重载上次导入的 MIB(规格第 7 节)。放到事件循环里做,
        # 让窗口先显示,避免大 MIB 包导致"双击图标后几秒无反应"。
        QTimer.singleShot(0, self._auto_reload_imports)
        self._refresh_favorites()
        self._apply_column_widths()
        self._apply_detail_split()
        self._apply_fav_column_widths()
        self._apply_hist_column_widths()
        self._refresh_history()

    def _auto_reload_imports(self) -> None:
        """启动时自动重新导入上次记录的 MIB 文件(异步,不阻塞窗口显示)。"""
        files = self._ud.imports().get("files", [])
        if not files:
            return
        existing = [f for f in files if Path(f).exists()]
        if not existing:
            return
        self._start_import(existing, auto=True)

    def _build_legend(self) -> QWidget:
        """节点类型图例栏:6 种图标 + 文字说明。"""
        bar = QWidget()
        bar.setObjectName("legend-bar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(12)
        for name, text in _LEGEND_ITEMS:
            icon_lbl = QLabel()
            icon_lbl.setPixmap(icon(name).pixmap(14, 14))
            text_lbl = QLabel(text)
            layout.addWidget(icon_lbl)
            layout.addWidget(text_lbl)
        layout.addStretch()
        return bar

    def _build_detail(self) -> QWidget:
        """构建详情区:左属性面板 + 右收藏/历史 Tab,中间可拖动分隔。"""
        self._panel_cbs = PanelCallbacks(
            copy_text=self._copy_text,
            select_node=self._select_node,
            jump_to_oid=self._jump_to_oid,
            refresh=self._refresh_all_panels,
        )
        box = QGroupBox("详情")
        box_layout = QHBoxLayout(box)
        box_layout.setContentsMargins(4, 4, 4, 4)
        self._property = PropertyPanel()
        self._property.setMinimumWidth(200)
        self._tabs = QTabWidget()
        self._tabs.setMinimumWidth(240)
        self._fav_view = QTableWidget(0, 2)
        self._fav_view.setAlternatingRowColors(True)
        self._fav_view.setHorizontalHeaderLabels(["节点", "OID"])
        self._fav_view.verticalHeader().setVisible(False)
        self._fav_view.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._hist_view = QTableWidget(0, 4)
        self._hist_view.setAlternatingRowColors(True)
        self._hist_view.setHorizontalHeaderLabels(["时间", "OID", "节点", "索引"])
        self._hist_view.verticalHeader().setVisible(False)
        self._hist_view.setWordWrap(True)
        self._hist_view.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        # 收藏表行级交互
        self._fav_view.cellDoubleClicked.connect(
            lambda r, c: on_fav_double_click(
                self._fav_view, r, self._model, self._panel_cbs.select_node)
        )
        self._fav_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._fav_view.customContextMenuRequested.connect(
            lambda pos: on_fav_context_menu(
                self._fav_view, pos, self, self._ud, self._panel_cbs)
        )
        # 历史表行级交互
        self._hist_view.cellDoubleClicked.connect(
            lambda r, c: on_hist_double_click(self._hist_view, r, self._panel_cbs.copy_text)
        )
        self._hist_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._hist_view.customContextMenuRequested.connect(
            lambda pos: on_hist_context_menu(
                self._hist_view, pos, self, self._ud, self._model, self._panel_cbs)
        )
        self._tabs.addTab(self._fav_view, icon("star"), "收藏")
        self._tabs.addTab(self._hist_view, icon("history"), "历史")
        # 水平 splitter:属性面板 ↔ 收藏/历史 Tab,可拖动调节宽度
        self._detail_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._detail_splitter.addWidget(self._property)
        self._detail_splitter.addWidget(self._tabs)
        box_layout.addWidget(self._detail_splitter)
        return box

    def _build_empty_state(self) -> QWidget:
        """空状态引导:居中大按钮 + 提示文字。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(icon("import").pixmap(48, 48))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn = QPushButton("导入 MIB")
        btn.setIcon(icon("import"))
        btn.clicked.connect(self._on_import)
        hint = QLabel("点击按钮或按 Ctrl/Cmd+O 选择 MIB 文件")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)
        layout.addWidget(btn)
        layout.addWidget(hint)
        return page

    def _show_tree_page(self) -> None:
        """切换树区到树页(导入成功后调用)。"""
        self._tree_stack.setCurrentIndex(1)

    def _toggle_detail(self, visible: bool) -> None:
        self._detail.setVisible(visible)

    def _setup_shortcuts(self) -> None:
        """注册全局快捷键:导入/搜索/详情。"""
        QShortcut(QKeySequence.StandardKey.Open, self, self._on_import)
        QShortcut(QKeySequence.StandardKey.Find, self, self._search.setFocus)
        QShortcut(QKeySequence("Ctrl+D"), self, self._toggle_detail_shortcut)

    def _toggle_detail_shortcut(self) -> None:
        """快捷键切换详情区(通过按钮 toggled 信号,复用现有逻辑)。"""
        self._detail_btn.setChecked(not self._detail_btn.isChecked())

    def _connect_tree_signals(self) -> None:
        """绑定树的展开/折叠信号,实时维护展开 OID 集合。"""
        self._tree.expanded.connect(self._on_node_expanded)
        self._tree.collapsed.connect(self._on_node_collapsed)

    def _on_node_expanded(self, index) -> None:
        """节点展开 → 记录 OID。"""
        if self._model is None:
            return
        node = self._model.node_from_index(index)
        if node and node.oid:
            self._tree.add_expanded(node.oid)

    def _on_node_collapsed(self, index) -> None:
        """节点折叠 → 移除 OID。"""
        if self._model is None:
            return
        node = self._model.node_from_index(index)
        if node and node.oid:
            self._tree.remove_expanded(node.oid)

    def _restore_expanded_state(self) -> None:
        """恢复展开状态。

        PersistentTreeView 在 rowsInserted(视图项创建)时自动展开记录的节点,
        与视图项创建时机绑定,确定性渲染(无需点击)。
        """
        if self._model is None:
            return
        oids = set(self._ud.config().get("expanded_oids", []))
        if not oids:
            # 无历史记录 → 回退到展开深度 2
            self._tree.expandToDepth(2)
            return
        # 交给 PersistentTreeView 管理:它会立即对已存在行应用,
        # 并在后续 rowsInserted 时应用
        self._tree.set_expanded_oids(oids)

    def _apply_column_widths(self) -> None:
        """应用 MIB 树列宽。"""
        apply_tree_widths(self._tree, self._ud.config().get("tree_column_widths"))

    def _apply_fav_column_widths(self) -> None:
        apply_table_widths(self._fav_view,
                           self._ud.config().get("fav_column_widths"),
                           [0.55, 0.45])

    def _apply_hist_column_widths(self) -> None:
        apply_table_widths(self._hist_view,
                           self._ud.config().get("hist_column_widths"),
                           [0.15, 0.35, 0.20, 0.30])

    def _apply_detail_split(self) -> None:
        apply_detail_split(self._detail_splitter,
                           self._ud.config().get("detail_split_sizes"))

    def _on_import(self) -> None:
        start_dir = self._ud.config().get("last_import_dir") or ""
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择 MIB 文件", start_dir,
            "MIB 文件 (*.mib *.txt *.my);;所有文件 (*)",
        )
        if not paths:
            return
        self._import_paths(paths)

    def _import_paths(self, paths: list[str]) -> None:
        """导入给定文件路径(对话框/拖拽共用),异步执行。"""
        self._start_import(paths, auto=False)

    def _start_import(self, paths: list[str], *, auto: bool) -> None:
        """派发导入任务;同一时刻只允许一个导入在跑。"""
        if not paths:
            return
        if self._import_running:
            self._status.setText("正在导入中,请稍候…")
            return
        self._import_running = True
        self._import_auto = auto
        self._import_paths_pending = list(paths)
        self._import_cancel.clear()
        if auto:
            self._status.setText("正在重载上次导入的 MIB…")
        else:
            self._status.setText("正在导入 MIB…")
            dialog = QProgressDialog(
                "正在解析 MIB…", "取消", 0, max(1, len(paths)), self
            )
            dialog.setWindowTitle("导入 MIB")
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setMinimumDuration(0)
            dialog.setAutoClose(False)
            dialog.setAutoReset(False)
            dialog.canceled.connect(self._on_import_cancelled)
            dialog.show()
            self._import_progress_dialog = dialog
        self._import_pool.start(
            _ImportTask(
                self._import, list(paths), self._import_signals, self._import_cancel
            )
        )

    def _on_import_progress(self, index: int, total: int, path: str) -> None:
        """导入进度:手动导入更新进度条,自动重载只更新状态栏。"""
        name = Path(path).name
        dialog = self._import_progress_dialog
        if dialog is not None:
            dialog.setMaximum(max(1, total))
            dialog.setValue(index)
            dialog.setLabelText(f"正在解析:{name}")
        elif self._import_auto:
            self._status.setText(f"正在重载:{name}")

    def _on_import_cancelled(self) -> None:
        """用户点击取消:置位取消标志,当前文件解析完后停止。"""
        if not self._import_running:
            return
        self._import_cancel.set()
        self._status.setText("正在取消导入…")

    def _on_import_finished(self, report: ImportReport) -> None:
        """导入任务完成:在主线程装配树并按结果提示。"""
        # 先取取消状态再关对话框:关闭 QProgressDialog 会补发 canceled,
        # 若先关会把正常完成误判成"已取消"。
        cancelled = self._import_cancel.is_set()
        self._import_running = False
        self._close_import_progress()
        auto = self._import_auto
        paths = self._import_paths_pending

        if not auto and cancelled:
            self._status.setText("已取消导入")
            return

        if not report.loaded_modules:
            if auto:
                self._status.setText("自动重载失败,请手动导入")
            else:
                QMessageBox.warning(
                    self, "导入失败",
                    "无模块成功加载:\n" + "\n".join(report.errors),
                )
            return

        self._apply_loaded_tree(report, self._import.get_root())
        if auto:
            self._status.setText(
                f"已重载 {len(report.loaded_modules)} 个 MIB · "
                f"{report.node_count} 节点"
            )
            return
        self._ud.set_imports(paths)
        self._remember_import_dir(paths)
        self._refresh_favorites()
        self._refresh_history()
        self._status.setText(
            f"已加载 {len(report.loaded_modules)} 个 MIB · "
            f"{report.node_count} 节点"
        )
        if report.errors:
            QMessageBox.warning(
                self, "部分导入失败", "\n".join(report.errors)
            )

    def _on_import_failed(self, message: str) -> None:
        """导入任务抛异常:关闭进度条并提示。"""
        self._import_running = False
        self._close_import_progress()
        if self._import_auto:
            self._status.setText("自动重载失败,请手动导入")
            return
        QMessageBox.critical(
            self, "导入失败",
            f"导入过程中发生异常:\n{message}"
            f"\n\n详情见日志:{default_log_path()}",
        )

    def _close_import_progress(self) -> None:
        """关闭并释放进度条(可重复调用)。"""
        dialog = self._import_progress_dialog
        self._import_progress_dialog = None
        if dialog is not None:
            dialog.close()
            dialog.deleteLater()

    def _remember_import_dir(self, paths: list[str]) -> None:
        """记录首个导入文件所在目录,供下次文件对话框定位。"""
        if not paths:
            return
        cfg = self._ud.config()
        cfg["last_import_dir"] = str(Path(paths[0]).parent)
        self._ud.set_config(cfg)

    # ---- 拖拽导入 ----

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._local_file_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = self._local_file_paths(event.mimeData())
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        self._import_paths(paths)

    @staticmethod
    def _local_file_paths(mime: QMimeData) -> list[str]:
        """从拖拽数据中提取存在的本地文件路径。"""
        if not mime.hasUrls():
            return []
        return [
            url.toLocalFile()
            for url in mime.urls()
            if url.isLocalFile() and Path(url.toLocalFile()).is_file()
        ]

    def _apply_loaded_tree(self, report: ImportReport, root: MibNode) -> None:
        """应用一次成功导入的结果:装配树模型 + 初始化服务 + 恢复布局。

        _on_import(手动导入)与 _auto_reload_imports(启动自动重载)共用此逻辑。
        """
        self._model = MibTreeModel(root)
        self._tree.setModel(self._model)
        # setModel 会重建 selectionModel:在此连接当前项变更,
        # 让键盘导航与程序化选中都能刷新属性面板(不只鼠标 clicked)。
        self._tree.selectionModel().currentChanged.connect(
            self._on_current_index_changed
        )
        self._show_tree_page()
        self._restore_expanded_state()
        self._apply_column_widths()
        self._apply_detail_split()
        self._apply_fav_column_widths()
        self._apply_hist_column_widths()
        self._oid_svc = OidBuildService(
            parser=self._import.get_parser(), root=root, user_data=self._ud
        )
        # 公共模板先加载,用户模板后加载(同 OID 用户覆盖内置)
        sources = [self._ud.base_dir / "templates.json"]
        if self._bundled_templates_path is not None:
            sources.insert(0, self._bundled_templates_path)
        self._templates = StringTemplateStore(*sources)
        self._templates.reload()
        self._search_svc = SearchService(root=root)
        # 树已重建,旧索引的在途搜索结果作废
        self._search_generation += 1

    def _current_node(self) -> MibNode | None:
        idx = self._tree.currentIndex()
        if self._model is None or not idx.isValid():
            return None
        return self._model.node_from_index(idx)

    def _on_current_index_changed(self, current, previous) -> None:
        """当前节点变化(鼠标/键盘/程序化)→ 更新属性面板。"""
        if self._model is None or not current.isValid():
            return
        node = self._model.node_from_index(current)
        if node:
            self._property.show_node(node)

    def _on_activate_node(self) -> None:
        """双击节点:展开详情区,若可构造则打开构造对话框。"""
        if not self._detail_btn.isChecked():
            self._detail_btn.setChecked(True)
        node = self._current_node()
        if node:
            self._property.show_node(node)
            if node.is_constructible:
                self._open_builder(node)

    def _on_search(self, query: str) -> None:
        """搜索入口:清空/派发到线程池,结果在 _on_search_finished 填充。"""
        self._search_generation += 1
        generation = self._search_generation
        query = query.strip()
        if self._search_svc is None or not query:
            self._search_results.clear()
            self._search_results.setVisible(False)
            self._last_search_results = []
            return
        self._search_pool.start(
            _SearchTask(self._search_svc, query, generation, self._search_signals)
        )

    def _on_search_finished(self, generation: int, results: list) -> None:
        """线程池搜索完成:只有最新一次查询的结果会被采用。"""
        if generation != self._search_generation:
            return
        self._last_search_results = [r.node for r in results]
        self._search_results.clear()
        for r in results:
            dims = " ".join(_DIM_LABEL[d] for d in r.matched)
            item = QListWidgetItem(f"{r.node.name} ({r.node.oid}) [{dims}]")
            item.setIcon(icon("scalar" if r.node.is_constructible else "subtree"))
            self._search_results.addItem(item)
        if results:
            self._select_node(results[0].node)
            if len(results) >= SEARCH_LIMIT:
                hint = QListWidgetItem(
                    f"仅显示前 {SEARCH_LIMIT} 条结果,请细化关键词"
                )
                hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self._search_results.addItem(hint)
            self._search_results.setVisible(True)
        else:
            hint = QListWidgetItem("未找到匹配节点")
            hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self._search_results.addItem(hint)
            self._search_results.setVisible(True)

    def _on_search_result_activated(self) -> None:
        """结果列表项被点击/激活:跳转到对应节点。"""
        row = self._search_results.currentRow()
        if row < 0 or row >= len(self._last_search_results):
            return
        self._select_node(self._last_search_results[row])

    def _select_node(self, node: MibNode) -> None:
        """搜索/收藏定位:在树中展开并选中节点,更新属性面板。"""
        self._property.show_node(node)
        if self._model is not None:
            idx = self._model.index_from_oid(node.oid)
            if idx.isValid():
                self._tree.setCurrentIndex(idx)
                self._tree.scrollTo(idx)
                # 展开所有祖先
                parent = idx.parent()
                while parent.isValid():
                    self._tree.setExpanded(parent, True)
                    parent = parent.parent()

    def _open_builder(self, node: MibNode) -> None:
        if self._oid_svc is None:
            return
        dlg = OidBuilderDialog(node, self._oid_svc, self._templates, self)
        dlg.exec()
        # 对话框关闭后刷新历史(复制操作可能已记录),并释放对象
        self._refresh_history()
        dlg.deleteLater()

    def _on_context_menu(self, pos) -> None:
        """树节点右键菜单:构造 OID / 复制 OID / 收藏 / 复制名称。"""
        idx = self._tree.indexAt(pos)
        if not idx.isValid():
            return
        self._tree.setCurrentIndex(idx)
        node = self._model.node_from_index(idx) if self._model else None
        if node is None:
            return
        menu = QMenu(self)

        # 构造 OID(仅可构造节点)
        build_action = QAction(icon("build"), "构造 OID", self)
        build_action.triggered.connect(lambda: self._open_builder(node))
        build_action.setEnabled(node.is_constructible)
        menu.addAction(build_action)

        # 复制 OID
        copy_oid_action = QAction(icon("copy"), "复制 OID", self)
        copy_oid_action.triggered.connect(
            lambda: self._copy_text(node.oid)
        )
        menu.addAction(copy_oid_action)

        # 复制名称
        copy_name_action = QAction(icon("copy-name"), "复制名称", self)
        copy_name_action.triggered.connect(
            lambda: self._copy_text(node.name)
        )
        menu.addAction(copy_name_action)

        menu.addSeparator()

        # 收藏(切换)
        is_fav = any(i.get("oid") == node.oid
                     for i in self._ud.favorites()["items"])
        fav_action = QAction(
            icon("star-off") if is_fav else icon("star"),
            "取消收藏" if is_fav else "收藏",
            self,
        )
        fav_action.triggered.connect(lambda: self._toggle_favorite(node))
        menu.addAction(fav_action)

        menu.exec(self._tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _copy_text(self, text: str) -> None:
        """复制文本到剪贴板。"""
        QApplication.clipboard().setText(text)
        self._status.setText(f"已复制: {text}")

    def _jump_to_oid(self, oid: str) -> None:
        """在树中定位 oid 对应节点。"""
        if self._model is None:
            return
        idx = self._model.index_from_oid(oid)
        if idx.isValid():
            node = self._model.node_from_index(idx)
            if node:
                self._select_node(node)

    def _toggle_favorite(self, node: MibNode) -> None:
        """添加或移除收藏。"""
        items = self._ud.favorites()["items"]
        if any(i.get("oid") == node.oid for i in items):
            self._ud.remove_favorite(node.oid)
            self._status.setText(f"已取消收藏: {node.name}")
        else:
            self._ud.add_favorite({
                "oid": node.oid, "name": node.name,
                "module": node.module_name,
            })
            self._status.setText(f"已收藏: {node.name}")
        self._refresh_favorites()

    def _refresh_favorites(self) -> None:
        refresh_favorites(self._fav_view, self._ud.favorites()["items"])

    def _refresh_history(self) -> None:
        refresh_history(self._hist_view, self._ud.history()["items"])

    def _refresh_all_panels(self) -> None:
        """刷新收藏和历史两个表(详情面板操作后调用)。"""
        self._refresh_favorites()
        self._refresh_history()

    def closeEvent(self, event) -> None:
        """关闭时持久化窗口状态:详情显隐、几何、分割比例、展开状态、列宽。"""
        cfg = self._ud.config()
        cfg["detail_visible"] = self._detail_btn.isChecked()
        # saveGeometry 返回 QByteArray,转 base64 字符串以便 JSON 序列化
        cfg["window_geometry"] = base64.b64encode(
            bytes(self.saveGeometry().data())
        ).decode("ascii")
        # 主 splitter 尺寸:详情隐藏时 sizes 含 0,保存会导致下次启动详情锁死,
        # 故隐藏时跳过(保留上次显示时的有效尺寸)
        if self._detail_btn.isChecked():
            cfg["split_sizes"] = self._splitter.sizes()
        else:
            cfg["split_sizes"] = None
        cfg["expanded_oids"] = sorted(self._tree.expanded_oids())
        # 仅保存有效的列宽(防御 0 宽度导致下次树空白)
        w0, w1 = self._tree.columnWidth(0), self._tree.columnWidth(1)
        cfg["tree_column_widths"] = [w0, w1] if (w0 > 0 and w1 > 0) else None
        # 详情区 splitter 比例
        cfg["detail_split_sizes"] = self._detail_splitter.sizes()
        # 收藏/历史表列宽(含 0 宽度时存 None 防御)
        fav_w = [self._fav_view.columnWidth(c)
                 for c in range(self._fav_view.columnCount())]
        cfg["fav_column_widths"] = fav_w if all(x > 0 for x in fav_w) else None
        hist_w = [self._hist_view.columnWidth(c)
                  for c in range(self._hist_view.columnCount())]
        cfg["hist_column_widths"] = hist_w if all(x > 0 for x in hist_w) else None
        self._ud.set_config(cfg)
        super().closeEvent(event)
