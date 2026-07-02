# UI 第一梯队优化(扁平样式 + SVG 图标 + DESCRIPTION 文本区)— 设计规格

日期:2026-07-02
状态:已通过头脑风暴评审,待写实现计划

## 背景与目标

当前 UI 层**完全没有视觉定制**(0 处 `setStyleSheet`/`QPalette`),用户看到的是 Qt 默认
外观,三平台观感粗糙且不一致。同时存在两个具体的可读性/可靠性问题:

1. 节点类型和按钮用 **Emoji 当图标**(`mib_tree_model.py` 的 `_ICON` 映射 + 8 处按钮文字),
   Windows/Linux 上 Emoji 渲染参差(黑白方框、对齐不齐)。
2. **DESCRIPTION(常是多段长文本)塞在属性表格的一行单元格里**,靠 `resizeRowsToContents`
   撑高,又窄又高难读。

本特性(第一梯队优化)一次性解决这三个方向:全局扁平浅色 QSS 样式、自定义 SVG 图标、
DESCRIPTION 独立可滚动文本区。

## 需求确认(头脑风暴结论)

| 决策点 | 选择 |
|---|---|
| 视觉基调 | **现代扁平风(浅色)** —— 统一浅色配色 + 自定义 QSS |
| 图标方案 | **自定义 SVG 图标** —— 语义精确、跨平台一致、可随 QSS 着色、打包友好 |
| DESCRIPTION 展示 | **独立文本区** —— 从属性表格移出,可滚动 + 等宽字体 |
| 范围排期 | **三方向一次性做** —— 合为一个设计规格 |
| 实现架构 | **方案 A:集中式样式模块 + 图标加载器** —— styles.py / icons.py 各一个专注入口 |

## 方案选择

采用**方案 A:集中式样式模块 + 图标加载器**。

考虑过的替代方案:

- **方案 B(样式内联 + 图标就近加载)**:QSS 字符串混在 Python 代码里,几百行 CSS 风格
  文本塞进 .py,缩进/转义/编辑体验差;图标路径每个使用点重复解析、无法缓存。否决。
- **方案 C(QSS + qrc 资源系统)**:需 `pyside6-rcc` 编译 `.qrc` 为 `_rc.py`,引入构建步骤;
  项目当前 `force-include` + `importlib.resources` 已能工作,qrc 是重复造轮子且增加打包
  复杂度。否决。

选择方案 A 的理由:样式/图标各一个专注入口,符合项目"文件职责单一"的现有风格;QSS 作为
独立 `.qss` 文件编辑/调优体验远好于内联;复用现成 `_resource_dir` + `force-include`,
零打包机制改动;SVG 缓存性能好,图标入口统一便于后期扩展。

## 架构与新增文件

```
src/hwtransmib/ui/
├── styles.py              ← 新增:加载 QSS + apply_app_style(app)
├── icons.py               ← 新增:加载/缓存 SVG + icon(name) -> QIcon
├── resources/
│   ├── styles.qss         ← 新增:全局扁平浅色样式表
│   └── icons/             ← 新增目录:16 个 SVG 图标
│       ├── module.svg  subtree.svg  scalar.svg  table.svg  row.svg  column.svg
│       ├── import.svg  detail.svg  build.svg  copy.svg  copy-name.svg
│       ├── star.svg  star-off.svg  history.svg  close.svg
└── (现有 app.py / main_window.py / mib_tree_model.py / property_panel.py 改动)
```

**两个基础设施模块的接口**:

```python
# ui/styles.py
def apply_app_style(app: QApplication) -> None:
    """加载 resources/styles.qss 并应用到 app。文件缺失则跳过(不崩溃)。"""

# ui/icons.py
def icon(name: str) -> QIcon:
    """按名字加载 SVG 图标,带内存缓存。找不到返回空 QIcon。"""
```

**资源加载**:两个模块都复用现有的 `app._resource_dir("hwtransmib/ui/resources")`。
`force-include` 已配置打包(`pyproject.toml` 的
`"src/hwtransmib/ui/resources" = "hwtransmib/ui/resources"`),**零打包机制改动**。

**为什么 styles.py 和 icons.py 分开?** 样式(视觉表现)和图标(语义图形)是两类资源,
各自有独立的加载/缓存逻辑。QSS 是一次性加载全量文本;图标是按需逐个加载并缓存。混在一个
文件会让职责模糊。

## QSS 样式方案

**文件位置**:`resources/styles.qss`(随包打包,通过 `_resource_dir` 加载)

**配色 token(浅色扁平)**:

| 用途 | 颜色 | 说明 |
|---|---|---|
| 背景 | `#f8f9fa` | 主背景,柔和灰白 |
| 表面 | `#ffffff` | 控件/表格行底色 |
| 斑马纹行 | `#f4f5f7` | 表格交替行 |
| 主色(强调) | `#2563eb` | 按钮/选中/聚焦边框(蓝) |
| 主色悬停 | `#1d4ed8` | 按钮悬停加深 |
| 文字 | `#1f2937` | 主文字(近黑) |
| 次要文字 | `#6b7280` | 灰色辅助文字 |
| 边框 | `#d1d5db` | 控件边框/分隔线 |
| 错误 | `#dc2626` | 校验错误文字(对话框预览用) |

