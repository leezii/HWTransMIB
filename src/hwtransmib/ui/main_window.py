"""主窗口:MIB 树(上) + 可折叠详情区(下,含属性面板与收藏/历史 Tab)。

布局(规格第 2 节):
- 顶部工具栏:导入按钮 + 搜索框 + 详情切换按钮
- 上下 QSplitter:上半 = MIB 树(占多数空间),下半 = 详情区
- 详情区:左 = 属性面板,右 = 收藏/历史 Tab
- 详情区默认可由工具栏按钮切换显隐,双击树节点自动展开
- 状态栏:加载 MIB 数、节点数、就绪状态
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QClipboard, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPushButton, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem,
    QTabWidget, QTreeView, QVBoxLayout, QWidget,
)

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.kernel.string_templates import StringTemplateStore
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportReport, ImportService
from hwtransmib.services.oid_build_service import OidBuildService
from hwtransmib.services.search_service import SearchService
from hwtransmib.ui.mib_tree_model import MibTreeModel
from hwtransmib.ui.icons import icon
from hwtransmib.ui.oid_builder_dialog import OidBuilderDialog
from hwtransmib.ui.persistent_tree_view import PersistentTreeView
from hwtransmib.ui.property_panel import PropertyPanel
from hwtransmib.ui.search_box import SearchBox


def format_index(values: dict[str, str]) -> str:
    """格式化索引值为多行文本:联合索引每组一行 '节点名 = 值'。

    空索引返回空字符串。用于历史表"索引"列显示。
    """
    if not values:
        return ""
    return "\n".join(f"{k} = {v}" for k, v in values.items())


# 搜索命中维度 → 中文标签
_DIM_LABEL = {"name": "名称", "oid": "OID", "description": "描述"}

# 节点图例:图标名 + 文字
_LEGEND_ITEMS = [
    ("module", "模块"), ("subtree", "子树"), ("scalar", "标量"),
    ("table", "表"), ("row", "行"), ("column", "列"),
]


class MainWindow(QMainWindow):
    """主窗口。"""

    def __init__(self, import_service: ImportService,
                 user_data: UserData) -> None:
        super().__init__()
        self.setWindowTitle("🌲 HWTransMIB")
        self.resize(1000, 700)
        # 窗口图标(部分平台需在窗口对象上设置)
        try:
            from PySide6.QtGui import QIcon
            from hwtransmib.ui.app import _app_icon_path
            icon_path = _app_icon_path()
            if icon_path:
                self.setWindowIcon(QIcon(icon_path))
        except Exception:
            pass
        self._import = import_service
        self._ud = user_data
        self._oid_svc: OidBuildService | None = None
        self._templates: StringTemplateStore | None = None
        self._search_svc: SearchService | None = None
        self._model: MibTreeModel | None = None
        self._last_search_results: list = []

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
        outer.addWidget(self._search_results)

        # 节点图例栏
        self._legend_bar = self._build_legend()
        outer.addWidget(self._legend_bar)

        # 上下分割:树 + 详情
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._tree = PersistentTreeView()
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setHeaderHidden(False)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        self._tree.clicked.connect(self._on_select_node)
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
            import base64
            self.restoreGeometry(
                base64.b64decode(cfg["window_geometry"])
            )
        if cfg.get("split_sizes"):
            self._splitter.setSizes(cfg["split_sizes"])
        # 启动自动重载上次导入的 MIB(规格第 7 节)
        self._auto_reload_imports()
        self._refresh_favorites()
        self._apply_column_widths()
        self._apply_detail_split()
        self._apply_fav_column_widths()
        self._apply_hist_column_widths()
        self._refresh_history()

    def _auto_reload_imports(self) -> None:
        """启动时自动重新导入上次记录的 MIB 文件。"""
        files = self._ud.imports().get("files", [])
        if not files:
            return
        existing = [f for f in files if Path(f).exists()]
        if not existing:
            return
        report = self._import.import_files(existing)
        if report.loaded_modules:
            root = self._import.get_root()
            self._model = MibTreeModel(root)
            self._tree.setModel(self._model)
            self._show_tree_page()
            self._restore_expanded_state()
            self._apply_column_widths()
            self._apply_detail_split()
            self._apply_fav_column_widths()
            self._apply_hist_column_widths()
            self._oid_svc = OidBuildService(
                parser=self._import.get_parser(), root=root,
                user_data=self._ud,
            )
            self._templates = StringTemplateStore(
                self._ud.base_dir / "templates.json"
            )
            self._templates.reload()
            self._search_svc = SearchService(root=root)
            self._status.setText(
                f"已重载 {len(report.loaded_modules)} 个 MIB · "
                f"{report.node_count} 节点"
            )

    def _build_legend(self) -> QWidget:
        """节点类型图例栏:6 种图标 + 文字说明。"""
        from PySide6.QtWidgets import QLabel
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
        self._hist_view = QTableWidget(0, 4)
        self._hist_view.setAlternatingRowColors(True)
        self._hist_view.setHorizontalHeaderLabels(["时间", "OID", "节点", "索引"])
        self._hist_view.verticalHeader().setVisible(False)
        self._hist_view.setWordWrap(True)
        # 收藏表行级交互
        self._fav_view.cellDoubleClicked.connect(self._on_fav_double_click)
        self._fav_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._fav_view.customContextMenuRequested.connect(self._on_fav_context_menu)
        # 历史表行级交互
        self._hist_view.cellDoubleClicked.connect(self._on_hist_double_click)
        self._hist_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._hist_view.customContextMenuRequested.connect(self._on_hist_context_menu)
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
        from PySide6.QtWidgets import QLabel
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
        """应用列宽:有记录用记录,否则按 2:1。"""
        from PySide6.QtWidgets import QHeaderView
        header = self._tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        # 关闭末列自动拉伸,否则 setColumnWidth 会被拉伸覆盖
        header.setStretchLastSection(False)

        saved = self._ud.config().get("tree_column_widths")
        # 仅当保存的两列宽度都为正时才使用(防御 0 宽度导致树空白)
        if saved and len(saved) == 2 and saved[0] > 0 and saved[1] > 0:
            self._tree.setColumnWidth(0, saved[0])
            self._tree.setColumnWidth(1, saved[1])
        else:
            # 首次或无效记录:按树当前可视宽度 2:1 分配
            total = max(self._tree.viewport().width(), 600)
            w0 = total * 2 // 3
            w1 = total - w0
            self._tree.setColumnWidth(0, w0)
            self._tree.setColumnWidth(1, w1)

    @staticmethod
    def _apply_table_column_widths(table: QTableWidget, saved: list | None,
                                   ratios: list[float],
                                   fallback_width: int = 600) -> None:
        """通用列宽应用:Interactive 模式 + 持久化 + 默认比例回退。

        saved 为空/长度不符/含非正值时,按 ratios 比例 × fallback_width 分配。
        """
        from PySide6.QtWidgets import QHeaderView
        header = table.horizontalHeader()
        for col in range(table.columnCount()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)

        total = max(table.viewport().width(), fallback_width)
        if (saved and len(saved) == len(ratios) and all(w > 0 for w in saved)):
            for col, w in enumerate(saved):
                table.setColumnWidth(col, w)
        else:
            for col, ratio in enumerate(ratios):
                table.setColumnWidth(col, int(total * ratio))

    def _apply_fav_column_widths(self) -> None:
        """收藏表列宽:[节点 0.55, OID 0.45]。"""
        saved = self._ud.config().get("fav_column_widths")
        self._apply_table_column_widths(
            self._fav_view, saved, [0.55, 0.45])

    def _apply_hist_column_widths(self) -> None:
        """历史表列宽:[时间 0.15, OID 0.35, 节点 0.20, 索引 0.30]。"""
        saved = self._ud.config().get("hist_column_widths")
        self._apply_table_column_widths(
            self._hist_view, saved, [0.15, 0.35, 0.20, 0.30])

    def _apply_detail_split(self) -> None:
        """应用详情区 splitter 比例:有记录用记录,否则按当前宽度 6:4。"""
        saved = self._ud.config().get("detail_split_sizes")
        if saved and len(saved) == 2 and saved[0] > 0 and saved[1] > 0:
            self._detail_splitter.setSizes(saved)
        else:
            total = max(self._detail_splitter.width(), 600)
            w0 = total * 6 // 10
            w1 = total - w0
            self._detail_splitter.setSizes([w0, w1])

    def _on_import(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择 MIB 文件", "",
            "MIB 文件 (*.mib *.txt *.my);;所有文件 (*)",
        )
        if not paths:
            return
        report: ImportReport = self._import.import_files(paths)
        if not report.loaded_modules:
            QMessageBox.warning(
                self, "导入失败", "无模块成功加载:\n" + "\n".join(report.errors)
            )
            return
        root = self._import.get_root()
        self._model = MibTreeModel(root)
        self._tree.setModel(self._model)
        self._show_tree_page()
        self._restore_expanded_state()
        self._apply_column_widths()
        self._apply_detail_split()
        self._apply_fav_column_widths()
        self._apply_hist_column_widths()
        self._oid_svc = OidBuildService(
            parser=self._import.get_parser(), root=root, user_data=self._ud
        )
        self._templates = StringTemplateStore(
            self._ud.base_dir / "templates.json"
        )
        self._templates.reload()
        self._search_svc = SearchService(root=root)
        self._ud.set_imports(paths)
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

    def _current_node(self) -> MibNode | None:
        idx = self._tree.currentIndex()
        if self._model is None or not idx.isValid():
            return None
        return self._model.node_from_index(idx)

    def _on_select_node(self) -> None:
        """单击节点:更新属性面板。"""
        node = self._current_node()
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
        """搜索:填充结果列表,跳转第一项。"""
        if self._search_svc is None or not query:
            self._search_results.clear()
            self._search_results.setVisible(False)
            self._last_search_results = []
            return
        results = self._search_svc.search(query)
        self._last_search_results = [r.node for r in results]
        self._search_results.clear()
        for r in results:
            dims = " ".join(_DIM_LABEL[d] for d in r.matched)
            item = QListWidgetItem(f"{r.node.name} ({r.node.oid}) [{dims}]")
            item.setIcon(icon("scalar" if r.node.is_constructible else "subtree"))
            self._search_results.addItem(item)
        self._search_results.setVisible(len(results) > 0)
        if results:
            self._select_node(results[0].node)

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
        # 对话框关闭后刷新历史(复制操作可能已记录)
        self._refresh_history()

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

    def _copy_text(self, text: str) -> None:
        """复制文本到剪贴板。"""
        QApplication.clipboard().setText(text)
        self._status.setText(f"已复制: {text}")

    def _on_fav_double_click(self, row: int, _col: int) -> None:
        """收藏表双击 → 在树中定位展开选中该节点。"""
        oid_item = self._fav_view.item(row, 1)
        if oid_item is None or self._model is None:
            return
        oid = oid_item.text()
        idx = self._model.index_from_oid(oid)
        if idx.isValid():
            node = self._model.node_from_index(idx)
            if node:
                self._select_node(node)

    def _on_fav_context_menu(self, pos) -> None:
        """收藏表右键:复制 OID / 取消收藏。"""
        item = self._fav_view.itemAt(pos)
        if item is None:
            return
        row = item.row()
        oid_item = self._fav_view.item(row, 1)
        if oid_item is None:
            return
        oid = oid_item.text()
        menu = QMenu(self)
        copy_act = QAction(icon("copy"), "复制 OID", self)
        copy_act.triggered.connect(lambda: self._copy_text(oid))
        menu.addAction(copy_act)
        menu.addSeparator()
        remove_act = QAction(icon("star-off"), "取消收藏", self)
        remove_act.triggered.connect(lambda: self._remove_favorite_by_oid(oid))
        menu.addAction(remove_act)
        menu.exec(self._fav_view.viewport().mapToGlobal(pos))

    def _remove_favorite_by_oid(self, oid: str) -> None:
        """按 oid 删除收藏并刷新。"""
        self._ud.remove_favorite(oid)
        self._refresh_favorites()

    def _on_hist_double_click(self, row: int, _col: int) -> None:
        """历史表双击 → 复制该项 OID。"""
        oid_item = self._hist_view.item(row, 1)
        if oid_item is None:
            return
        self._copy_text(oid_item.text())

    def _on_hist_context_menu(self, pos) -> None:
        """历史表右键:复制 OID / 跳转节点 / 删除。"""
        item = self._hist_view.itemAt(pos)
        if item is None:
            return
        row = item.row()
        oid = self._hist_view.item(row, 1).text()
        menu = QMenu(self)
        copy_act = QAction(icon("copy"), "复制 OID", self)
        copy_act.triggered.connect(lambda: self._copy_text(oid))
        menu.addAction(copy_act)
        # 跳转节点(树中找不到则禁用)
        jump_act = QAction("跳转节点", self)
        if self._model is not None and self._model.index_from_oid(oid).isValid():
            jump_act.triggered.connect(lambda: self._jump_to_oid(oid))
        else:
            jump_act.setEnabled(False)
        menu.addAction(jump_act)
        menu.addSeparator()
        del_act = QAction(icon("star-off"), "删除该项", self)
        del_act.triggered.connect(lambda: self._remove_history_by_oid(oid))
        menu.addAction(del_act)
        menu.exec(self._hist_view.viewport().mapToGlobal(pos))

    def _jump_to_oid(self, oid: str) -> None:
        """在树中定位 oid 对应节点。"""
        if self._model is None:
            return
        idx = self._model.index_from_oid(oid)
        if idx.isValid():
            node = self._model.node_from_index(idx)
            if node:
                self._select_node(node)

    def _remove_history_by_oid(self, oid: str) -> None:
        """按 oid 删除历史项并刷新。"""
        self._ud.remove_history_entry(oid)
        self._refresh_history()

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
        items = self._ud.favorites()["items"]
        self._fav_view.setRowCount(len(items))
        for r, it in enumerate(items):
            self._fav_view.setItem(r, 0, QTableWidgetItem(it.get("name", "")))
            self._fav_view.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))

    def _refresh_history(self) -> None:
        from datetime import datetime
        items = self._ud.history()["items"]
        # 按 timestamp 倒序(最新在最上);无 timestamp 的排末尾。
        # 不依赖存储顺序(LRU 插入在 timestamp 与顺序不一致时不可靠)。
        items = sorted(items, key=lambda e: e.get("timestamp") or 0, reverse=True)
        self._hist_view.setRowCount(len(items))
        for r, it in enumerate(items):
            ts = it.get("timestamp")
            time_text = ""
            if ts:
                time_text = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")
            self._hist_view.setItem(r, 0, QTableWidgetItem(time_text))
            self._hist_view.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))
            self._hist_view.setItem(r, 2, QTableWidgetItem(it.get("name", "")))
            # 索引列:旧记录无 index_values 键时 .get() 兜底为空(向后兼容)
            index_text = format_index(it.get("index_values", {}))
            self._hist_view.setItem(r, 3, QTableWidgetItem(index_text))
        # 多行索引:行高自适应内容
        self._hist_view.resizeRowsToContents()

    def closeEvent(self, event) -> None:
        """关闭时持久化窗口状态:详情显隐、几何、分割比例、展开状态、列宽。"""
        import base64
        cfg = self._ud.config()
        cfg["detail_visible"] = self._detail_btn.isChecked()
        # saveGeometry 返回 QByteArray,转 base64 字符串以便 JSON 序列化
        cfg["window_geometry"] = base64.b64encode(
            bytes(self.saveGeometry())
        ).decode("ascii")
        cfg["split_sizes"] = self._splitter.sizes()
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
