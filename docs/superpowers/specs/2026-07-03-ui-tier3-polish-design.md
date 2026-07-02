# UI 第三梯队优化(深色模式 + 快捷键 + 节点图例 + 空状态引导)— 设计规格

日期:2026-07-03
状态:已通过头脑风暴评审,待写实现计划

## 背景与目标

第一梯队(扁平样式 + SVG 图标 + DESCRIPTION 文本区)和第二梯队(复制反馈 + 错误样式 +
搜索维度 + 表格交互)完成后,UI 观感、可读性、交互都已显著改善。第三梯队解决剩余四个
"锦上添花"方向的缺口:

1. **键盘快捷键**:全靠鼠标点按钮,无任何快捷键(0 处 QShortcut)。
2. **深色模式**:只有第一梯队的单一浅色 QSS,无切换机制、无深色配色。系统切深色时观感
   可能错乱。
3. **节点图例**:树里用了 6 种 SVG 图标(模块/子树/标量/表/行/列),但没说明各代表什么,
   新用户不知道图标含义。
4. **空状态引导**:未导入 MIB 时树区空白,仅在状态栏写"就绪 — 点击「导入 MIB」开始",
   树本身无引导。

本特性(第三梯队)一次性解决这四个方向。

## 需求确认(头脑风暴结论)

| 决策点 | 选择 |
|---|---|
| 范围排期 | **四方向一次性做**(含深色模式) |
| 深色切换方式 | **跟随系统主题**(QStyleHints.colorScheme,macOS/Windows 自动,Linux 回退浅色) |
| 快捷键范围 | 导入(Ctrl/Cmd+O)、搜索(Ctrl/Cmd+F)、详情(Ctrl+D) |
| 节点图例 | **树顶部标签栏**(始终可见,6 种图标+文字) |
| 空状态引导 | **居中引导卡片+按钮**(QStackedWidget 切换) |
| 深色 QSS 组织 | **方案 A:QSS 变量化 + 双主题文件**(配色与样式分离) |

## 方案选择

**深色模式**采用**方案 A:QSS 变量化 + 双主题文件**。

考虑过的替代方案:

- **方案 B(两个完整 QSS 文件)**:styles-light.qss + styles-dark.qss 各含完整控件规则。
  否决——两份 QSS 控件规则重复,改一处样式要同步两份,DRY 违反严重,长期维护负担。
- **方案 C(QSS + 运行时 QPalette 覆盖)**:用 QPalette 在运行时调色,QSS 只写结构。
  否决——QPalette 和 QSS 混用容易冲突(QSS 优先级高于 Palette,部分属性 Palette 不生效),
  调试困难,Qt 官方不推荐混用。

选择方案 A 的理由:QSS 控件规则只维护一份,配色独立——这是处理多主题的正确做法;变量
替换逻辑简单(str.replace);现有 styles.py 已是样式集中入口,顺势扩展不推翻既有架构。

## 架构与改动文件

四个方向,沿用四层架构。深色模式是核心改动,涉及 QSS 重组。

| 方向 | 文件 | 改动 |
|---|---|---|
| 深色模式 | `styles.py`、`resources/styles.qss`(重组)、新增 `theme-light.json`/`theme-dark.json` | 变量化 QSS + 双主题配色 + 系统主题监听 |
| 快捷键 | `main_window.py` | QShortcut × 3 |
| 节点图例 | `main_window.py`、`styles.qss` | 树顶部标签栏(需 QSS objectName 定位) |
| 空状态 | `main_window.py` | QStackedWidget 居中引导卡片+按钮 |
| 监听装配 | `app.py` | 连接 colorSchemeChanged 信号 |

**深色模式的资源重组**:

```
resources/
├── styles.qss          ← 改造:硬编码颜色 → @变量 占位符
├── theme-light.json    ← 新增:浅色配色 token
└── theme-dark.json     ← 新增:深色配色 token
```

**`styles.py` 扩展接口**:

