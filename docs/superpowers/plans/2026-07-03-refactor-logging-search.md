# 第一档优化(main_window 拆分 + kernel 日志 + 搜索反馈)Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 拆分 main_window.py(706 行)为 3 个文件(抽 detail_panels + layout_persistence)、给 6 处静默 except 补 debug 日志、搜索无结果时显示提示而非隐藏。

**Architecture:** #1 是纯重构(无状态函数抽出,行为不变),228 个现有测试是不变性保护网。#2 给 kernel 层静默 except 加 logger.debug(debug 级别,no-op 不影响输出)。#3 是 _on_search 末尾的小逻辑改动。

**Tech Stack:** Python 3.11+, PySide6, pytest + pytest-qt

**规格文件:** `docs/superpowers/specs/2026-07-03-refactor-logging-search-design.md`

---

## 文件结构

| 文件 | 职责 | 动作 |
|---|---|---|
| `ui/layout_persistence.py` | 列宽/splitter 持久化(无状态函数) | 新增 |
| `ui/detail_panels.py` | 收藏/历史表交互 + format_index(无状态函数 + 回调) | 新增 |
| `ui/main_window.py` | 窗口骨架 + 导入 + 树交互 + 搜索(降至 ~450 行) | 修改 |
| `kernel/tree_builder.py` | 4 处静默 except 补 debug 日志 | 修改 |
| `ui/resources.py` | 1 处静默 except 补 debug 日志 | 修改 |
| 测试 | 现有测试 import 路径更新 + 新增少量 | 修改/新增 |

依赖顺序:layout_persistence(无依赖)→ detail_panels(无依赖)→ main_window 接入两个模块 → kernel 日志(独立)→ 搜索反馈(独立)。每个 Task 后跑全量测试确保行为不变。

---

## Task 1: 新增 layout_persistence.py(TDD)

**Files:**
- Create: `src/hwtransmib/ui/layout_persistence.py`
- Create: `tests/ui/test_layout_persistence.py`

纯抽出,逻辑从 main_window 的 `_apply_table_column_widths` / `_apply_column_widths` / `_apply_detail_split` 复制过来,改为接收控件参数的无状态函数。

- [ ] **Step 1: 写测试 — 验证函数行为**

Create `tests/ui/test_layout_persistence.py`:

```python
"""layout_persistence.py 无状态布局函数测试。"""
from PySide6.QtWidgets import QSplitter, QTableWidget, QTreeView

from hwtransmib.ui.layout_persistence import (
    apply_table_widths, apply_tree_widths, apply_detail_split,
)


def test_apply_table_widths_uses_saved(qtbot):
    """有有效 saved 记录时,应用保存的列宽。"""
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    apply_table_widths(table, [300, 200], [0.6, 0.4])
    assert table.columnWidth(0) == 300
    assert table.columnWidth(1) == 200


def test_apply_table_widths_fallback_ratios(qtbot):
    """无 saved 时按 ratios × fallback_width 分配。"""
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    apply_table_widths(table, None, [0.5, 0.5], fallback_width=400)
    assert table.columnWidth(0) == 200
    assert table.columnWidth(1) == 200


def test_apply_table_widths_invalid_saved_fallback(qtbot):
    """saved 含 0/非法值时回退 ratios。"""
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    apply_table_widths(table, [0, 0], [0.5, 0.5], fallback_width=400)
    assert table.columnWidth(0) > 0
    assert table.columnWidth(1) > 0


def test_apply_tree_widths_uses_saved(qtbot):
    """MIB 树列宽:有效 saved 时应用。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    apply_tree_widths(tree, [400, 200])
    assert tree.columnWidth(0) == 400
    assert tree.columnWidth(1) == 200


def test_apply_detail_split_uses_saved(qtbot):
    """详情 splitter:有效 saved 时应用。"""
    from PySide6.QtCore import Qt
    splitter = QSplitter(Qt.Orientation.Horizontal)
    qtbot.addWidget(splitter)
    apply_detail_split(splitter, [400, 300])
    sizes = splitter.sizes()
    assert sizes[0] > 0 and sizes[1] > 0


def test_apply_detail_split_invalid_fallback(qtbot):
    """saved 无效时按 6:4 回退(比例断言,非精确值)。"""
    from PySide6.QtCore import Qt
    splitter = QSplitter(Qt.Orientation.Horizontal)
    qtbot.addWidget(splitter)
    splitter.resize(1000, 100)  # 给 splitter 实际宽度
    apply_detail_split(splitter, None)
    sizes = splitter.sizes()
    assert sizes[0] > 0 and sizes[1] > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_layout_persistence.py -v`