**覆盖的控件范围**:

1. **QPushButton** —— 扁平,主色背景白字,`padding: 6px 14px`,`border-radius: 4px`,悬停加深
2. **QLineEdit / QPlainTextEdit** —— 白底,`border: 1px solid #d1d5db`,`border-radius: 4px`,聚焦时 `border-color: #2563eb`
3. **QTreeView**(MIB 树)—— 交替行背景(`alternate-background-color`),选中项主色浅底(`#dbeafe`),`QTreeView::item` padding 加大
4. **QTableWidget**(收藏/历史/属性)—— 交替行斑马纹,表头加粗浅灰底(`#f3f4f6`),网格线用 `#e5e7eb`
5. **QHeaderView** —— 表头 padding,字体加粗
6. **QSplitter / QSplitter::handle** —— 拖动手柄可见化(`#d1d5db`,悬停 `#9ca3af`),便于发现可拖动
7. **QTabBar / QTabWidget** —— Tab 间距,选中 Tab 主色下边框
8. **QGroupBox("详情")** —— 标题加粗,边框淡化
9. **QStatusBar** —— 顶部分隔线

**应用方式**:在 `QTreeView`/`QTableWidget` 上调 `setAlternatingRowColors(True)`(QSS 的交替行
才生效),这是唯一需要在控件代码侧配合的改动,其余全靠 QSS。

**容错**:`styles.py` 加载 QSS 时,文件读不到就跳过——样式是锦上添花,不能阻断启动。

## SVG 图标方案

**文件位置**:`resources/icons/*.svg`(随包打包)

**所需图标清单(共 16 个)**,按用途分两组:

**树节点类型图标(6 个)** —— 替换 `mib_tree_model.py` 的 Emoji 映射:

| 图标名 | 替换的 Emoji | 语义 |
|---|---|---|
| `module` | 📦 | MIB 模块 |
| `subtree` | 📁 | 中间子树 |
| `scalar` | 🟢 | 标量(可构造) |
| `table` | 🔴 | 表对象 |
| `row` | 🔴 | 表行 |
| `column` | 🟢 | 表列(可构造) |

**工具栏/按钮/Tab/菜单图标(10 个)** —— 替换按钮和菜单文字里的 Emoji:

| 图标名 | 替换的 Emoji | 使用点 |
|---|---|---|
| `import` | 📂 | 导入 MIB 按钮 |
| `detail` | 📋 | 详情按钮 |
| `search` | 🔍 | 搜索框 placeholder(仅记录,实际不加内嵌图标) |
| `build` | 🔧 | 右键菜单"构造 OID" |
| `copy` | 📋 | 复制 OID 按钮 / 右键菜单"复制 OID" |
| `copy-name` | 📝 | 右键菜单"复制名称" |
| `star` | ★ | 收藏 Tab / 收藏菜单项 |
| `star-off` | ✕ | 取消收藏菜单项 |
| `history` | 🕑 | 历史 Tab |
| `close` | — | 关闭按钮(无现 Emoji) |

**图标技术规范**:
- **尺寸**:24×24 viewBox(在树/按钮里由 Qt 缩放显示,通常 16×16)
- **单色**:全部用固定深灰 `#4b5563`,**不内嵌彩色**——避免与状态色冲突,保持扁平风格一致
- **风格**:线性描边(stroke),2px 线宽,圆角线帽

**icons.py 缓存机制**:
```python
_cache: dict[str, QIcon] = {}

def icon(name: str) -> QIcon:
    if name not in _cache:
        path = _resolve_icon_path(name)   # resources/icons/{name}.svg
        _cache[name] = QIcon(path) if path else QIcon()
    return _cache[name]
```
路径解析失败返回空 `QIcon`(`QIcon()` 是 null icon,不报错),按钮/树照常工作只是没图标——
容错优先,跟 QSS 一致。

**树模型的关键改动**:
`mib_tree_model.py` 的 `_ICON` 字典从 `NodeType -> Emoji字符串` 改为 `NodeType -> 图标名`。
`data()` 方法增加对 `Qt.ItemDataRole.DecorationRole` 的处理,返回 `QIcon`:

```python
if role == Qt.ItemDataRole.DecorationRole and index.column() == 0:
    return icon(_ICON_NAME.get(node.node_type, ""))  # 返回 QIcon
if role == Qt.ItemDataRole.DisplayRole:
    if index.column() == 0:
        return node.name  # 不再拼 Emoji,纯名称
    return node.oid
```

**按钮文字改动**:去掉 Emoji 前缀,改用 `setIcon()`。例如:
```python
btn = QPushButton("导入 MIB")       # 去掉 📂
btn.setIcon(icon("import"))
```