```python
def apply_app_style(app: QApplication) -> None:
    """读系统当前主题,应用对应配色的 QSS。"""

def _resolve_qss() -> str:
    """读 QSS 模板 + 当前主题配色 → 变量替换 → 返回完整 QSS 字符串。"""
```

系统主题变化时,`QStyleHints.colorSchemeChanged` 信号触发重新应用。`app.py` 在启动时连接
这个信号。

## 深色模式实现

### QSS 变量化(`styles.qss` 改造)

把现有 `styles.qss` 里所有硬编码颜色改成 `@变量名` 占位符。

**完整变量清单**(覆盖现有 QSS 全部用色,精确对应):

| 变量 | 浅色值 | 深色值 | 用途(QSS 中的出现处) |
|---|---|---|---|
| `@bg` | `#f8f9fa` | `#1e1e2e` | QWidget 背景、QStatusBar 背景 |
| `@surface` | `#ffffff` | `#2a2a3e` | 控件底色(按钮文字、输入框、树、表、QListWidget、QMenu、Tab 选中) |
| `@zebra` | `#f4f5f7` | `#252535` | 树/表交替行 |
| `@primary` | `#2563eb` | `#7aa2f7` | 按钮背景、输入框聚焦边框、Tab 选中下边框 |
| `@primary-hover` | `#1d4ed8` | `#6b91f0` | 按钮悬停 |
| `@primary-pressed` | `#1e40af` | `#5a7de0` | 按钮按下 |
| `@text` | `#1f2937` | `#cdd6f4` | 主文字(QWidget、选中项文字) |
| `@border` | `#d1d5db` | `#45475a` | 控件边框(输入框、树、表、splitter、tab pane、tab、QListWidget、QMenu、statusbar 分隔) |
| `@gridline` | `#e5e7eb` | `#313244` | 表头 border、QGroupBox border、表格 gridline |
| `@header-bg` | `#f3f4f6` | `#313244` | 表头底色、Tab 未选中底色 |
| `@selected` | `#dbeafe` | `#3b4252` | 选中项底色(树、表、QListWidget、QMenu) |
| `@muted-fill` | `#9ca3af` | `#585b70` | 禁用按钮、splitter 悬停 |
| `@error` | `#dc2626` | `#f38ba8` | 错误文字(QTextEdit[error]) |
| `@splitter-hover` | `#9ca3af` | `#585b70` | splitter 悬停(注:与 @muted-fill 同值,合并为同一变量) |

注:`@muted-fill` 和 `@splitter-hover` 浅色/深色值相同(`#9ca3af`/`#585b70`),合并为一个
变量 `@muted-fill`,splitter:hover 复用它。最终变量数 13 个。

深色配色参考 Catppuccin Mocha(成熟的深色配色方案,对比度达标)。

### 配色文件(`theme-light.json` / `theme-dark.json`)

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

`theme-dark.json` 结构相同,值为深色列。

**为什么用 JSON 而非 Python 字典?** 配色是数据,JSON 让非程序员(设计师)也能编辑调色,
且与 QSS(也是外部文件)同属 resources 目录,管理统一。

### `styles.py` 变量替换逻辑

```python
def _resolve_qss() -> str:
    """读 QSS 模板 + 当前主题配色 → 变量替换 → 返回完整 QSS。"""
    qss = _read_qss_template()      # resources/styles.qss
    if qss is None:
        return ""
    theme = _read_theme(_is_dark())  # resources/theme-{light|dark}.json
    if theme is None:
        theme = _read_theme(False)   # 配色缺失回退浅色
    # 简单字符串替换:@var → 值
    for key, value in theme.items():
        qss = qss.replace(f"@{key}", value)
    return qss

def _is_dark() -> bool:
    """检测系统当前是否深色主题。"""
    from PySide6.QtGui import QGuiApplication
    hints = QGuiApplication.styleHints()
    return hints.colorScheme() == hints.ColorScheme.Dark
```

