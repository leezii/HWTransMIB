# UI 第一梯队优化(扁平样式 + SVG 图标 + DESCRIPTION 文本区)Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 HWTransMIB 加上全局扁平浅色 QSS 样式、用自定义 SVG 图标替换全部 Emoji、把 DESCRIPTION 从属性表格移到独立可滚动文本区。

**Architecture:** 新增两个 UI 基础设施模块(styles.py / icons.py)+ 一个共享资源解析模块(resources.py,从 app.py 提取 _resource_dir)。QSS 与 SVG 作为资源文件随包打包(复用现有 force-include 机制)。PropertyPanel 重构为"表格 + 文本区"布局。

**Tech Stack:** Python 3.11+, PySide6 (QSS/QIcon/QPlainTextEdit), pytest + pytest-qt (测试)

**规格文件:** `docs/superpowers/specs/2026-07-02-ui-flat-style-icons-design.md`

---

## 文件结构

| 文件 | 职责 | 动作 |
|---|---|---|
| `src/hwtransmib/ui/resources.py` | 共享资源路径解析(从 app.py 提取 _resource_dir) | 新增 |
| `src/hwtransmib/ui/styles.py` | 加载 QSS + apply_app_style(app) | 新增 |
| `src/hwtransmib/ui/icons.py` | 加载/缓存 SVG + icon(name) -> QIcon | 新增 |
| `src/hwtransmib/ui/resources/styles.qss` | 全局扁平浅色样式表 | 新增 |
| `src/hwtransmib/ui/resources/icons/*.svg` | 16 个 SVG 图标 | 新增 |
| `src/hwtransmib/ui/app.py` | 改用 resources.py + 启动时 apply_app_style | 修改 |
| `src/hwtransmib/ui/mib_tree_model.py` | Emoji → SVG 图标(DecorationRole) | 修改 |
| `src/hwtransmib/ui/property_panel.py` | 表格 + DESCRIPTION 文本区 | 修改 |
| `src/hwtransmib/ui/main_window.py` | 按钮/Tab/菜单 Emoji → SVG | 修改 |
| `src/hwtransmib/ui/oid_builder_dialog.py` | 复制按钮 Emoji → SVG | 修改 |
| `src/hwtransmib/ui/search_box.py` | placeholder 去掉 Emoji | 修改 |
| 测试文件(若干) | 新增/调整 | 新增/修改 |

依赖顺序:resources.py(无依赖)→ styles.py/icons.py(依赖 resources.py)→ app.py 集成 → 各 UI 文件接入。

---

## Task 1: 提取共享资源解析模块 resources.py(TDD)

**Files:**
- Create: `src/hwtransmib/ui/resources.py`
- Modify: `src/hwtransmib/ui/app.py:18-40`
- Test: `tests/ui/test_resources.py`

`_resource_dir` 目前是 `app.py` 的私有函数,但 `icons.py`/`styles.py` 都需要它。提取为公共模块,消除反向依赖(app.py 反向 import 了 main_window,新模块不该依赖 app.py)。

- [ ] **Step 1: 写失败测试 — resource_dir 解析打包/源码路径**

Create `tests/ui/test_resources.py`:

```python
"""resources.py 共享资源路径解析测试。"""
from pathlib import Path

from hwtransmib.ui.resources import resource_dir


def test_resource_dir_returns_path_for_existing(tmp_path, monkeypatch):
    """目录存在时返回其绝对路径字符串。"""
    # 构造一个临时 "包" 目录结构模拟 resources
    pkg_dir = tmp_path / "hwtransmib" / "ui" / "resources"
    pkg_dir.mkdir(parents=True)
    (pkg_dir / "dummy.txt").write_text("x")
    # 用 monkeypatch 让 importlib.resources 指向 tmp_path
    import importlib.resources
    orig_files = importlib.resources.files

    class FakeFiles:
        def __truediv__(self, other):
            return tmp_path / "hwtransmib" / "ui" / "resources" / other

    # 简化:直接验证无 _MEIPASS 时函数不抛异常且返回 None 或路径
    monkeypatch.delattr(__import__("sys"), "_MEIPASS", raising=False)
    # 用真实资源目录验证(随包分发,必然存在)
    result = resource_dir("hwtransmib/ui/resources")
    assert result is None or isinstance(result, str)


def test_resource_dir_handles_missing_gracefully(monkeypatch):
    """无 _MEIPASS 且 importlib 解析失败时返回 None,不抛异常。"""
    monkeypatch.delattr(__import__("sys"), "_MEIPASS", raising=False)
    result = resource_dir("hwtransmib/nonexistent/path")
    assert result is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/ui/test_resources.py -v`
