# UI 第二梯队优化(复制反馈 + 错误样式 + 搜索维度 + 表格交互)— 设计规格

日期:2026-07-02
状态:已通过头脑风暴评审,待写实现计划

## 背景与目标

第一梯队(扁平样式 + SVG 图标 + DESCRIPTION 文本区)完成后,UI 观感和可读性已改善,
但仍有四个易用性交互缺口:

1. **复制流程打断**(`oid_builder_dialog.py:166-174`):OID 构造对话框复制后弹
   `QMessageBox.information`,用户每次都要点确定关闭,高频操作被打断。
2. **错误无视觉区分**(`_refresh` line 153-164):错误(`⚠ ...`)和正常 OID 用同一
   `QTextEdit` 同样样式显示,无法一眼区分。
3. **搜索结果缺匹配提示**(`main_window.py:97-100`):列表项只显示名称+OID,用户不知道
   为何命中(是名称匹配、OID 匹配还是描述匹配)。`search()` 当前只返回 `list[MibNode]`,
   不带维度信息。
4. **表格零行级交互**(`_fav_view`/`_hist_view`):收藏/历史表无双击、无右键菜单。收藏项
   无法直接删除,历史项无法直接复制,用户得绕回主树操作。

本特性(第二梯队)一次性解决这四个方向。

## 需求确认(头脑风暴结论)

| 决策点 | 选择 |
|---|---|
| 范围排期 | **四方向一次性做** |
| #4 复制反馈 | **按钮文字闪烁** —— 去弹窗,按钮临时变"✓ 已复制"2 秒恢复(模态对话框无状态栏,反馈由按钮承担) |
| #5 错误样式 | **错误文本红色区分** —— 用 `#dc2626`(QSS dynamic property) |
| #6 搜索提示 | **显示匹配维度标签** —— 名称/OID/描述命中标注 |
| #7 收藏表交互 | 双击跳转节点 + 右键菜单(复制 OID / 取消收藏) |
| #7 历史表交互 | 双击复制 OID + 右键菜单(复制 OID / 跳转节点 / 删除单项) |
| 搜索维度数据来源 | **方案 A:扩展 search 返回维度信息** —— kernel 计算,UI 展示 |

## 方案选择

**#6 搜索维度**采用**方案 A:扩展 search 返回维度信息**。

考虑过的替代方案:

- **方案 B(UI 层重新计算维度)**:`search()` 不变,UI 拿到节点后自己判断 `query in node.name`。
  否决——重复计算;搜索逻辑分散到 UI 层,违反四层职责。
- **方案 C(只显示命中数量)**:列表项后加"(3 处匹配)"。否决——用户还是不知道命中在哪,
  价值低。

选择方案 A 的理由:匹配维度本质是搜索结果的一部分数据,应由 kernel 计算一次;UI 只展示。
改动局限在 `search_index.py` + `search_service.py` + 一个调用点,可控。