**关键点**:
- `@var` 替换用简单 `str.replace`,无需模板引擎
- 替换顺序无依赖(变量名不互相包含;为防子串误替换,变量名用足够独特的命名,且替换遍历
  theme 字典而非 QSS 内扫描)
- 配色文件缺失/损坏/解析失败 → 回退浅色(容错优先,跟现有 styles.py 一致)

### 系统主题监听(`app.py`)

```python
def main() -> int:
    app = QApplication(sys.argv)
    apply_app_style(app)
    # 监听系统主题变化,实时切换
    app.styleHints().colorSchemeChanged.connect(lambda _: apply_app_style(app))
    ...
```

系统切换深浅模式时,`colorSchemeChanged` 信号触发 `apply_app_style` 重新应用 QSS。
`apply_app_style` 内部调 `_resolve_qss()` 重算配色。

**Linux 兼容**:`colorScheme()` 在某些 Linux 桌面返回 Unknown → `_is_dark()` 返回 False →
用浅色。不会崩溃,只是不自动切深色(符合"跟随系统"语义——系统没明确告知就用浅色)。

## 快捷键

**改动文件**:`main_window.py`

**三个快捷键**:

| 快捷键 | 操作 | 对应逻辑 |
|---|---|---|
| `Ctrl+O`(macOS `Cmd+O`) | 导入 MIB | `_on_import` |
| `Ctrl+F`(macOS `Cmd+F`) | 聚焦搜索框 | `self._search.setFocus()` |
| `Ctrl+D` | 切换详情区显隐 | 切换 `_detail_btn` checked |

**实现**:用 `QShortcut` + `QKeySequence`。Qt 的 `QKeySequence.StandardKey` 自动处理平台
差异(`Open`/`Find` 在 macOS 上是 Cmd,Windows/Linux 上是 Ctrl):

```python
from PySide6.QtGui import QKeySequence, QShortcut

QShortcut(QKeySequence.StandardKey.Open, self, self._on_import)
QShortcut(QKeySequence.StandardKey.Find, self, self._search.setFocus)
QShortcut(QKeySequence("Ctrl+D"), self, self._toggle_detail_shortcut)
```

**关键设计决定**:
1. **`StandardKey.Open`/`Find` 用标准键**:Qt 自动映射到平台习惯(Cmd/Ctrl)。
2. **`Ctrl+D` 用字面量**:无对应 StandardKey。`"Ctrl+"` 在所有平台都是物理 Ctrl 键(包括 macOS),
   避开 macOS 的 `Cmd+D` 系统保留,平台一致。
3. **详情切换用 wrapper 方法**:`_detail_btn` 是 checkable 按钮,快捷键通过
   `setChecked(not isChecked())` 触发其 `toggled` 信号(现有 `_toggle_detail` 由 toggled 驱动),
   保持逻辑统一:

```python
def _toggle_detail_shortcut(self) -> None:
    """快捷键切换详情区(通过按钮 toggled 信号,复用现有逻辑)。"""
    self._detail_btn.setChecked(not self._detail_btn.isChecked())
```

4. **`QShortcut` 父对象传 `self`**(MainWindow),生命周期跟随窗口。

## 节点图例

**改动文件**:`main_window.py`、`styles.qss`

**现状**:树里 6 种 SVG 图标无说明。

**新行为**:MIB 树上方加一行小标签栏,显示 6 种图标+文字,始终可见。

**布局位置**(在搜索结果列表之前、树之前):

```
┌─ 工具栏 [导入] [搜索框] [详情] ─────────────┐
├─ 图例栏 [模块] [子树] [标量] [表] [行] [列] ─┤  ← 新增
├─ 搜索结果列表(隐藏) ────────────────────────┤
├─ MIB 树 ──────────────────────────────────────┤
└──────────────────────────────────────────────┘
```

**实现**:每个图例项 = 一个 `[icon QLabel(setPixmap)] + [text QLabel(setText)]`,6 项水平
排列在一个 `QWidget` 容器(QHBoxLayout)里。`QLabel` 不能同时显示 pixmap 和 text,故拆两个。