Expected: FAIL (ModuleNotFoundError)

- [ ] **Step 3: Create layout_persistence.py**

Create `src/hwtransmib/ui/layout_persistence.py`:

```python
"""布局持久化:列宽/splitter 比例应用(无状态函数)。

从 main_window 抽出,接收控件 + 配置数据,纯操作无状态。
"""
from __future__ import annotations

from PySide6.QtWidgets import QHeaderView, QSplitter, QTableWidget, QTreeView


def apply_table_widths(table: QTableWidget, saved: list | None,
                       ratios: list[float], fallback_width: int = 600) -> None:
    """通用列宽应用:Interactive 模式 + 持久化 + 默认比例回退。

    saved 为空/长度不符/含非正值时,按 ratios 比例 × fallback_width 分配。
    """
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


def apply_tree_widths(tree: QTreeView, saved: list | None) -> None:
    """MIB 树列宽:有记录用记录,否则按 2:1。"""
    header = tree.header()
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)

    if saved and len(saved) == 2 and saved[0] > 0 and saved[1] > 0:
        tree.setColumnWidth(0, saved[0])
        tree.setColumnWidth(1, saved[1])
    else:
        total = max(tree.viewport().width(), 600)
        w0 = total * 2 // 3
        w1 = total - w0
        tree.setColumnWidth(0, w0)
        tree.setColumnWidth(1, w1)


def apply_detail_split(splitter: QSplitter, saved: list | None) -> None:
    """详情 splitter 比例:saved 无效时按当前宽度 6:4。"""
    if saved and len(saved) == 2 and saved[0] > 0 and saved[1] > 0:
        splitter.setSizes(saved)
    else:
        total = max(splitter.width(), 600)
        w0 = total * 6 // 10
        w1 = total - w0
        splitter.setSizes([w0, w1])
```

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/ui/test_layout_persistence.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/hwtransmib/ui/layout_persistence.py tests/ui/test_layout_persistence.py
git commit -m "refactor(ui): extract layout_persistence module (no-state functions)"
```

---

## Task 2: 新增 detail_panels.py(TDD)

**Files:**
- Create: `src/hwtransmib/ui/detail_panels.py`
- Create: `tests/ui/test_detail_panels.py`

抽出收藏/历史表交互 + format_index。无状态函数 + PanelCallbacks 回调 dataclass。

- [ ] **Step 1: 写测试 — format_index + refresh + 回调机制**

Create `tests/ui/test_detail_panels.py`:

```python
"""detail_panels.py 收藏/历史表交互测试。"""
from hwtransmib.ui.detail_panels import format_index, PanelCallbacks


def test_format_index_empty():
    assert format_index({}) == ""


def test_format_index_single():
    assert format_index({"ifIndex": "5"}) == "ifIndex = 5"


def test_format_index_compound():
    result = format_index({"ifIndex": "5", "ifDescr": "eth0"})
    assert result == "ifIndex = 5\nifDescr = eth0"


def test_refresh_favorites_fills_table(qtbot):
    """refresh_favorites 把 items 填入表格。"""
    from PySide6.QtWidgets import QTableWidget
    from hwtransmib.ui.detail_panels import refresh_favorites
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    items = [{"name": "ifDescr", "oid": "1.2.3"}]
    refresh_favorites(table, items)
    assert table.rowCount() == 1
    assert table.item(0, 0).text() == "ifDescr"
    assert table.item(0, 1).text() == "1.2.3"


def test_refresh_history_sorts_by_timestamp_desc(qtbot):
    """refresh_history 按 timestamp 倒序填充。"""
    from PySide6.QtWidgets import QTableWidget
    from hwtransmib.ui.detail_panels import refresh_history
    table = QTableWidget(0, 4)
    qtbot.addWidget(table)
    items = [
        {"oid": "1.1", "name": "a", "timestamp": 1000},
        {"oid": "1.3", "name": "c", "timestamp": 3000},
        {"oid": "1.2", "name": "b", "timestamp": 2000},
    ]
    refresh_history(table, items)
    names = [table.item(r, 2).text() for r in range(table.rowCount())]
    assert names == ["c", "b", "a"]