其余三个方向(#4/#5/#7)实现路径直接,复用现有控件和信号,无架构分歧。

## 架构与改动文件

四个方向都是 UI 层改动为主,只有 #6 涉及 kernel 层轻量扩展。沿用四层架构。

| 方向 | 文件 | 改动 |
|---|---|---|
| #4 复制反馈 | `oid_builder_dialog.py` | 去弹窗,按钮文字闪烁 + QTimer 恢复 |
| #5 错误样式 | `oid_builder_dialog.py`、`resources/styles.qss` | 预览区错误文本红色(`.error` dynamic property) |
| #6 搜索维度 | `search_index.py`、`search_service.py`、`main_window.py` | search 返回维度标签,列表项显示 |
| #7 表格交互 | `main_window.py`、`persistence/user_data.py` | 收藏/历史表双击 + 右键菜单;新增删除历史单项 |

**新增的 kernel 数据结构**(仅 #6):

```python
# search_index.py
@dataclass
class SearchResult:
    node: MibNode
    matched: list[str]  # 命中的维度名:["name", "oid", "description"] 的子集
```

`search()` 返回类型从 `list[MibNode]` 改为 `list[SearchResult]`。SearchService 透传。UI 据此
显示标签。

**为什么 SearchResult 用 `matched: list[str]` 而非三个 bool?** 一个节点可能同时命中多个维度
(如查询词同时出现在名称和描述里)。`list[str]` 自然表达"命中了哪些",顺序固定
(name→oid→description),UI 遍历渲染标签即可。比三个 bool 更简洁,且扩展新维度时只改 list
内容。

## #4 复制反馈(按钮闪烁)

**改动文件**:`oid_builder_dialog.py`

**现状**(`_copy()` line 166-174):复制后 `QMessageBox.information(self, "已复制", oid)`。

**新行为**:
1. 复制成功后**不弹窗**
2. 复制按钮文字临时变为"✓ 已复制",2 秒后用 `QTimer.singleShot` 恢复原文字
3. 闪烁期间按钮禁用(`setEnabled(False)`),防止重复点击产生重复历史记录
4. 校验失败时仍用 `QMessageBox.warning`(阻断性错误,弹窗合理)

**实现要点**:
- `_copy_btn` 从局部变量改为实例属性(`self._copy_btn`),供 `_copy` 和恢复函数访问
- `QTimer.singleShot(2000, self._restore_copy_btn)`:一次性定时器恢复文字 + 启用
- `_restore_copy_btn` 辅助方法:恢复文字 + 启用,逻辑集中

**状态栏不参与**:`OidBuilderDialog` 是模态对话框,自己没有状态栏(状态栏在 MainWindow,
模态打开时被遮挡)。复制成功的视觉反馈完全由按钮闪烁承担。这是基于现状的正确判断。

## #5 错误样式(预览区错误红色)

**改动文件**:`oid_builder_dialog.py`、`resources/styles.qss`

**现状**(`_refresh()` line 153-164):错误和正常 OID 同一 `QTextEdit` 同样样式。

**新行为**:
- 正常 OID:默认样式(黑字白底)
- 错误:文本红色 `#dc2626`(QSS 里已定义的错误色 token)

**实现方式 —— 用 dynamic property 切换样式**:

Qt 的 QSS 支持 `[property="value"]` 属性选择器。给 `_preview` 设自定义属性 `error`,QSS 据此
切换颜色。

`styles.qss` 追加:
```css
QTextEdit[error="true"] { color: #dc2626; }
```

`_refresh()` 在设置文本时同步设属性:
```python
if errors:
    self._preview.setPlainText("⚠ " + "; ".join(errors))
    self._preview.setProperty("error", True)
else:
    try:
        oid = self._service.build(self._node, values)
        self._preview.setPlainText(oid)
        self._preview.setProperty("error", False)
    except OidBuildError as exc:
        self._preview.setPlainText("⚠ " + str(exc))
        self._preview.setProperty("error", True)
# 属性变化后需通知 QSS 重新求值
self._preview.style().unpolish(self._preview)
self._preview.style().polish(self._preview)
```

**关键设计决定**:
1. **用 dynamic property 而非 `setStyleSheet`**:直接在控件上 `setStyleSheet("color: red")`
   会覆盖全局 QSS 且难清理。dynamic property + QSS 选择器是 Qt 推荐的状态化样式做法,样式
   集中在 QSS 文件,代码只管状态。
2. **`unpolish/polish` 必需**:动态属性变化后 Qt 不会自动重新应用 QSS,必须手动触发。
3. **错误文案保留 `⚠` 前缀**:红色文本 + 警告符号双重提示。
4. **`try/except` 内也设 error 属性**:`build()` 即使绕过 validate 也可能抛 `OidBuildError`
   (如溢出整数),这种情况同样标红。

## #6 搜索结果维度标签

**改动文件**:`search_index.py`、`search_service.py`、`main_window.py`

**现状**:`search()` 返回 `list[MibNode]`,列表项只显示名称+OID。

**新行为**:列表项末尾显示命中维度标签,如 `ifDescr (1.3.6.1.2.1.2.2.1.2) [名称]` 或多维度
`sysDescr (1.3.6.1.2.1.1.1) [名称 描述]`。

### kernel 层改动(`search_index.py`)

新增 `SearchResult` dataclass + 改造 `search()`:

```python
@dataclass
class SearchResult:
    node: MibNode
    matched: list[str]  # 命中维度:["name", "oid", "description"] 的子集,按此顺序


def search(self, query: str, limit: int = 100) -> list[SearchResult]:
    q = query.strip().lower()
    if not q:
        return []
    raw_query = query.strip()
    exact: list[SearchResult] = []
    partial: list[SearchResult] = []
    for node in self._nodes:
        if node.oid == raw_query:
            exact.append(SearchResult(node, ["oid"]))  # 精确 OID 命中
            continue
        matched = []
        if q in node.name.lower():
            matched.append("name")
        if q in node.oid.lower():
            matched.append("oid")
        if q in (node.description or "").lower():
            matched.append("description")
        if matched:
            partial.append(SearchResult(node, matched))
        if len(exact) + len(partial) >= limit:
            break
    seen = {r.node.oid for r in exact}
    return exact + [r for r in partial if r.node.oid not in seen]
```

**关键点**:维度判断从原来的"三合一布尔 or"拆为独立累加,既判断是否命中(列表非空),又记录
命中了哪些维度。`matched` 顺序固定(name→oid→description),UI 渲染稳定。

### service 层改动(`search_service.py`)

`SearchService.search()` 透传 `list[SearchResult]`,签名同步更新。它只是 kernel 的薄封装,
不改逻辑。

### UI 层改动(`main_window.py`)

`_on_search` 构建 `QListWidgetItem` 时附加维度标签。维度名映射为中文显示:

```python
_DIM_LABEL = {"name": "名称", "oid": "OID", "description": "描述"}
```

列表项文字:`f"{node.name} ({node.oid}) [{' '.join(_DIM_LABEL[d] for d in matched)}]"`

`_last_search_results` 当前存 `list[MibNode]`(用于点击跳转)。改为从 `SearchResult.node`
取节点,跳转逻辑不变。

## #7 表格行交互

**改动文件**:`main_window.py`、`persistence/user_data.py`

**现状**:收藏/历史表零行级交互——无双击、无右键菜单。

### 收藏表交互

| 操作 | 行为 |
|---|---|
| 双击行 | 在树中定位展开选中该节点(复用 `_select_node`) |
| 右键菜单 | "复制 OID" + "取消收藏" |

**实现**:
```python
self._fav_view.cellDoubleClicked.connect(self._on_fav_double_click)
self._fav_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
self._fav_view.customContextMenuRequested.connect(self._on_fav_context_menu)
```

- `_on_fav_double_click(row, _)`:取 `self._fav_view.item(row, 1).text()`(OID 列)→
  `self._model.index_from_oid(oid)` → `_select_node`
- `_on_fav_context_menu(pos)`:`QMenu` 含"复制 OID"(复用 `_copy_text`)+"取消收藏"
  (`_ud.remove_favorite` + `_refresh_favorites`)

### 历史表交互

| 操作 | 行为 |
|---|---|
| 双击行 | 复制该项 OID 到剪贴板 |
| 右键菜单 | "复制 OID" + "跳转节点" + "删除该项" |

**实现**:
```python
self._hist_view.cellDoubleClicked.connect(self._on_hist_double_click)
self._hist_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
self._hist_view.customContextMenuRequested.connect(self._on_hist_context_menu)
```

- `_on_hist_double_click(row, _)`:取 `self._hist_view.item(row, 1).text()`(OID 列)→
  `_copy_text` + 状态栏提示
- `_on_hist_context_menu(pos)`:三项菜单
  - "复制 OID":`_copy_text`
  - "跳转节点":从历史项的 name/OID 定位树节点 → `_select_node`(若树中找不到该节点——比如
    MIB 未导入——菜单项禁用)
  - "删除该项":`_ud.remove_history_entry(oid)` + `_refresh_history`

### UserData 新增删除历史单项

**现状**:`UserData` 有 `add_history_entry` 但没有删除单条历史的方法。

新增方法:
```python
def remove_history_entry(self, oid: str) -> None:
    """删除指定 oid 的历史项。"""
```

**为什么仅用 oid?** 历史 LRU 按 oid 去重(`add_history_entry` line 70-75),同一 oid 只保留
最新一条,所以 oid 能唯一定位。符合现状,无需 timestamp 之类的额外键。

### 菜单图标复用

右键菜单复用已有 SVG 图标:`copy`(复制)、`star-off`(取消收藏/删除)。树节点的右键菜单
(第一梯队已实现)是参照样板。

## 错误处理

- 复制校验失败 → 弹窗(`QMessageBox.warning`,阻断性)
- 搜索空查询 → 返回空列表(现有行为不变)
- 收藏/历史双击空行 → `cellDoubleClicked` 不触发(行号无效时 Qt 不发信号)
- 表格右键在空区域 → `itemAt(pos)` 返回 None,菜单不弹出
- 历史跳转节点找不到 → 菜单项禁用,不报错

## 测试策略

- **#4**:`_copy` 成功后按钮文字变"✓ 已复制"、2 秒后恢复(可用 QTimer 验证或直接调
  `_restore_copy_btn`);校验失败仍弹 warning
- **#5**:`_refresh` 错误时 `_preview.property("error")` 为 True,正常时为 False
- **#6**:`SearchIndex.search` 返回 `SearchResult`,`matched` 维度正确(name/oid/desc 命中);
  UI 列表项文字含维度标签
- **#7**:`UserData.remove_history_entry` 删除指定项;收藏/历史双击和右键菜单连接(可用
  `qtbot` 触发信号验证回调)

## 不做的事(YAGNI)

- 不做搜索结果查询词高亮(需自定义 delegate,实现复杂,价值低于维度标签)
- 不做历史按 oid+timestamp 双键删除(当前 LRU 去重保证 oid 唯一)
- 不做收藏/历史的拖拽重排
- 不做复制成功的 toast 浮层(按钮闪烁已足够)
- 不做错误样式的背景色变化(文本红色已足够区分)
- 不给模态对话框加状态栏(被遮挡,无意义)
