# UI 第三梯队优化(深色模式 + 快捷键 + 节点图例 + 空状态)Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 HWTransMIB 加上跟随系统的深色模式(QSS 变量化 + 双主题)、三个键盘快捷键、树顶部节点图例栏、未导入时的空状态引导卡片。

**Architecture:** 深色模式:现有 styles.qss 硬编码颜色改为 @变量占位符,新增 theme-light/dark.json 配色文件,styles.py 读模板+配色做变量替换,app.py 连 colorSchemeChanged 信号实时切换。快捷键用 QShortcut(StandardKey 自动平台映射)。图例用 QHBoxLayout 拼 icon+text。空状态用 QStackedWidget 切换。

**Tech Stack:** Python 3.11+, PySide6 (QShortcut/QStyleHints/QStackedWidget), pytest + pytest-qt

**规格文件:** `docs/superpowers/specs/2026-07-03-ui-tier3-polish-design.md`

---

## 文件结构

| 文件 | 职责 | 动作 |
|---|---|---|
| `resources/styles.qss` | 硬编码颜色 → @变量占位符 | 修改 |
| `resources/theme-light.json` | 浅色配色 token | 新增 |
| `resources/theme-dark.json` | 深色配色 token | 新增 |
| `ui/styles.py` | 变量替换 + _is_dark + _resolve_qss | 修改 |
| `ui/app.py` | 连接 colorSchemeChanged 信号 | 修改 |
| `ui/main_window.py` | 快捷键 + 图例 + 空状态 | 修改 |

依赖顺序:深色模式(qss/主题文件/styles.py/app.py)→ 快捷键 → 图例 → 空状态(后三个都在 main_window,空状态依赖树装配改动)。

---

## Task 1: 深色模式 — QSS 变量化 + 主题文件(TDD)

**Files:**
- Modify: `src/hwtransmib/ui/resources/styles.qss`
- Create: `src/hwtransmib/ui/resources/theme-light.json`
- Create: `src/hwtransmib/ui/resources/theme-dark.json`
- Modify: `src/hwtransmib/ui/styles.py`
- Modify: `tests/ui/test_styles.py`

**Step 1: 改造 styles.qss — 硬编码颜色 → @变量**

Replace ENTIRE content of `src/hwtransmib/ui/resources/styles.qss` with:

```css
/* HWTransMIB 全局样式表(变量化,配色由 theme-*.json 注入) */

QWidget {
    background-color: @bg;
    color: @text;
    font-size: 13px;
}

QPushButton {
    background-color: @primary;
    color: @surface;
    border: none;
    border-radius: 4px;
    padding: 6px 14px;
}
QPushButton:hover { background-color: @primary-hover; }
QPushButton:pressed { background-color: @primary-pressed; }
QPushButton:disabled { background-color: @muted-fill; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox {
    background-color: @surface;
    border: 1px solid @border;
    border-radius: 4px;
    padding: 4px 6px;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid @primary;
}

QPlainTextEdit {
    font-family: "Menlo", "Consolas", "Courier New", monospace;
}

QTreeView, QTreeWidget {
    background-color: @surface;
    alternate-background-color: @zebra;
    border: 1px solid @border;
    border-radius: 4px;
}
QTreeView::item { padding: 4px 2px; }
QTreeView::item:selected {
    background-color: @selected;
    color: @text;
}

QTableWidget {
    background-color: @surface;
    alternate-background-color: @zebra;
    gridline-color: @gridline;
    border: 1px solid @border;
    border-radius: 4px;
}
QTableWidget::item { padding: 4px 6px; }
QTableWidget::item:selected {
    background-color: @selected;
    color: @text;
}

QHeaderView::section {
    background-color: @header-bg;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid @gridline;
    border-bottom: 1px solid @gridline;
    font-weight: bold;
}

QSplitter::handle {
    background-color: @border;
}
QSplitter::handle:horizontal { width: 2px; }
QSplitter::handle:vertical { height: 2px; }
QSplitter::handle:hover { background-color: @muted-fill; }

QTabWidget::pane {
    border: 1px solid @border;
    border-radius: 4px;
}
QTabBar::tab {
    padding: 6px 12px;
    margin-right: 2px;
    border: 1px solid @border;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    background-color: @header-bg;
}
QTabBar::tab:selected {
    background-color: @surface;
    border-bottom: 2px solid @primary;
}

QGroupBox {
    border: 1px solid @gridline;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 8px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}

QStatusBar {
    border-top: 1px solid @border;
    background-color: @bg;
}

QListWidget {
    background-color: @surface;
    border: 1px solid @border;
    border-radius: 4px;
}
QListWidget::item { padding: 4px 6px; }
QListWidget::item:selected {
    background-color: @selected;
    color: @text;
}

QMenu {
    background-color: @surface;
    border: 1px solid @border;
}
QMenu::item { padding: 6px 24px; }
QMenu::item:selected { background-color: @selected; }

/* OID 构造对话框:错误预览文本红色 */
QTextEdit[error="true"] { color: @error; }

/* 节点图例栏(Task 3 用) */
#legend-bar { background-color: @header-bg; border-bottom: 1px solid @gridline; }
```