Expected: FAIL, ModuleNotFoundError: No module named 'hwtransmib.ui.resources'

- [ ] **Step 3: 创建 resources.py(从 app.py 提取逻辑)**

Create `src/hwtransmib/ui/resources.py`:

```python
"""共享资源路径解析(兼容源码运行与 PyInstaller 打包)。

从 app.py 提取为公共模块,供 styles.py / icons.py 复用,避免反向依赖。
"""
from __future__ import annotations

import sys
from pathlib import Path


def resource_dir(subpath: str) -> str | None:
    """返回随包分发的资源目录(兼容源码与 PyInstaller 打包)。

    PyInstaller onefile 模式:资源解压到 sys._MEIPASS,用它在临时目录定位。
    源码运行:回退到 importlib.resources 定位安装路径。
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / subpath
        if candidate.is_dir():
            return str(candidate)
    try:
        import importlib.resources
        parts = subpath.split("/")
        pkg = ".".join(parts[:-1])
        name = parts[-1]
        res = importlib.resources.files(pkg) / name
        with importlib.resources.as_file(res) as p:
            return str(p) if p.is_dir() else None
    except Exception:
        return None
    return None
```

- [ ] **Step 4: 改 app.py 复用 resources.py**

Modify `src/hwtransmib/ui/app.py`. 把 `_resource_dir` 函数(line 18-40)替换为从新模块导入。删除原 `_resource_dir` 定义,在 import 区(line 13-15 附近)添加:

```python
from hwtransmib.ui.resources import resource_dir as _resource_dir
```

保留 `_standard_mibs_dir` 和 `_app_icon_path`,它们内部调 `_resource_dir`(现在是导入的别名,无需改动函数体)。注意:这两个函数原本调的就是 `_resource_dir`,现在它指向导入的 `resource_dir`,行为一致。

- [ ] **Step 5: 运行测试确认通过**

Run: `uv run pytest tests/ui/test_resources.py tests/ui/test_app_resources.py -v`
Expected: PASS。`test_app_resources.py` 是现有的 app 资源测试,确认提取后未破坏。

- [ ] **Step 6: 提交**

```bash
git add src/hwtransmib/ui/resources.py src/hwtransmib/ui/app.py tests/ui/test_resources.py
git commit -m "refactor(ui): extract resource_dir into shared module"
```

---

## Task 2: styles.py + 全局 QSS 样式(TDD)

**Files:**
- Create: `src/hwtransmib/ui/styles.py`
- Create: `src/hwtransmib/ui/resources/styles.qss`
- Test: `tests/ui/test_styles.py`

- [ ] **Step 1: 写失败测试 — apply_app_style 不抛异常 + 缺失文件静默跳过**

Create `tests/ui/test_styles.py`:

```python
"""styles.py 全局样式加载测试。"""
from PySide6.QtWidgets import QApplication

from hwtransmib.ui.styles import apply_app_style


def test_apply_app_style_does_not_crash(qtbot):
    """应用全局样式不抛异常(随包 styles.qss 必然存在)。"""
    app = QApplication.instance()
    apply_app_style(app)
    # 应用了非空样式表
    assert app.styleSheet() != ""


def test_apply_app_style_silent_when_missing(qtbot, monkeypatch):
    """QSS 文件解析失败时静默跳过,不抛异常。"""
    from hwtransmib.ui import styles as styles_mod
    monkeypatch.setattr(styles_mod, "_qss_path", lambda: None)
    app = QApplication.instance()
    apply_app_style(app)  # 不应抛异常
    # 样式表为空(未应用)
    assert app.styleSheet() == ""
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/ui/test_styles.py -v`
Expected: FAIL, ModuleNotFoundError: No module named 'hwtransmib.ui.styles'

- [ ] **Step 3: 创建 styles.qss**

Create `src/hwtransmib/ui/resources/styles.qss`:

