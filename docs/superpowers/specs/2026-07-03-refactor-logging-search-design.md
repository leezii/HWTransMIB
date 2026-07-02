# 第一档优化(main_window 拆分 + kernel 日志 + 搜索无结果反馈)— 设计规格

日期:2026-07-03
状态:已通过头脑风暴评审,待写实现计划

## 背景与目标

三个梯队的 UI 优化完成后,APP 分析发现第一档三项可优化项:

1. **`main_window.py` 已成"上帝文件"**(706 行 / 39 个方法):三个梯队持续往里加东西
   (图例、空状态、快捷键、表格交互全挤在这),是最大的单一技术债。
2. **kernel 层 8 处宽泛 `except Exception` 静默吞异常**:出错就吞掉,无日志,调试无从得知
   发生了什么(tree_builder 4 处、oid_builder 1 处、resources 1 处、json_store 1 处、
   main_window 1 处)。
3. **搜索无结果时无反馈**:`_search_results` 列表直接隐藏,用户看不到任何反馈,可能以为
   搜索没生效。

本特性一次性解决这三项。

## 需求确认(头脑风暴结论)

| 决策点 | 选择 |
|---|---|
| 范围 | **只做第一档三项**(拆分 + 日志 + 搜索反馈),其余不考虑 |
| #1 拆分粒度 | **中粒度(抽 2 块)**:详情表格交互 + 布局持久化 |
| #1 拆分方式 | **方案 A:无状态工具函数 + MainWindow 调用**(非 widget 子类、非 mixin) |

## 方案选择

**#1 拆分**采用**方案 A:无状态工具函数 + MainWindow 调用**。

考虑过的替代方案:

- **方案 B(QWidget 子类)**:把收藏/历史表做成 FavoritesPanel(QTableWidget)。否决——这两个
  表大量依赖 MainWindow 状态(_model/_ud/_select_node),做成独立 widget 要么传 MainWindow
  进去(紧耦合),要么信号回传(信号爆炸)。它们不是真正独立的控件,硬抽成类反而别扭。
- **方案 C(Mixin 多继承)**:`MainWindow(LayoutPersistenceMixin, DetailPanelsMixin, QMainWindow)`。
  否决——Mixin 状态共享隐式(访问 self.xxx),调试困难,违反"显式优于隐式"。

选择方案 A 的理由:抽出的逻辑本质是"对控件的操作"而非"独立的控件实体",无状态函数最贴合;
MainWindow 保持唯一状态中心,依赖关系显式(函数参数);可独立测试(传 mock 控件/回调);
不引入继承复杂度。

## 三项总览与改动文件

| 项 | 改动 | 文件 |
|---|---|---|
| #1 拆分 main_window | 抽出 2 个无状态协助模块 | 新增 `layout_persistence.py`、`detail_panels.py`;改 `main_window.py` |
| #2 kernel 日志 | 引入轻量 logging,6 处静默 except 补日志 | 改 `tree_builder.py`、`resources.py`、`main_window.py` |
| #3 搜索无结果反馈 | 无结果时显示提示而非隐藏 | 改 `main_window.py` |

**拆分后的文件结构**:
```
ui/
├── main_window.py        ← 窗口骨架 + 导入 + 树交互 + 搜索(降至 ~450 行)
├── layout_persistence.py ← 新增:列宽/splitter 持久化(无状态函数)
└── detail_panels.py      ← 新增:收藏/历史表交互(无状态函数 + 回调)
```

**关键原则**:抽出的两个模块**无状态**,只接收控件 + 数据 + 回调作为参数。MainWindow 保持唯一
状态中心,依赖关系显式。

## #1 拆分 — layout_persistence.py

**抽出内容**:6 个布局持久化方法 → 模块级无状态函数。

| 现 MainWindow 方法 | 提为函数 | 职责 |
|---|---|---|
| `_apply_table_column_widths`(静态方法) | `apply_table_widths(table, saved, ratios, fallback_width)` | 通用列宽应用 |
| `_apply_column_widths` | `apply_tree_widths(tree, saved)` | MIB 树列宽(2:1) |
| `_apply_fav_column_widths` | (调用 apply_table_widths,内联) | 收藏表列宽 |
| `_apply_hist_column_widths` | (调用 apply_table_widths,内联) | 历史表列宽 |
| `_apply_detail_split` | `apply_detail_split(splitter, saved)` | 详情 splitter 比例 |

**函数签名**(无状态,纯控件操作):