**Step 2: 创建 theme-light.json**

Create `src/hwtransmib/ui/resources/theme-light.json`:

```json
{
  "bg": "#f8f9fa",
  "surface": "#ffffff",
  "zebra": "#f4f5f7",
  "primary": "#2563eb",
  "primary-hover": "#1d4ed8",
  "primary-pressed": "#1e40af",
  "text": "#1f2937",
  "border": "#d1d5db",
  "gridline": "#e5e7eb",
  "header-bg": "#f3f4f6",
  "selected": "#dbeafe",
  "muted-fill": "#9ca3af",
  "error": "#dc2626"
}
```

**Step 3: 创建 theme-dark.json**

Create `src/hwtransmib/ui/resources/theme-dark.json`:

```json
{
  "bg": "#1e1e2e",
  "surface": "#2a2a3e",
  "zebra": "#252535",
  "primary": "#7aa2f7",
  "primary-hover": "#6b91f0",
  "primary-pressed": "#5a7de0",
  "text": "#cdd6f4",
  "border": "#45475a",
  "gridline": "#313244",
  "header-bg": "#313244",
  "selected": "#3b4252",
  "muted-fill": "#585b70",
  "error": "#f38ba8"
}
```

**Step 4: 改 styles.py — 变量替换 + 主题检测**

Replace ENTIRE content of `src/hwtransmib/ui/styles.py` with:

```python
"""全局样式加载:变量化 QSS + 双主题(跟随系统深浅)。

styles.qss 用 @变量占位符,theme-{light|dark}.json 提供配色。
应用时读模板 + 当前主题配色 → str.replace 替换 → setStyleSheet。
文件缺失/损坏均回退浅色或空样式,不阻断启动。
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hwtransmib.ui.resources import resource_dir


def _resource_base() -> str | None:
    """返回 resources 目录路径;找不到返回 None。"""
    return resource_dir("hwtransmib/ui/resources")


def _read_qss_template() -> str | None:
    """读 styles.qss 模板;找不到返回 None。"""
    base = _resource_base()
    if base is None:
        return None
    candidate = Path(base) / "styles.qss"
    if not candidate.is_file():
        return None
    try:
        return candidate.read_text(encoding="utf-8")
    except OSError:
        return None


def _read_theme(dark: bool) -> dict[str, str] | None:
    """读 theme-{dark|light}.json;找不到/损坏返回 None。"""
    base = _resource_base()
    if base is None:
        return None
    name = "theme-dark.json" if dark else "theme-light.json"
    candidate = Path(base) / name
    if not candidate.is_file():
        return None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return None


def _is_dark() -> bool:
    """检测系统当前是否深色主题。Unknown/不支持返回 False。"""
    from PySide6.QtGui import QGuiApplication
    hints = QGuiApplication.styleHints()
    return hints.colorScheme() == hints.ColorScheme.Dark


def _resolve_qss() -> str:
    """读 QSS 模板 + 当前主题配色 → 变量替换 → 返回完整 QSS。"""
    qss = _read_qss_template()
    if qss is None:
        return ""
    theme = _read_theme(_is_dark())
    if theme is None:
        theme = _read_theme(False)  # 深色缺失回退浅色
    if theme is None:
        return qss  # 配色全缺失,返回未替换模板(容错)
    for key, value in theme.items():
        qss = qss.replace(f"@{key}", value)
    return qss


def apply_app_style(app: QApplication) -> None:
    """应用当前主题的 QSS。文件缺失则跳过(不崩溃)。"""
    app.setStyleSheet(_resolve_qss())
```