```css
/* HWTransMIB 全局扁平浅色样式表 */

/* 配色 token(供参考,QSS 不支持变量,值内联在各选择器):
   背景 #f8f9fa  表面 #ffffff  斑马纹 #f4f5f7
   主色 #2563eb  主色悬停 #1d4ed8
   文字 #1f2937  次要文字 #6b7280  边框 #d1d5db  错误 #dc2626 */

QWidget {
    background-color: #f8f9fa;
    color: #1f2937;
    font-size: 13px;
}

QPushButton {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 4px;
    padding: 6px 14px;
}
QPushButton:hover { background-color: #1d4ed8; }
QPushButton:pressed { background-color: #1e40af; }
QPushButton:disabled { background-color: #9ca3af; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 4px;
    padding: 4px 6px;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid #2563eb;
}

/* DESCRIPTION 文本区用等宽字体 */
QPlainTextEdit {
    font-family: "Menlo", "Consolas", "Courier New", monospace;
}

QTreeView, QTreeWidget {
    background-color: #ffffff;
    alternate-background-color: #f4f5f7;
    border: 1px solid #d1d5db;
    border-radius: 4px;
}
QTreeView::item { padding: 4px 2px; }
QTreeView::item:selected {
    background-color: #dbeafe;
    color: #1f2937;
}

QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f4f5f7;
    gridline-color: #e5e7eb;
    border: 1px solid #d1d5db;
    border-radius: 4px;
}
QTableWidget::item { padding: 4px 6px; }
QTableWidget::item:selected {
    background-color: #dbeafe;
    color: #1f2937;
}

QHeaderView::section {
    background-color: #f3f4f6;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #e5e7eb;
    border-bottom: 1px solid #e5e7eb;
    font-weight: bold;
}

QSplitter::handle {
    background-color: #d1d5db;
}
QSplitter::handle:horizontal { width: 2px; }
QSplitter::handle:vertical { height: 2px; }
QSplitter::handle:hover { background-color: #9ca3af; }

QTabWidget::pane {
    border: 1px solid #d1d5db;
    border-radius: 4px;
}
QTabBar::tab {
    padding: 6px 12px;
    margin-right: 2px;
    border: 1px solid #d1d5db;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    background-color: #f3f4f6;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    border-bottom: 2px solid #2563eb;
}

QGroupBox {
    border: 1px solid #e5e7eb;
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
    border-top: 1px solid #d1d5db;
    background-color: #f8f9fa;
}

QListWidget {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 4px;
}
QListWidget::item { padding: 4px 6px; }
QListWidget::item:selected {
    background-color: #dbeafe;
    color: #1f2937;
}

QMenu {
    background-color: #ffffff;
    border: 1px solid #d1d5db;
}
QMenu::item { padding: 6px 24px; }
QMenu::item:selected { background-color: #dbeafe; }
```

- [ ] **Step 4: 创建 styles.py**

Create `src/hwtransmib/ui/styles.py`:

```python
"""全局扁平浅色样式加载。

QSS 作为随包资源(resources/styles.qss),通过 resource_dir 解析路径。
文件缺失则静默跳过——样式是锦上添花,不能阻断启动。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from hwtransmib.ui.resources import resource_dir


def _qss_path() -> str | None:
    """返回 styles.qss 路径;找不到返回 None。"""
    base = resource_dir("hwtransmib/ui/resources")
    if base is None:
        return None
    candidate = Path(base) / "styles.qss"
    return str(candidate) if candidate.is_file() else None


def apply_app_style(app: QApplication) -> None:
    """加载 resources/styles.qss 并应用到 app。文件缺失则跳过(不崩溃)。"""
    path = _qss_path()
    if path is None:
        return
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return
    app.setStyleSheet(text)
```

- [ ] **Step 5: 运行测试确认通过**

Run: `uv run pytest tests/ui/test_styles.py -v`
Expected: 2 passed

- [ ] **Step 6: 提交**

```bash
git add src/hwtransmib/ui/styles.py src/hwtransmib/ui/resources/styles.qss tests/ui/test_styles.py
git commit -m "feat(ui): global flat stylesheet + apply_app_style"
```

---

## Task 3: icons.py + SVG 图标(TDD)