**搜索框不加内嵌图标**:`SearchBox` 是 `QLineEdit`,placeholder 里用文字"搜索 节点名称 / OID..."
即可(`QLineEdit` 的 leading icon 需要用 `addAction`,稍复杂;placeholder 文字已足够清晰,
不在搜索框内嵌图标,YAGNI)。

## DESCRIPTION 独立文本区

**改动文件**:`property_panel.py`(重构布局)

**现状问题**:DESCRIPTION 塞在属性表格的一行单元格里(`property_panel.py:43`),靠
`resizeRowsToContents` 撑高,又窄又高难读。

**新布局**:PropertyPanel 从"单一表格"改为"**表格 + 文本区**"纵向布局:

```
┌─ 属性 — ifDescr ────────────────────┐
│ ┌属性────┬──────────────────────┐  │
│ │ 名称    │ ifDescr              │  │
│ │ 完整 OID│ 1.3.6.1.2.1.2.2.1.2  │  │  ← 表格(去掉 DESCRIPTION 行)
│ │ 类型    │ column               │  │     高度自适应,不再被长文本撑高
│ │ SYNTAX  │ DisplayString        │  │
│ │ ...     │ ...                  │  │
│ └────────┴──────────────────────┘  │
│ 描述                                 │  ← 分隔标签
│ ┌─────────────────────────────────┐ │
│ │ A textual string containing      │ │  ← QPlainTextEdit(只读)
│ │ information about the interface. │ │     等宽字体 / 可滚动
│ │ An interface consists of ...     │ │     占剩余空间(stretch=1)
│ │                                  │ │
│ └─────────────────────────────────┘ │
└─────────────────────────────────────┘
```

**具体改动**:

1. **从表格行中移除 DESCRIPTION**:`show_node()` 的 `rows` 列表不再包含
   `("DESCRIPTION", ...)`,改为单独存到 `self._desc`。

2. **新增可滚动文本区**:
   ```python
   self._desc_view = QPlainTextEdit()
   self._desc_view.setReadOnly(True)
   ```

3. **等宽字体**:文本区用等宽字体(MIB 描述常含对齐的文本/缩进,等宽更易读)。通过 QSS 设
   `QPlainTextEdit { font-family: "Menlo", "Consolas", monospace; }`(跨平台 fallback 链)。
   注意:这与 §2 的 `QLineEdit/QPlainTextEdit` 边框样式不冲突——边框(`border`/`border-radius`)
   与字体(`font-family`)是 QSS 的两个独立属性,在同一选择器 `QPlainTextEdit` 内合并声明即可,
   不会互相覆盖。

4. **布局比例**:表格 `stretch=0`(高度按内容自适应),文本区 `stretch=1`(占剩余空间)。
   分隔用一个小标签 `QLabel("描述")`。

5. **空 DESCRIPTION 处理**:节点无 description 时文本区留空。MIB 里绝大多数节点都有描述,
   标量/列对象尤其完整,不专门做占位(YAGNI)。

**索引构成信息保留在表格里**:`show_node()` 里的"索引列 N"行仍在表格中展示(它们是结构化
键值,适合表格),只有长文本的 DESCRIPTION 移出。

## 错误处理

- `styles.qss` 加载失败 → 跳过样式,应用以 Qt 默认外观启动(不崩溃)
- SVG 图标文件缺失 → 返回空 `QIcon`,控件无图标但功能正常
- DESCRIPTION 为空 → 文本区留空

所有视觉资源都是辅助性的,任何缺失都不能阻断应用启动或核心功能。

## 测试策略

UI 视觉效果难以用单元测试断言"好看",因此测试聚焦在**可验证的结构性属性**:

- **styles.py**:`apply_app_style` 加载成功时不抛异常;QSS 文件缺失时静默跳过
- **icons.py**:`icon()` 返回 `QIcon`;缓存命中(二次调用同一对象);缺失图标返回空 QIcon
- **mib_tree_model.py**:`data(DecorationRole)` 返回 QIcon(而非 None);`data(DisplayRole)` 返回纯名称(不含 Emoji 字符)
- **property_panel.py**:DESCRIPTION 不再出现在表格行中;文本区包含 description 内容;空 description 时文本区为空

现有 UI 测试(snapshot/状态测试)需确认不被图标/样式改动破坏——它们检查的是状态逻辑,
不检查像素,应不受影响。

## 不做的事(YAGNI)

- 不做深色模式(本次只做浅色单主题)
- 不在搜索框内嵌 leading icon(`QLineEdit.addAction` 稍复杂,placeholder 已够清晰)
- 不引入图标字体库(qtawesome/FontAwesome,增加运行时依赖)
- 不用 qrc 资源系统(项目已有 force-include 机制)
- 不做空的 DESCRIPTION 占位提示文字
- 不做第二/三梯队内容(复制流程优化、键盘快捷键、空状态引导等)