**Step 5: 改 test_styles.py — 验证变量替换 + 深浅主题**

Replace ENTIRE content of `tests/ui/test_styles.py` with:

```python
"""styles.py 全局样式 + 主题变量替换测试。"""
from PySide6.QtWidgets import QApplication

from hwtransmib.ui import styles as styles_mod
from hwtransmib.ui.styles import apply_app_style, _resolve_qss, _read_theme


def test_apply_app_style_does_not_crash(qtbot):
    """应用全局样式不抛异常。"""
    app = QApplication.instance()
    apply_app_style(app)
    assert app.styleSheet() != ""


def test_apply_app_style_silent_when_missing(qtbot, monkeypatch):
    """QSS 模板解析失败时静默跳过,样式表为空。"""
    monkeypatch.setattr(styles_mod, "_read_qss_template", lambda: None)
    app = QApplication.instance()
    app.setStyleSheet("")  # 重置(session 级共享 app)
    apply_app_style(app)
    assert app.styleSheet() == ""


def test_resolve_qss_no_at_residuals():
    """_resolve_qss 替换后无残留 @变量。"""
    qss = _resolve_qss()
    assert qss != ""
    assert "@" not in qss  # 所有 @变量都已替换


def test_resolve_qss_uses_light_when_forced_light(monkeypatch):
    """强制浅色时,QSS 含浅色背景值。"""
    monkeypatch.setattr(styles_mod, "_is_dark", lambda: False)
    qss = _resolve_qss()
    assert "#f8f9fa" in qss  # 浅色 bg


def test_resolve_qss_uses_dark_when_forced_dark(monkeypatch):
    """强制深色时,QSS 含深色背景值。"""
    monkeypatch.setattr(styles_mod, "_is_dark", lambda: True)
    qss = _resolve_qss()
    assert "#1e1e2e" in qss  # 深色 bg


def test_read_theme_light():
    """浅色主题文件可读,含全部 13 个变量。"""
    theme = _read_theme(False)
    assert theme is not None
    expected_keys = {"bg", "surface", "zebra", "primary", "primary-hover",
                     "primary-pressed", "text", "border", "gridline",
                     "header-bg", "selected", "muted-fill", "error"}
    assert expected_keys <= set(theme.keys())


def test_read_theme_dark():
    """深色主题文件可读,含全部 13 个变量。"""
    theme = _read_theme(True)
    assert theme is not None
    expected_keys = {"bg", "surface", "zebra", "primary", "primary-hover",
                     "primary-pressed", "text", "border", "gridline",
                     "header-bg", "selected", "muted-fill", "error"}
    assert expected_keys <= set(theme.keys())


def test_read_theme_missing_returns_none(monkeypatch):
    """主题文件不存在时返回 None。"""
    monkeypatch.setattr(styles_mod, "_resource_base", lambda: None)
    assert _read_theme(False) is None
```

**Step 6: Run tests**

Run: `uv run pytest tests/ui/test_styles.py -v`
Expected: 8 passed.