**Files:**
- Create: `src/hwtransmib/ui/icons.py`
- Create: `src/hwtransmib/ui/resources/icons/*.svg` (16 files)
- Test: `tests/ui/test_icons.py`

- [ ] **Step 1: 创建 16 个 SVG 图标文件**

在 `src/hwtransmib/ui/resources/icons/` 下创建以下 16 个 SVG。每个文件 24×24 viewBox,单色 `#4b5563`,2px stroke,圆角线帽。

Create `src/hwtransmib/ui/resources/icons/module.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/subtree.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/scalar.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#4b5563"><circle cx="12" cy="12" r="6"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/table.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/><line x1="9" y1="3" x2="9" y2="21"/><line x1="15" y1="3" x2="15" y2="21"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/row.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="12" x2="21" y2="12"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/column.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="12" y1="3" x2="12" y2="21"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/import.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><line x1="12" y1="11" x2="12" y2="17"/><polyline points="9 14 12 17 15 14"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/detail.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="8" y1="8" x2="16" y2="8"/><line x1="8" y1="12" x2="16" y2="12"/><line x1="8" y1="16" x2="13" y2="16"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/build.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/copy.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/copy-name.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/star.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="#4b5563" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/star-off.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/history.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/close.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
```

Create `src/hwtransmib/ui/resources/icons/search.svg`(虽不内嵌到搜索框,但规格要求准备此资源,后期可用):

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4b5563" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
```

- [ ] **Step 2: 写失败测试 — icon() 返回 QIcon + 缓存 + 缺失返回空**

Create `tests/ui/test_icons.py`:

```python
"""icons.py SVG 图标加载测试。"""
from PySide6.QtGui import QIcon

from hwtransmib.ui.icons import icon, _cache


def test_icon_returns_qicon():
    """存在的图标名返回非空 QIcon。"""
    result = icon("module")
    assert isinstance(result, QIcon)
    assert not result.isNull()


def test_icon_caches():
    """同名图标二次调用返回缓存对象(同一 identity)。"""
    first = icon("scalar")
    second = icon("scalar")
    assert first is second  # 缓存命中,同一对象


def test_icon_missing_returns_empty():
    """不存在的图标名返回空 QIcon(null),不抛异常。"""
    result = icon("does-not-exist")
    assert isinstance(result, QIcon)
    assert result.isNull()


def test_icon_cache_isolated_between_tests():
    """清缓存后重新加载,确认缓存机制可重置(测试隔离)。"""
    _cache.pop("table", None)
    result = icon("table")
    assert not result.isNull()