def test_panel_callbacks_dataclass():
    """PanelCallbacks 可构造,字段正确。"""
    cbs = PanelCallbacks(
        copy_text=lambda s: None,
        select_node=lambda n: None,
        jump_to_oid=lambda o: None,
        refresh=lambda: None,
    )
    assert callable(cbs.copy_text)
    assert callable(cbs.select_node)
    assert callable(cbs.jump_to_oid)
    assert callable(cbs.refresh)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_detail_panels.py -v`
Expected: FAIL (ModuleNotFoundError)

- [ ] **Step 3: Create detail_panels.py**

Create `src/hwtransmib/ui/detail_panels.py`:

```python
"""收藏/历史表交互:刷新、双击、右键菜单(无状态函数 + 回调)。

从 main_window 抽出,通过 PanelCallbacks 回调 MainWindow 能力,
不持有状态、不依赖 MainWindow 类(避免循环依赖)。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QTableWidget, QTableWidgetItem

from hwtransmib.kernel.model import MibNode
from hwtransmib.ui.icons import icon


@dataclass
class PanelCallbacks:
    """详情面板交互所需的 MainWindow 回调。"""
    copy_text: Callable[[str], None]
    select_node: Callable[[MibNode], None]
    jump_to_oid: Callable[[str], None]
    refresh: Callable[[], None]


def format_index(values: dict[str, str]) -> str:
    """格式化索引值为多行文本:联合索引每组一行 '节点名 = 值'。

    空索引返回空字符串。用于历史表"索引"列显示。
    """
    if not values:
        return ""
    return "\n".join(f"{k} = {v}" for k, v in values.items())


def refresh_favorites(table: QTableWidget, items: list[dict]) -> None:
    """填充收藏表数据。"""
    table.setRowCount(len(items))
    for r, it in enumerate(items):
        table.setItem(r, 0, QTableWidgetItem(it.get("name", "")))
        table.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))


def refresh_history(table: QTableWidget, items: list[dict]) -> None:
    """填充历史表数据(按 timestamp 倒序)。"""
    items = sorted(items, key=lambda e: e.get("timestamp") or 0, reverse=True)
    table.setRowCount(len(items))
    for r, it in enumerate(items):
        ts = it.get("timestamp")
        time_text = ""
        if ts:
            time_text = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")
        table.setItem(r, 0, QTableWidgetItem(time_text))
        table.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))
        table.setItem(r, 2, QTableWidgetItem(it.get("name", "")))
        table.setItem(r, 3, QTableWidgetItem(format_index(it.get("index_values", {}))))
    table.resizeRowsToContents()


def on_fav_double_click(table: QTableWidget, row: int, model, select_cb) -> None:
    """收藏表双击 → 在树中定位节点。"""
    oid_item = table.item(row, 1)
    if oid_item is None or model is None:
        return
    oid = oid_item.text()
    idx = model.index_from_oid(oid)
    if idx.isValid():
        node = model.node_from_index(idx)
        if node:
            select_cb(node)


def on_fav_context_menu(table: QTableWidget, pos, parent, ud, cbs: PanelCallbacks) -> None:
    """收藏表右键:复制 OID / 取消收藏。"""
    item = table.itemAt(pos)
    if item is None:
        return
    row = item.row()
    oid_item = table.item(row, 1)
    if oid_item is None:
        return
    oid = oid_item.text()
    menu = QMenu(parent)
    copy_act = QAction(icon("copy"), "复制 OID", parent)
    copy_act.triggered.connect(lambda: cbs.copy_text(oid))
    menu.addAction(copy_act)
    menu.addSeparator()
    remove_act = QAction(icon("star-off"), "取消收藏", parent)
    remove_act.triggered.connect(lambda: (ud.remove_favorite(oid), cbs.refresh()))
    menu.addAction(remove_act)
    menu.exec(table.viewport().mapToGlobal(pos))


def on_hist_double_click(table: QTableWidget, row: int, copy_cb) -> None:
    """历史表双击 → 复制该项 OID。"""
    oid_item = table.item(row, 1)
    if oid_item is None:
        return
    copy_cb(oid_item.text())


def on_hist_context_menu(table: QTableWidget, pos, parent, ud, model,
                         cbs: PanelCallbacks) -> None:
    """历史表右键:复制 OID / 跳转节点 / 删除。"""
    item = table.itemAt(pos)
    if item is None:
        return
    row = item.row()
    oid = table.item(row, 1).text()
    menu = QMenu(parent)
    copy_act = QAction(icon("copy"), "复制 OID", parent)
    copy_act.triggered.connect(lambda: cbs.copy_text(oid))
    menu.addAction(copy_act)
    jump_act = QAction("跳转节点", parent)
    if model is not None and model.index_from_oid(oid).isValid():
        jump_act.triggered.connect(lambda: cbs.jump_to_oid(oid))
    else:
        jump_act.setEnabled(False)
    menu.addAction(jump_act)
    menu.addSeparator()
    del_act = QAction(icon("star-off"), "删除该项", parent)
    del_act.triggered.connect(lambda: (ud.remove_history_entry(oid), cbs.refresh()))
    menu.addAction(del_act)
    menu.exec(table.viewport().mapToGlobal(pos))
```

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/ui/test_detail_panels.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/hwtransmib/ui/detail_panels.py tests/ui/test_detail_panels.py
git commit -m "refactor(ui): extract detail_panels module (fav/hist table interactions)"
```

---

## Task 3: main_window 接入两个新模块(纯重构)

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`
- Modify: `tests/ui/test_main_window_state.py` (import 路径更新)

这是核心重构 Task:删除 main_window 里抽出的方法,改为调用新模块。行为必须完全不变。

- [ ] **Step 1: 更新 test_main_window_state.py 的 format_index import**

在 `tests/ui/test_main_window_state.py` line 7,把:
```python
from hwtransmib.ui.main_window import MainWindow, format_index
```
改为:
```python
from hwtransmib.ui.detail_panels import format_index
from hwtransmib.ui.main_window import MainWindow
```

- [ ] **Step 2: 在 main_window.py 顶部添加新模块 import + format_index re-export**

在 import 区(line 29-30 附近,`from hwtransmib.ui.icons import icon` 之后)添加:

```python
from hwtransmib.ui.detail_panels import (
    PanelCallbacks, format_index, refresh_favorites, refresh_history,
    on_fav_double_click, on_fav_context_menu, on_hist_double_click,
    on_hist_context_menu,
)
from hwtransmib.ui.layout_persistence import (
    apply_detail_split, apply_table_widths, apply_tree_widths,
)
```

注意:`format_index` 通过 import 自动成为 main_window 模块的属性(re-export),保持向后兼容。删除原 main_window.py 顶部 `def format_index(...)` 函数定义(line 37-44)。

- [ ] **Step 3: 替换布局持久化方法**

(a) 删除 `_apply_column_widths` 方法(line 327-347),替换为调用新函数的薄 wrapper:

```python
    def _apply_column_widths(self) -> None:
        """应用 MIB 树列宽。"""
        apply_tree_widths(self._tree, self._ud.config().get("tree_column_widths"))
```

(b) 删除 `_apply_table_column_widths` 静态方法(line 349-369,整个方法,逻辑已在 layout_persistence)。

(c) 替换 `_apply_fav_column_widths` 和 `_apply_hist_column_widths`(保留方法名,改内部调用):

```python
    def _apply_fav_column_widths(self) -> None:
        """收藏表列宽:[节点 0.55, OID 0.45]。"""
        apply_table_widths(self._fav_view,
                           self._ud.config().get("fav_column_widths"),
                           [0.55, 0.45])

    def _apply_hist_column_widths(self) -> None:
        """历史表列宽:[时间 0.15, OID 0.35, 节点 0.20, 索引 0.30]。"""
        apply_table_widths(self._hist_view,
                           self._ud.config().get("hist_column_widths"),
                           [0.15, 0.35, 0.20, 0.30])
```

(d) 替换 `_apply_detail_split`:

```python
    def _apply_detail_split(self) -> None:
        """应用详情区 splitter 比例。"""
        apply_detail_split(self._detail_splitter,
                           self._ud.config().get("detail_split_sizes"))
```

- [ ] **Step 4: 替换详情面板交互方法**

(a) 在 `__init__` 或 `_build_detail` 里,创建 PanelCallbacks 实例。在 `_build_detail` 末尾(return box 之前)添加:

```python
        self._panel_cbs = PanelCallbacks(
            copy_text=self._copy_text,
            select_node=self._select_node,
            jump_to_oid=self._jump_to_oid,
            refresh_favorites=self._refresh_favorites,
            refresh_history=self._refresh_history,
        )
```

**重要**:PanelCallbacks.refresh 需要同时刷新两个表(收藏操作后两个表都可能变)。但当前回调设计是单一 `refresh`。简化:`refresh` 回调调一个同时刷新两个表的方法。在 MainWindow 加:

```python
    def _refresh_all_panels(self) -> None:
        """刷新收藏和历史两个表(详情面板操作后调用)。"""
        self._refresh_favorites()
        self._refresh_history()
```

PanelCallbacks 的 refresh 绑定 `self._refresh_all_panels`。

修正 (a) 的 PanelCallbacks 构造:

```python
        self._panel_cbs = PanelCallbacks(
            copy_text=self._copy_text,
            select_node=self._select_node,
            jump_to_oid=self._jump_to_oid,
            refresh=self._refresh_all_panels,
        )
```

(b) 更新表格信号连接(在 `_build_detail` 里,收藏/历史表创建后,第二梯队加的信号连接处)。当前:
```python
        self._fav_view.cellDoubleClicked.connect(self._on_fav_double_click)
        ...
        self._fav_view.customContextMenuRequested.connect(self._on_fav_context_menu)
        ...
        self._hist_view.cellDoubleClicked.connect(self._on_hist_double_click)
        ...
        self._hist_view.customContextMenuRequested.connect(self._on_hist_context_menu)
```
改为(用 lambda 适配参数,传入控件 + model + callbacks):
```python
        self._fav_view.cellDoubleClicked.connect(
            lambda r, c: on_fav_double_click(self._fav_view, r, self._model, self._panel_cbs.select_node)
        )
        self._fav_view.customContextMenuRequested.connect(
            lambda pos: on_fav_context_menu(self._fav_view, pos, self, self._ud, self._panel_cbs)
        )
        self._hist_view.cellDoubleClicked.connect(
            lambda r, c: on_hist_double_click(self._hist_view, r, self._panel_cbs.copy_text)
        )
        self._hist_view.customContextMenuRequested.connect(
            lambda pos: on_hist_context_menu(self._hist_view, pos, self, self._ud, self._model, self._panel_cbs)
        )
```

(c) 替换 `_refresh_favorites` 和 `_refresh_history`(改为调用新函数):

```python
    def _refresh_favorites(self) -> None:
        refresh_favorites(self._fav_view, self._ud.favorites()["items"])

    def _refresh_history(self) -> None:
        refresh_history(self._hist_view, self._ud.history()["items"])
```

(d) 删除这些方法(逻辑已移到 detail_panels):`_on_fav_double_click`、`_on_fav_context_menu`、`_remove_favorite_by_oid`、`_on_hist_double_click`、`_on_hist_context_menu`、`_remove_history_by_oid`。

(e) 保留 `_jump_to_oid`(窗口级能力,被 PanelCallbacks.jump_to_oid 引用)、`_toggle_favorite`(在树右键菜单用,非详情面板)、`_copy_text`(被 PanelCallbacks.copy_text 引用)。

- [ ] **Step 5: 运行全量测试(关键安全网)**

Run: `uv run pytest -q`
Expected: 全部通过(228)。这是纯重构,行为不变。如果有测试失败,说明重构引入了行为差异,必须修复。

**特别注意**:`test_fav_double_click_jumps_to_node` / `test_hist_double_click_copies_oid` 等第二梯队的测试直接调 `w._on_fav_double_click(...)` —— 这些方法已删除。需要更新这些测试改为通过信号触发,或直接调用 detail_panels 函数。读测试文件确认哪些测试直接调了被删方法,更新它们。

- [ ] **Step 6: Commit**

```bash
git add src/hwtransmib/ui/main_window.py tests/ui/test_main_window_state.py
git commit -m "refactor(ui): wire main_window to layout_persistence + detail_panels"
```

---

## Task 4: kernel 日志(6 处静默 except)

**Files:**
- Modify: `src/hwtransmib/kernel/tree_builder.py`(4 处)
- Modify: `src/hwtransmib/ui/resources.py`(1 处)
- Modify: `src/hwtransmib/ui/main_window.py`(1 处,图标加载)

- [ ] **Step 1: tree_builder.py — 加 logger + 4 处 except 补日志**

在 `src/hwtransmib/kernel/tree_builder.py` 顶部 import 区后添加:
```python
import logging

logger = logging.getLogger(__name__)
```

找到 4 处 `except Exception`(或 `except error.SmiError` 配 Exception 兜底):
- `_probe` 方法里的 `except error.SmiError: pass`(line ~88)和 `except Exception` 兜底
- `_call` 方法里的 `except Exception`(line ~124, ~129)
- `_syntax_info_of_symbol` 里的 `except error.SmiError`(line ~167)
- `_oid_of_symbol` 里的 `except error.SmiError`(line ~185)

**读 tree_builder.py 确认每处 except 的精确上下文**,然后在每处 `except` 块内(现有 `pass` 或 `return None` 之前)加 `logger.debug(...)`。示例:

```python
        except error.SmiError:
            logger.debug("探测节点 %s 属性失败", oid, exc_info=True)
```

对 `_call` 的 except:
```python
        except Exception:
            logger.debug("调用 %s 失败", method, exc_info=True)
```

注意:不改变 except 的控制流(仍 return None/pass),只补日志。

- [ ] **Step 2: resources.py — 加 logger + 1 处 except 补日志**

在 `src/hwtransmib/ui/resources.py` 顶部添加:
```python
import logging

logger = logging.getLogger(__name__)
```

`resource_dir` 的 `except Exception: return None`(line ~30)改为:
```python
    except Exception:
        logger.debug("资源路径解析失败: %s", subpath, exc_info=True)
        return None
```

- [ ] **Step 3: main_window.py — 加 logger + 图标 except 补日志**

在 `src/hwtransmib/ui/main_window.py` 顶部添加:
```python
import logging

logger = logging.getLogger(__name__)
```

`__init__` 里图标加载的 `except Exception: pass`(line ~72)改为:
```python
        except Exception:
            logger.debug("窗口图标加载失败", exc_info=True)
```

- [ ] **Step 4: 运行全量测试**

Run: `uv run pytest -q`
Expected: 全部通过(日志是 debug no-op,不影响行为)。

- [ ] **Step 5: Commit**

```bash
git add src/hwtransmib/kernel/tree_builder.py src/hwtransmib/ui/resources.py src/hwtransmib/ui/main_window.py
git commit -m "feat: debug logging for silently-swallowed exceptions (6 sites)"
```

---

## Task 5: 搜索无结果反馈(TDD)

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`(`_on_search`)
- Modify: `tests/ui/test_main_window_state.py`

- [ ] **Step 1: 写失败测试**

在 `tests/ui/test_main_window_state.py` 末尾追加:

```python
def test_search_no_result_shows_hint(make_window, qtbot, monkeypatch):
    """搜索无结果时,列表可见且含'未找到匹配节点'提示。"""
    w = make_window()
    qtbot.addWidget(w)
    # make_window 未导入 MIB,搜索任何词都无结果(_search_svc 为 None)
    # 但 _search_svc 为 None 时走隐藏分支。需模拟有 service 但无结果。
    # 用一个返回空结果的 mock service
    class FakeSvc:
        def search(self, q, limit=100):
            return []
    w._search_svc = FakeSvc()
    w._on_search("zzzznotfound")
    assert w._search_results.isVisible()
    texts = [w._search_results.item(r).text()
             for r in range(w._search_results.count())]
    assert "未找到匹配节点" in texts
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_main_window_state.py::test_search_no_result_shows_hint -v`
Expected: FAIL (列表隐藏,isVisible() 为 False)

- [ ] **Step 3: 改 _on_search 末尾逻辑**

找到 `_on_search` 末尾(line ~473,`self._search_results.setVisible(len(results) > 0)` 及之后)。当前:
```python
        self._search_results.setVisible(len(results) > 0)
        if results:
            self._select_node(results[0].node)
```
改为:
```python
        if results:
            self._select_node(results[0].node)
            self._search_results.setVisible(True)
        else:
            hint = QListWidgetItem("未找到匹配节点")
            hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self._search_results.addItem(hint)
            self._search_results.setVisible(True)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/ui/test_main_window_state.py -v`
Expected: all pass (new + existing).

- [ ] **Step 5: Commit**

```bash
git add src/hwtransmib/ui/main_window.py tests/ui/test_main_window_state.py
git commit -m "feat(ui): show hint when search has no results (instead of hiding)"
```

---

## Task 6: 全量验证

- [ ] **Step 1: Run full test suite**

Run: `uv run pytest -q`
Expected: 全部通过(228 基线 + 新增测试)。

- [ ] **Step 2: 确认 main_window 行数下降**

Run: `wc -l src/hwtransmib/ui/main_window.py`
Expected: ~450-500 行(从 706 下降)。

- [ ] **Step 3: 手动冒烟(可选)**

Run: `uv run hwtransmib`,验证:导入 MIB、搜索(有/无结果)、收藏/历史表双击右键、列宽记忆、深色模式切换——全部行为不变。

- [ ] **Step 4: Done (verification only)**