**Step 7: Commit**

```bash
git add src/hwtransmib/ui/resources/styles.qss src/hwtransmib/ui/resources/theme-light.json src/hwtransmib/ui/resources/theme-dark.json src/hwtransmib/ui/styles.py tests/ui/test_styles.py
git commit -m "feat(ui): variable-based QSS + light/dark theme tokens"
```

---

## Task 2: 深色模式 — 系统主题监听(app.py)

**Files:**
- Modify: `src/hwtransmib/ui/app.py`

**Step 1: 连接 colorSchemeChanged 信号**

Read `src/hwtransmib/ui/app.py`. In `main()`, after `apply_app_style(app)` (added in tier-1) and before the icon block, add the signal connection. Current:

```python
def main() -> int:
    app = QApplication(sys.argv)

    # 全局扁平浅色样式
    from hwtransmib.ui.styles import apply_app_style
    apply_app_style(app)

    # 应用图标(窗口标题栏 + 任务栏)
```

Change to:

```python
def main() -> int:
    app = QApplication(sys.argv)

    # 全局样式(跟随系统深浅)
    from hwtransmib.ui.styles import apply_app_style
    apply_app_style(app)
    # 系统切换深浅模式时实时重应用 QSS
    app.styleHints().colorSchemeChanged.connect(lambda _: apply_app_style(app))

    # 应用图标(窗口标题栏 + 任务栏)
```

**Step 2: Run full UI tests**