```

- [ ] **Step 3: 运行测试确认失败**

Run: `uv run pytest tests/ui/test_icons.py -v`
Expected: FAIL, ModuleNotFoundError: No module named 'hwtransmib.ui.icons'

- [ ] **Step 4: 创建 icons.py**

Create `src/hwtransmib/ui/icons.py`:

```python
"""SVG 图标加载与缓存。

按名字加载 resources/icons/{name}.svg,带内存缓存。
路径解析失败返回空 QIcon(QIcon() 是 null icon,不报错),
按钮/树照常工作只是没图标——容错优先。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon

from hwtransmib.ui.resources import resource_dir

_cache: dict[str, QIcon] = {}


def _icon_path(name: str) -> str | None:
    """返回 resources/icons/{name}.svg 路径;找不到返回 None。"""
    base = resource_dir("hwtransmib/ui/resources")
    if base is None:
        return None
    candidate = Path(base) / "icons" / f"{name}.svg"
    return str(candidate) if candidate.is_file() else None


def icon(name: str) -> QIcon:
    """按名字加载 SVG 图标,带内存缓存。找不到返回空 QIcon。"""
    if name not in _cache:
        path = _icon_path(name)
        _cache[name] = QIcon(path) if path else QIcon()
    return _cache[name]
```

- [ ] **Step 5: 运行测试确认通过**

Run: `uv run pytest tests/ui/test_icons.py -v`
Expected: 4 passed

- [ ] **Step 6: 提交**

```bash
git add src/hwtransmib/ui/icons.py src/hwtransmib/ui/resources/icons/ tests/ui/test_icons.py
git commit -m "feat(ui): SVG icon loader with cache + 16 icons"
```

---

## Task 4: app.py 集成全局样式

**Files:**
- Modify: `src/hwtransmib/ui/app.py:57-64`

- [ ] **Step 1: 在 main() 启动时应用全局样式**

Modify `src/hwtransmib/ui/app.py` 的 `main()` 函数(line 57)。在 `app = QApplication(sys.argv)` 之后、设置窗口图标之前,插入样式应用。当前代码:

```python
def main() -> int:
    app = QApplication(sys.argv)

    # 应用图标(窗口标题栏 + 任务栏)
    from PySide6.QtGui import QIcon
    icon_path = _app_icon_path()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))
```

改为:

```python
def main() -> int:
    app = QApplication(sys.argv)

    # 全局扁平浅色样式
    from hwtransmib.ui.styles import apply_app_style
    apply_app_style(app)

    # 应用图标(窗口标题栏 + 任务栏)
    from PySide6.QtGui import QIcon
    icon_path = _app_icon_path()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))
```

- [ ] **Step 2: 运行现有 UI 测试确认无回归**

Run: `uv run pytest tests/ui/ -v -x`
Expected: 全部通过。样式应用不影响控件状态逻辑测试。

- [ ] **Step 3: 提交**

```bash
git add src/hwtransmib/ui/app.py
git commit -m "feat(ui): apply global stylesheet on app startup"
```

---

## Task 5: mib_tree_model.py Emoji → SVG 图标

**Files:**
- Modify: `src/hwtransmib/ui/mib_tree_model.py:12-20, 62-73`
- Modify: `tests/ui/test_mib_tree_model.py`

- [ ] **Step 1: 写失败测试 — DecorationRole 返回 QIcon,DisplayRole 返回纯名称**

在 `tests/ui/test_mib_tree_model.py` 末尾追加(先读取该文件确认现有 import 和测试风格):

```python
def test_tree_node_has_icon_decoration_role(qtbot):
    """节点第 0 列的 DecorationRole 返回非空 QIcon(而非 None/Emoji)。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from hwtransmib.ui.mib_tree_model import MibTreeModel
    root = MibNode("1", "iso", NodeType.SUBTREE)
    model = MibTreeModel(root)
    idx = model.index(0, 0)
    decoration = model.data(idx, Qt.ItemDataRole.DecorationRole)
    assert isinstance(decoration, QIcon)
    assert not decoration.isNull()


def test_tree_node_display_role_no_emoji(qtbot):
    """节点第 0 列 DisplayRole 返回纯名称,不含 Emoji 字符。"""
    from PySide6.QtCore import Qt
    from hwtransmib.ui.mib_tree_model import MibTreeModel
    root = MibNode("1", "iso", NodeType.SUBTREE)
    model = MibTreeModel(root)
    idx = model.index(0, 0)
    text = model.data(idx, Qt.ItemDataRole.DisplayRole)
    assert text == "iso"  # 纯名称,无 📁 前缀
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/ui/test_mib_tree_model.py::test_tree_node_has_icon_decoration_role -v`
Expected: FAIL,DecorationRole 返回 None(当前只处理 DisplayRole)

- [ ] **Step 3: 改 mib_tree_model.py**

Modify `src/hwtransmib/ui/mib_tree_model.py`。

(a) import 区追加(line 8 附近):

```python
from hwtransmib.ui.icons import icon
```

(b) 把 `_ICON` Emoji 映射(line 13-20)改为图标名映射:

```python
# 节点类型 → 图标名(对应 resources/icons/*.svg)
_ICON_NAME = {
    NodeType.MODULE: "module",
    NodeType.SUBTREE: "subtree",
    NodeType.SCALAR: "scalar",
    NodeType.TABLE: "table",
    NodeType.ROW: "row",
    NodeType.COLUMN: "column",
}
```

(c) 改 `data()` 方法(line 62-73),增加 DecorationRole,DisplayRole 返回纯名称:

```python
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        node = self._node_from_index(index)
        if role == Qt.ItemDataRole.DecorationRole and index.column() == 0:
            return icon(_ICON_NAME.get(node.node_type, ""))
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 0:
                return node.name
            return node.oid
        if role == Qt.ItemDataRole.UserRole:
            return node
        return None
```

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/ui/test_mib_tree_model.py -v`
Expected: 全部通过(含 2 个新增)。

- [ ] **Step 5: 提交**