**图例内容**(`_LEGEND_ITEMS`):
```python
_LEGEND_ITEMS = [
    ("module", "模块"), ("subtree", "子树"), ("scalar", "标量"),
    ("table", "表"), ("row", "行"), ("column", "列"),
]
```

**样式**:图例栏给 objectName `legend-bar`,QSS 精确定位(用 `@header-bg` 底色、`@gridline`
下边框);图标 14×14,文字跟随全局字号,项间距 8px。

QSS 追加:
```css
#legend-bar { background-color: @header-bg; border-bottom: 1px solid @gridline; }
```

## 空状态引导

**改动文件**:`main_window.py`

**现状**:未导入 MIB 时树区空白,仅状态栏提示。

**新行为**:树区改为 `QStackedWidget`,未导入时显示居中引导卡片(大图标 + 按钮 + 提示),
导入后切换到树。

**实现 —— 用 `QStackedWidget`**:

MIB 树区从"单个 `PersistentTreeView`"改为 `QStackedWidget`,两个页面:
- **page 0**:空状态引导卡片
- **page 1**:MIB 树(`PersistentTreeView`)

```python
self._tree_stack = QStackedWidget()
self._empty_state = self._build_empty_state()
self._tree = PersistentTreeView()
self._tree_stack.addWidget(self._empty_state)   # index 0
self._tree_stack.addWidget(self._tree)          # index 1
self._tree_stack.setCurrentIndex(0)             # 默认空状态
```

**切换时机**:
- 导入成功(MIB 加载、model 设置后)→ `setCurrentIndex(1)`
- 启动时 `_auto_reload_imports` 成功 → 切到 `1`;无历史记录 → 保持 `0`

**引导卡片**(`_build_empty_state`):

```python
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
```

**关键设计决定**:
1. **用 `QStackedWidget` 而非 overlay/遮罩**:StackedWidget 是 Qt 标准多页切换,布局确定性
   好,不依赖绝对定位。Overlay 需 paintEvent 或手动 z-order,复杂易错。
2. **大按钮连 `_on_import`**:与工具栏按钮、`Ctrl+O` 快捷键三路指向同一逻辑,DRY。
3. **提示文字含快捷键**:文字里两个平台写法都列(`Ctrl/Cmd+O`),不动态判断平台。
4. **图标 48×48**:比树里的 16×16 大,作为视觉焦点。
5. **`self._tree` 引用不变**:`self._tree` 仍指向 `PersistentTreeView`(放进 stack page 1),
   现有所有 `self._tree.xxx()` 调用不受影响——保证不破坏第一/二梯队的树逻辑。这是关键。

## 错误处理

- 配色文件缺失/损坏 → 回退浅色(深色模式容错)
- `styles.qss` 缺失 → 空样式(现有行为,不崩溃)
- `colorScheme()` 返回 Unknown(Linux) → 浅色
- 空状态按钮点击在导入失败时 → 现有 `_on_import` 的 warning 弹窗处理,stack 不切换

## 测试策略

- **深色模式**:`_is_dark()` 返回 bool;`_resolve_qss()` 替换所有 @变量(无残留 @);
  配色文件缺失回退浅色
- **快捷键**:`QShortcut` 存在(可通过查找子对象验证);`_toggle_detail_shortcut` 切换按钮状态
- **节点图例**:图例栏 widget 存在,含 6 个图例项
- **空状态**:未导入时 stack 显示 page 0;导入后切到 page 1;`self._tree` 仍可用

## 不做的事(YAGNI)

- 不做手动主题切换按钮/快捷键(跟随系统,无需手动覆盖)
- 不做用户偏好持久化深浅(完全跟随系统)
- 不做 QPalette 调色板覆盖(用 QSS 变量化)
- 不给快捷键做可配置/自定义
- 不做节点 tooltip(用图例栏代替)
- 不做空状态的拖放导入(点击按钮 + 快捷键已够)
- 不做 Linux 深色模式强制(系统不支持就浅色)