Run: `uv run pytest tests/ui/ -q`
Expected: all pass (signal connection doesn't affect tests).

**Step 3: Commit**

```bash
git add src/hwtransmib/ui/app.py
git commit -m "feat(ui): react to system color scheme changes"
```

---

## Task 3: 节点图例栏(TDD)

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`
- Modify: `tests/ui/test_main_window_state.py`

**Step 1: Write failing test**

Append to `tests/ui/test_main_window_state.py`:

```python
def test_legend_bar_exists(make_window, qtbot):
    """图例栏存在,含 6 个图例项(模块/子树/标量/表/行/列)。"""
    w = make_window()
    qtbot.addWidget(w)
    assert hasattr(w, "_legend_bar")
    # 图例栏是可见 widget
    assert w._legend_bar is not None
    # 含 6 个文字 label(模块/子树/标量/表/行/列)
    labels = w._legend_bar.findChildren(type(w._status))  # QLabel 子对象
    texts = [lbl.text() for lbl in labels if lbl.text()]
    for expected in ["模块", "子树", "标量", "表", "行", "列"]:
        assert expected in texts, f"图例缺少 {expected}: {texts}"
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_main_window_state.py::test_legend_bar_exists -v`
Expected: FAIL (`_legend_bar` doesn't exist)

**Step 3: Add legend bar to main_window.py**

(a) Add `_LEGEND_ITEMS` constant. Before `class MainWindow` (after imports, near `_DIM_LABEL`), add:

```python
# 节点图例:图标名 + 文字
_LEGEND_ITEMS = [
    ("module", "模块"), ("subtree", "子树"), ("scalar", "标量"),
    ("table", "表"), ("row", "行"), ("column", "列"),
]
```

(b) In `_build_ui` (or `__init__` where the layout is built), insert the legend bar AFTER the search results list and BEFORE the splitter. Find `outer.addWidget(self._search_results)` (around line 107). After it, before `# 上下分割:树 + 详情`, add a call to build the legend:

```python
        outer.addWidget(self._search_results)

        # 节点图例栏
        self._legend_bar = self._build_legend()
        outer.addWidget(self._legend_bar)

        # 上下分割:树 + 详情
```

(c) Add `_build_legend` method (near `_build_detail`):

```python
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
```

**Step 4: Run test to verify pass**

Run: `uv run pytest tests/ui/test_main_window_state.py::test_legend_bar_exists -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/hwtransmib/ui/main_window.py tests/ui/test_main_window_state.py
git commit -m "feat(ui): node type legend bar above MIB tree"
```

---

## Task 4: 空状态引导卡片(TDD)

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`
- Modify: `tests/ui/test_main_window_state.py`

**Step 1: Write failing tests**

Append to `tests/ui/test_main_window_state.py`:

```python
def test_empty_state_shown_when_no_mib(make_window, qtbot):
    """未导入 MIB 时,树 stack 显示空状态页(index 0)。"""
    w = make_window()
    qtbot.addWidget(w)
    # make_window 未导入 MIB(_auto_reload_imports 无历史记录)
    assert w._tree_stack.currentIndex() == 0


def test_empty_state_hidden_after_import(make_window, qtbot, fixtures_mibs_dir):
    """导入 MIB 后,树 stack 切换到树页(index 1)。"""
    w = make_window()
    qtbot.addWidget(w)
    # 模拟导入
    w._import.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    root = w._import.get_root()
    w._model = MibTreeModel(root)
    w._tree.setModel(w._model)
    w._show_tree_page()  # 切换到树页
    assert w._tree_stack.currentIndex() == 1


def test_tree_refactor_unchanged(make_window, qtbot):
    """空状态改造后,self._tree 仍指向 PersistentTreeView(引用不变)。"""
    from hwtransmib.ui.persistent_tree_view import PersistentTreeView
    w = make_window()
    qtbot.addWidget(w)
    assert isinstance(w._tree, PersistentTreeView)
```

Note: `test_empty_state_hidden_after_import` uses `MibTreeModel` — verify it's imported in the test file (it is used elsewhere via `_setup_tree`).

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_main_window_state.py::test_empty_state_shown_when_no_mib -v`
Expected: FAIL (`_tree_stack` doesn't exist)

**Step 3: Modify main_window.py — QStackedWidget for tree area**

(a) In `__init__`, the tree creation block (around line 109-120). Current:

```python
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
        self._splitter.addWidget(self._tree)
```

Change to (wrap tree in QStackedWidget):

```python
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
```

IMPORTANT: `self._tree` is created BEFORE the stack and added to it — the reference `self._tree` stays valid (it's the same object, just parented to the stack). All existing `self._tree.xxx()` calls work unchanged.

(b) Add `_build_empty_state` and `_show_tree_page` methods (near `_build_detail`):

```python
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
```

(c) Add `QStackedWidget` to imports. Find the QtWidgets import block (line 18 area, has `QListWidget, QListWidgetItem, QMainWindow, ...`). Add `QStackedWidget` to it.

(d) Switch to tree page on successful import. Find `_auto_reload_imports` (around line 160, after `self._model = MibTreeModel(root)` and `self._tree.setModel(self._model)`). Add `self._show_tree_page()` after the model is set. The block:

```python
            self._model = MibTreeModel(root)
            self._tree.setModel(self._model)
            self._restore_expanded_state()
```
→
```python
            self._model = MibTreeModel(root)
            self._tree.setModel(self._model)
            self._show_tree_page()
            self._restore_expanded_state()
```

(e) Same for `_on_import`. Find where `_model` is set after successful import (around line 328, `self._model = MibTreeModel(root)` / `self._tree.setModel(self._model)`). Add `self._show_tree_page()` after `self._tree.setModel(self._model)`. The block:

```python
        root = self._import.get_root()
        self._model = MibTreeModel(root)
        self._tree.setModel(self._model)
        self._restore_expanded_state()
```
→
```python
        root = self._import.get_root()
        self._model = MibTreeModel(root)
        self._tree.setModel(self._model)
        self._show_tree_page()
        self._restore_expanded_state()
```

**Step 4: Run tests to verify pass**

Run: `uv run pytest tests/ui/test_main_window_state.py -v`
Expected: all pass (3 new + existing). Note: existing tests that use `_setup_tree` set model directly — they may need the stack to already be on page 1 OR the test manually calls `_show_tree_page`. Check if existing tests break; if `_setup_tree` tests need the tree visible, add `w._show_tree_page()` in the `_setup_tree` helper after setting model. Run full test file to see.

**Step 5: Commit**

```bash
git add src/hwtransmib/ui/main_window.py tests/ui/test_main_window_state.py
git commit -m "feat(ui): empty-state guide card via QStackedWidget"
```

---

## Task 5: 键盘快捷键(TDD)

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`
- Modify: `tests/ui/test_main_window_state.py`

**Step 1: Write failing tests**

Append to `tests/ui/test_main_window_state.py`:

```python
def test_shortcuts_exist(make_window, qtbot):
    """三个快捷键已注册(导入/搜索/详情)。"""
    from PySide6.QtGui import QShortcut
    w = make_window()
    qtbot.addWidget(w)
    shortcuts = w.findChildren(QShortcut)
    # 至少 3 个快捷键
    assert len(shortcuts) >= 3


def test_toggle_detail_shortcut_flips_button(make_window, qtbot):
    """详情快捷键 wrapper 切换按钮 checked 状态。"""
    w = make_window()
    qtbot.addWidget(w)
    initial = w._detail_btn.isChecked()
    w._toggle_detail_shortcut()
    assert w._detail_btn.isChecked() == (not initial)
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_main_window_state.py::test_shortcuts_exist -v`
Expected: FAIL (no QShortcut children)

**Step 3: Add shortcuts to main_window.py**

(a) Add imports. Find QtGui import (line 15, `from PySide6.QtGui import QAction, QClipboard`). Add `QKeySequence, QShortcut`:

```python
from PySide6.QtGui import QAction, QClipboard, QKeySequence, QShortcut
```

(b) In `__init__`, after the toolbar/buttons are created (after `outer.addLayout(toolbar)` around line 95), add shortcuts. Place after toolbar, before search results:

```python
        outer.addLayout(toolbar)

        # 键盘快捷键
        self._setup_shortcuts()

        # 搜索结果列表(工具栏下方,默认隐藏)
```

(c) Add `_setup_shortcuts` and `_toggle_detail_shortcut` methods (near `_toggle_detail`):

```python
    def _setup_shortcuts(self) -> None:
        """注册全局快捷键:导入/搜索/详情。"""
        QShortcut(QKeySequence.StandardKey.Open, self, self._on_import)
        QShortcut(QKeySequence.StandardKey.Find, self, self._search.setFocus)
        QShortcut(QKeySequence("Ctrl+D"), self, self._toggle_detail_shortcut)

    def _toggle_detail_shortcut(self) -> None:
        """快捷键切换详情区(通过按钮 toggled 信号,复用现有逻辑)。"""
        self._detail_btn.setChecked(not self._detail_btn.isChecked())
```

**Step 4: Run tests to verify pass**

Run: `uv run pytest tests/ui/test_main_window_state.py -v`
Expected: all pass (2 new + existing).

**Step 5: Commit**

```bash
git add src/hwtransmib/ui/main_window.py tests/ui/test_main_window_state.py
git commit -m "feat(ui): keyboard shortcuts (import/search/detail)"
```

---

## Task 6: 全量验证

- [ ] **Step 1: Run full test suite**

Run: `uv run pytest -q`
Expected: all pass (baseline 216 + new tests).

- [ ] **Step 2: Manual smoke test (optional, GUI)**

Run: `uv run hwtransmib`

Verify:
- 启动时树区显示空状态引导卡片(大图标+按钮+提示)
- 点空状态按钮 → 打开文件选择
- Ctrl/Cmd+O → 导入;Ctrl/Cmd+F → 聚焦搜索;Ctrl+D → 切详情
- 树上方有图例栏(6 种图标+文字)
- 系统切换深色模式 → UI 实时切换深色配色

- [ ] **Step 3: Done (verification only, no commit)**