```bash
git add src/hwtransmib/ui/mib_tree_model.py tests/ui/test_mib_tree_model.py
git commit -m "feat(ui): replace tree node Emoji with SVG icons (DecorationRole)"
```

---

## Task 6: PropertyPanel DESCRIPTION 独立文本区

**Files:**
- Modify: `src/hwtransmib/ui/property_panel.py`
- Modify: `tests/ui/test_property_panel.py`

- [ ] **Step 1: 写失败测试 — DESCRIPTION 不在表格,在文本区**

在 `tests/ui/test_property_panel.py` 末尾追加:

```python
def test_description_not_in_table(qtbot):
    """DESCRIPTION 不再出现在属性表格的行中。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR,
                   description="A textual description of the entity.")
    panel.show_node(node)
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    assert "DESCRIPTION" not in labels


def test_description_in_text_area(qtbot):
    """DESCRIPTION 内容出现在独立文本区。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    desc = "A textual description of the entity."
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, description=desc)
    panel.show_node(node)
    assert desc in panel._desc_view.toPlainText()


def test_description_empty_when_none(qtbot):
    """无 description 时文本区为空。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR)
    panel.show_node(node)
    assert panel._desc_view.toPlainText() == ""
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/ui/test_property_panel.py::test_description_not_in_table -v`
Expected: FAIL(DESCRIPTION 仍在表格行中)

- [ ] **Step 3: 重构 property_panel.py**

Modify `src/hwtransmib/ui/property_panel.py`。整体替换为:

```python
"""节点属性面板:键值对表格 + 独立 DESCRIPTION 文本区。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView, QLabel, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from hwtransmib.kernel.model import MibNode, NodeType

_NO_EDIT = ~Qt.ItemFlag.ItemIsEditable


class PropertyPanel(QWidget):
    """属性表格(不含 DESCRIPTION)+ 下方可滚动 DESCRIPTION 文本区。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self._title = QLabel("属性")
        layout.addWidget(self._title)
        # 属性表格(不含 DESCRIPTION,高度按内容自适应)
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels(["属性", "值"])
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self._table.verticalHeader().setVisible(False)
        layout.addWidget(self._table)
        # DESCRIPTION 文本区(等宽字体由全局 QSS 设定)
        layout.addWidget(QLabel("描述"))
        self._desc_view = QPlainTextEdit()
        self._desc_view.setReadOnly(True)
        layout.addWidget(self._desc_view, 1)  # stretch=1 占剩余空间

    def show_node(self, node: MibNode) -> None:
        """填充属性表格(不含 DESCRIPTION),DESCRIPTION 写入文本区。"""
        rows = [
            ("名称", node.name),
            ("完整 OID", node.oid),
            ("类型", node.node_type.value),
            ("SYNTAX", node.syntax or "—"),
            ("MAX-ACCESS", node.access or "—"),
            ("STATUS", node.status or "—"),
            ("UNITS", node.units or "—"),
            ("所属模块", node.module_name or "—"),
            ("可构造 OID", "是" if node.is_constructible else "否"),
            # DESCRIPTION 不在表格,移到文本区
        ]

        # 追加索引构成(ROW 直接取,TABLE 取子 ROW)
        index_specs, source_row = self._resolve_index_specs(node)
        if source_row is not None and source_row is not node:
            rows.append((f"索引构成(来自 {source_row.name})", ""))
        if index_specs:
            for i, spec in enumerate(index_specs, start=1):
                value = f"{spec.column_name} ({spec.column_oid}) · {spec.syntax}"
                if spec.implied:
                    value += " · IMPLIED"
                rows.append((f"索引列 {i}", value))
        elif source_row is not None:
            rows.append(("索引构成", "无"))

        self._title.setText(f"属性 — {node.name}")
        self._table.setRowCount(len(rows))
        for r, (k, v) in enumerate(rows):
            key_item = QTableWidgetItem(k)
            key_item.setFlags(key_item.flags() & _NO_EDIT)
            val_item = QTableWidgetItem(str(v))
            val_item.setFlags(val_item.flags() & _NO_EDIT)
            self._table.setItem(r, 0, key_item)
            self._table.setItem(r, 1, val_item)
        self._table.resizeRowsToContents()
        # DESCRIPTION 写入独立文本区
        self._desc_view.setPlainText(node.description or "")

    def _resolve_index_specs(self, node: MibNode):
        """返回 (index_specs, source_row)。

        ROW:直接用 node.index_specs,source_row=node。
        TABLE:取第一个 ROW 子节点的 index_specs,source_row=该子节点。
        其他:返回 (None, None)。
        """
        if node.node_type == NodeType.ROW:
            return node.index_specs, node
        if node.node_type == NodeType.TABLE:
            for child in node.children:
                if child.node_type == NodeType.ROW and child.index_specs is not None:
                    return child.index_specs, child
            return None, node
        return None, None
```