```python
# layout_persistence.py

def apply_table_widths(table: QTableWidget, saved: list | None,
                       ratios: list[float], fallback_width: int = 600) -> None:
    """通用列宽:有记录用记录,否则按 ratios × fallback_width。"""

def apply_tree_widths(tree: QTreeView, saved: list | None) -> None:
    """MIB 树列宽:2:1 默认,saved 非法时回退。"""

def apply_detail_split(splitter: QSplitter, saved: list | None) -> None:
    """详情 splitter 比例:saved 无效时按 6:4。"""
```

**MainWindow 的变化**:
- `_apply_table_column_widths` 静态方法删除,改为调用 `apply_table_widths`
- `_apply_column_widths` 改为 `apply_tree_widths(self._tree, saved)`
- `_apply_fav_column_widths` / `_apply_hist_column_widths` 保留为薄 wrapper 方法(`__init__`
  调用点多),内部调 `apply_table_widths`
- `_apply_detail_split` 改为调 `apply_detail_split(self._detail_splitter, saved)`
- closeEvent 里收集列宽/splitter 的逻辑保留在 MainWindow(它持有控件引用)

**为什么 closeEvent 的保存逻辑不抽出?** 保存需要读 5 个控件的当前状态(tree/fav/hist 列宽 +
detail split + 展开状态),这些控件引用都在 MainWindow。抽出反而要传一堆控件进去,不如
MainWindow 自己收集后统一写 config。**抽出的边界是"应用布局",不是"收集布局"**——应用是纯操作
(传控件+数据),收集依赖控件引用(留在 MainWindow)。

## #1 拆分 — detail_panels.py

**抽出内容**:收藏/历史表的交互逻辑(双击、右键菜单、刷新、删除)→ 模块级无状态函数 + 回调。

| 现 MainWindow 方法 | 提为函数 | 职责 |
|---|---|---|
| `_refresh_favorites` | `refresh_favorites(table, items)` | 填充收藏表数据 |
| `_refresh_history` | `refresh_history(table, items)` | 填充历史表数据(含时间排序) |
| `_on_fav_double_click` | `on_fav_double_click(table, row, model, select_cb)` | 双击跳转 |
| `_on_fav_context_menu` | `fav_context_menu(table, pos, ud, callbacks)` | 右键菜单 |
| `_on_hist_double_click` | `on_hist_double_click(table, row, copy_cb)` | 双击复制 |
| `_on_hist_context_menu` | `hist_context_menu(table, pos, ud, model, callbacks)` | 右键菜单 |
| `_remove_favorite_by_oid` / `_remove_history_by_oid` | 内联到 context_menu 函数 | 删除操作 |

**回调设计**:表格交互需要回调 MainWindow 的几个能力。用一个 dataclass 打包回调,避免函数参数
过长:

```python
# detail_panels.py
from dataclasses import dataclass
from typing import Callable

@dataclass
class PanelCallbacks:
    """详情面板交互所需的 MainWindow 回调。"""
    copy_text: Callable[[str], None]          # 复制文本 + 状态栏
    select_node: Callable[[MibNode], None]    # 树中定位节点
    jump_to_oid: Callable[[str], None]        # 按 oid 跳转(找不到则无操作)
    refresh: Callable[[], None]               # 操作后刷新表格
```

**MainWindow 的变化**:
- `_build_detail` 里创建表格后,信号连接改为连接到 detail_panels 的函数(用 lambda 适配
  row/col 签名)
- 创建一个 `self._panel_cbs = PanelCallbacks(...)` 实例,传入 MainWindow 的方法
- 7 个表格方法从 MainWindow 删除,逻辑移到 detail_panels
- `_jump_to_oid` 保留在 MainWindow(它依赖 `_model` + `_select_node`,是窗口级能力),
  detail_panels 通过 `PanelCallbacks.jump_to_oid` 调用它

**为什么用回调 dataclass 而非传 MainWindow 实例?** 传 `window` 会让 detail_panels 反向依赖
MainWindow 类(紧耦合 + 循环依赖风险)。回调 dataclass 是显式的、最小的依赖契约——detail_panels
只需要这 4 个能力,不关心 MainWindow 的其他任何东西。这也让 detail_panels 可独立测试(传 mock
回调)。

**`format_index` 辅助函数**:当前 `format_index` 定义在 main_window.py 顶部(line 37),
`refresh_history` 用它格式化索引列。这个函数移到 detail_panels.py(它是表格展示的一部分)。
**注意兼容**:现有测试 `from hwtransmib.ui.main_window import format_index` 直接 import
(test_main_window_state.py:7)。移动后,在 main_window 顶部加 re-export
`from hwtransmib.ui.detail_panels import format_index` 保持向后兼容,避免破坏现有测试 import。
测试 import 路径也更新为从 detail_panels 导入(更清晰)。