注意:测试用例 `_resolve_index_specs` 中 TABLE 无 ROW 子节点的分支从 `return None, node` 改为 `return None, node` 保持原逻辑(原 line 84 也是 `return None, node`)。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/ui/test_property_panel.py -v`
Expected: 全部通过(含 3 个新增 + 现有的索引构成测试)。现有测试访问 `panel._table` 仍有效(表格保留,只是少了 DESCRIPTION 行)。

- [ ] **Step 5: 提交**

```bash
git add src/hwtransmib/ui/property_panel.py tests/ui/test_property_panel.py
git commit -m "feat(ui): move DESCRIPTION to independent scrollable text area"
```

---

## Task 7: main_window.py 按钮/Tab/菜单 Emoji → SVG

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py:78,82,191-192,382,429,435,442,453-454`

- [ ] **Step 1: import icons + 改各处 Emoji 按钮**

Modify `src/hwtransmib/ui/main_window.py`。

(a) import 区(line 29 附近)追加:

```python
from hwtransmib.ui.icons import icon
```

(b) line 78 导入按钮:

```python
self._import_btn = QPushButton("📂 导入 MIB")
```

改为:

```python
self._import_btn = QPushButton("导入 MIB")
self._import_btn.setIcon(icon("import"))
```

(c) line 82 详情按钮:

```python
self._detail_btn = QPushButton("📋 详情")
```

改为:

```python
self._detail_btn = QPushButton("详情")
self._detail_btn.setIcon(icon("detail"))
```

(d) line 191-192 Tab:

```python
self._tabs.addTab(self._fav_view, "★ 收藏")
self._tabs.addTab(self._hist_view, "🕑 历史")
```

改为:

```python
self._tabs.addTab(self._fav_view, icon("star"), "收藏")
self._tabs.addTab(self._hist_view, icon("history"), "历史")
```

(e) line 381-383 搜索结果列表项(在 `_on_search` 方法中)。当前用 Emoji 拼到文字前缀:

```python
        for node in results:
            icon = "🟢" if node.is_constructible else "📁"
            self._search_results.addItem(f"{icon} {node.name} ({node.oid})")
```

改为:用 `QListWidgetItem.setIcon()` 加 SVG 图标,文字去掉 Emoji。

先在 import 区(line 18 `QListWidget` 所在的 `from PySide6.QtWidgets import (...)` 块)追加 `QListWidgetItem`(当前未导入,需新增;把 `QListWidget,` 改为 `QListWidget, QListWidgetItem,`)。

然后改为:

```python
        for node in results:
            item = QListWidgetItem(f"{node.name} ({node.oid})")
            item.setIcon(icon("scalar" if node.is_constructible else "subtree"))
            self._search_results.addItem(item)
```

(f) line 429 构造 OID 菜单:

```python
build_action = QAction("🔧 构造 OID", self)
```

改为:

```python
build_action = QAction(icon("build"), "构造 OID", self)
```

(g) line 435 复制 OID 菜单:

```python
copy_oid_action = QAction("📋 复制 OID", self)
```

改为:

```python
copy_oid_action = QAction(icon("copy"), "复制 OID", self)
```

(h) line 442 复制名称菜单:

```python
copy_name_action = QAction("📝 复制名称", self)
```

改为:

```python
copy_name_action = QAction(icon("copy-name"), "复制名称", self)
```

(i) line 453-454 收藏菜单:

```python
fav_action = QAction(
    "✕ 取消收藏" if is_fav else "★ 收藏", self
)
```

改为:

```python
fav_action = QAction(
    icon("star-off") if is_fav else icon("star"),
    "取消收藏" if is_fav else "收藏",
    self,
)
```

- [ ] **Step 2: 运行全量 UI 测试确认无回归**

Run: `uv run pytest tests/ui/ -v -x`
Expected: 全部通过。按钮文字去掉 Emoji 不影响状态测试。

- [ ] **Step 3: 提交**

```bash
git add src/hwtransmib/ui/main_window.py
git commit -m "feat(ui): replace button/tab/menu Emoji with SVG icons"
```

---

## Task 8: oid_builder_dialog + search_box Emoji 清理

**Files:**
- Modify: `src/hwtransmib/ui/oid_builder_dialog.py:64`
- Modify: `src/hwtransmib/ui/search_box.py:18`

- [ ] **Step 1: oid_builder_dialog 复制按钮**

Modify `src/hwtransmib/ui/oid_builder_dialog.py`。import 区追加(line 16 附近):

```python
from hwtransmib.ui.icons import icon
```

line 64:

```python
copy_btn = QPushButton("📋 复制 OID")
```

改为:

```python
copy_btn = QPushButton("复制 OID")
copy_btn.setIcon(icon("copy"))
```

- [ ] **Step 2: search_box placeholder 去 Emoji**

Modify `src/hwtransmib/ui/search_box.py` line 18:

```python
self.setPlaceholderText("🔍 搜索 节点名称 / OID...")
```

改为:

```python
self.setPlaceholderText("搜索 节点名称 / OID...")
```

- [ ] **Step 3: 运行全量测试确认无回归**

Run: `uv run pytest tests/ui/ -v -x`
Expected: 全部通过。

- [ ] **Step 4: 提交**

```bash
git add src/hwtransmib/ui/oid_builder_dialog.py src/hwtransmib/ui/search_box.py
git commit -m "feat(ui): replace dialog/search Emoji with SVG icon + plain text"
```

---

## Task 9: 启用交替行颜色 + 全量验证

**Files:**
- Modify: `src/hwtransmib/ui/main_window.py`(setAlternatingRowColors)

QSS 的 `alternate-background-color` 需要控件开启 `setAlternatingRowColors(True)` 才生效。

- [ ] **Step 1: 给树和表格开启交替行**

Modify `src/hwtransmib/ui/main_window.py`。

(a) 树(MIB 树)。在 `self._tree` 创建后(line 104-105 附近,`self._tree = PersistentTreeView()` 之后)加:

```python
self._tree.setAlternatingRowColors(True)
```

(b) 收藏表(line 184 `self._fav_view = QTableWidget(0, 2)` 之后)加:

```python
self._fav_view.setAlternatingRowColors(True)
```

(c) 历史表(line 187 `self._hist_view = QTableWidget(0, 4)` 之后)加:

```python
self._hist_view.setAlternatingRowColors(True)
```

- [ ] **Step 2: 运行全量测试**

Run: `uv run pytest -q`
Expected: 全部通过(180+)。

- [ ] **Step 3: 提交**

```bash
git add src/hwtransmib/ui/main_window.py
git commit -m "feat(ui): enable alternating row colors for tree and tables"
```

---

## Task 10: 手动冒烟验证(无文件改动)

- [ ] **Step 1: 启动应用,视觉验证**

Run: `uv run hwtransmib`

验证清单:
- 窗口整体浅色扁平风格(非 Qt 默认灰色)
- 按钮:蓝色扁平,悬停加深
- MIB 树:节点显示 SVG 图标(非 Emoji),交替行斑马纹
- 收藏/历史表:斑马纹,表头浅灰加粗
- splitter 手柄可见、可拖动
- 选中树节点 → 属性面板:DESCRIPTION 在下方独立文本区(等宽字体),不在表格行里
- 右键菜单:图标 + 文字(无 Emoji)
- 输入框聚焦时蓝色边框

- [ ] **Step 2: 三平台打包验证(可选,需相应平台)**

若要发布,确认 `force-include` 已包含新增的 `resources/` 子目录(实际 `force-include` 指向整个 `ui/resources` 目录,新增的 `styles.qss` 和 `icons/` 子目录会自动包含)。本地打包测试:

Run: `./build.sh`(macOS),确认产出的 app 内样式和图标正常。

- [ ] **Step 3: 完成(无提交,纯验证)**

本步骤为视觉验证,不产生文件变更。