## #2 kernel 日志

**改动**:引入轻量 logging,给 6 处真正"静默吞掉"的 except 补日志记录。

**现状**:项目完全无 logging 基础设施。8 处宽泛 except,其中 6 处静默吞掉(tree_builder 4 处、
resources 1 处、main_window 1 处),2 处已有明确后续动作(oid_builder 转 OidBuildError、
json_store re-raise),不动。

**方案**:每个有静默 except 的模块顶部加 `logger = logging.getLogger(__name__)`,在 except 块里
`logger.debug(...)` 记录异常。**用 debug 级别**——这些都是已知的非致命场景(PySnmp 抛杂、
pyasn1 对象 bool 异常、文件损坏),不是错误,只是诊断线索。

**各模块的具体处理**:

| 文件 | 现状 | 改动 |
|---|---|---|
| `tree_builder.py`(4 处) | `_probe`/`_call`/`_syntax_info`/`_oid_of_symbol` 里 except 吞掉 PySnmp 异常 | `logger.debug("...", exc_info=False)` |
| `oid_builder.py:71` | getInstIdFromIndices 的 Exception 兜底(转 OidBuildError) | **不动**(已转业务异常,非静默吞) |
| `resources.py:30` | importlib.resources 解析失败的 except | `logger.debug("资源路径解析失败: %s", subpath)` |
| `json_store.py:50` | write 失败的 except(清理临时文件后 re-raise) | **不动**(已 re-raise,非静默吞) |
| `main_window.py:72` | 窗口图标加载的 except | `logger.debug("窗口图标加载失败", exc_info=True)` |

**关键判断**:
1. **只给真正"静默吞掉"的 except 加日志**(6 处)。oid_builder 和 json_store 的 except 已有明确
   后续动作,不算静默吞。
2. **debug 级别而非 warning**:这些异常是预期的(PySnmp 厂商 MIB 兼容性差是常态),warning 会
   刷屏。debug 默认不输出,需要时手动开。
3. **不配置全局 logging handler**:Python logging 默认行为是未配置 handler 时 debug 调用是
   no-op(不输出、不报错)。需要诊断时用户/开发者可在入口配
   `logging.basicConfig(level=logging.DEBUG)`。**不在 app.py 强加配置**——保持启动干净,YAGNI。

## #3 搜索无结果反馈

**改动文件**:`main_window.py`(`_on_search` 方法)

**现状**(line 458-475):搜索无结果时 `self._search_results.setVisible(False)` 直接隐藏列表,
用户看不到任何反馈。

**新行为**:无结果时列表**保持可见**,显示一行禁用的提示项"未找到匹配节点"。

**改动**(`_on_search` 末尾逻辑):

```python
        if results:
            self._select_node(results[0].node)
            self._search_results.setVisible(True)
        else:
            # 无结果:显示提示而非隐藏,让用户知道搜索已执行
            hint = QListWidgetItem("未找到匹配节点")
            hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)  # 禁用,不可点
            self._search_results.addItem(hint)
            self._search_results.setVisible(True)
```

**关键设计决定**:
1. **提示项设为禁用**(`~ItemIsEnabled`):它是提示不是可点击的搜索结果,禁用后视觉上变灰且
   点击不触发 `_on_search_result_activated`。
2. **不隐藏列表**:保持可见让用户明确"搜索执行了,只是没匹配",区别于"搜索没生效"。
3. **清空查询时的行为不变**:`_on_search` 开头 `if not query` 分支仍隐藏列表(空查询不算搜索)。

## 测试策略

- **#1 拆分**:现有 228 个测试是**行为不变性的保护网**——拆分是纯重构(不改行为),全部现有
  测试必须继续通过。新增少量测试验证抽出的函数(如 `apply_table_widths` 直接单测)。
- **#2 日志**:日志是 no-op(debug 默认不输出),不需要专门测试。验证现有行为不破坏即可。
- **#3 搜索反馈**:新增测试验证无结果时列表可见、含"未找到"提示项。

## 不做的事(YAGNI)

- 不全拆 main_window(只抽 2 块,保留窗口骨架 + 导入 + 树交互 + 搜索)
- 不做收藏/历史导出功能
- 不做 i18n/国际化(UI 文案保持中文硬编码)
- 不配置全局 logging handler(保持启动干净,debug 默认 no-op)
- 不给 oid_builder/json_store 的非静默 except 加日志
- 不改搜索为异步/索引优化(当前性能基准可接受)
