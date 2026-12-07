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


MIN_NAME_WIDTH = 160
# OID 内容放不下时,名称列可继续让位的硬下限
MIN_NAME_HARD_WIDTH = 80
MIN_OID_WIDTH = 120
_OID_PADDING = 16
# 默认列宽比例(名称:OID = 3:2):既不让 OID 贴右边,也保证名称可读
_DEFAULT_NAME_RATIO = 3
_DEFAULT_OID_RATIO = 2


def _max_oid_width(tree: QTreeView) -> int:
    """估算最长 OID 的像素宽度(不逐条测量字体,避免大树上卡顿)。

    OID 只含数字与点:用"8"的宽度作为数字上界、"."的宽度作为点宽,
    逐节点累加得到上界;20 万节点约几十毫秒。模型没有该能力时回退到
    Qt 的 sizeHintForColumn。
    """
    model = tree.model()
    if model is None:
        return 0
    iter_oids = getattr(model, "iter_oid_strings", None)
    if not callable(iter_oids):
        return tree.sizeHintForColumn(1) + _OID_PADDING

    metrics = tree.fontMetrics()
    digit_width = metrics.horizontalAdvance("8")
    dot_width = metrics.horizontalAdvance(".")
    widest_estimate = 0
    max_length = 0
    longest: list[str] = []
    for oid in iter_oids():
        dots = oid.count(".")
        estimate = (len(oid) - dots) * digit_width + dots * dot_width
        if estimate > widest_estimate:
            widest_estimate = estimate
        # 记录最长的若干条,它们的真实排版宽度才是可靠上界
        length = len(oid)
        if length > max_length:
            max_length = length
            longest = [oid]
        elif length == max_length and len(longest) < 64:
            longest.append(oid)

    measured = max((metrics.horizontalAdvance(oid) for oid in longest), default=0)
    widest = max(widest_estimate, measured)
    return widest + _OID_PADDING if widest else 0


def allocate_tree_widths(
    viewport: int, name_width: int, oid_width: int, oid_content: int
) -> tuple[int, int]:
    """按视口宽度等比分配两列,并保证 OID 内容可见、名称可读。

    - 已有宽度(或默认比例)按视口等比缩放,保持用户拖出来的比例
    - OID 列不低于内容所需宽度(不超过视口减名称最小宽度)
    - 两列合计始终等于视口;视口过窄时保留最小值,由滚动条兜底
    """
    if viewport <= 0:
        return max(name_width, MIN_NAME_WIDTH), max(oid_width, MIN_OID_WIDTH)

    total = name_width + oid_width
    if total > 0 and total != viewport:
        name_width = round(name_width * viewport / total)
    else:
        name_width = viewport - oid_width
    name_width = max(name_width, MIN_NAME_WIDTH)
    oid_width = viewport - name_width

    if oid_content > 0:
        max_oid = max(MIN_OID_WIDTH, viewport - MIN_NAME_HARD_WIDTH)
        if oid_width < oid_content:
            oid_width = min(oid_content, max_oid)
            name_width = viewport - oid_width

    if name_width < MIN_NAME_HARD_WIDTH:
        name_width = MIN_NAME_HARD_WIDTH
        oid_width = viewport - name_width
    if oid_width < MIN_OID_WIDTH:
        oid_width = MIN_OID_WIDTH
        name_width = max(MIN_NAME_WIDTH, viewport - oid_width)

    return name_width, oid_width


def apply_tree_widths(tree: QTreeView, saved: list | None) -> None:
    """MIB 树列宽:按内容自适应,保证 OID 不被截断;有记录时尊重手动宽度。

    - OID 列至少容纳当前树里最长的 OID(上限为视口减去名称列最小宽度)
    - 用户手动拖宽过的 OID 列不会被缩回
    - 自动加宽挤压名称列时,名称列保留最小可用宽度
    - 两列合计不足视口时由名称列吸收剩余宽度,列宽始终撑满树区
    """
    header = tree.header()
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)

    viewport = tree.viewport().width() or tree.width() or 600
    if saved and len(saved) == 2 and saved[0] > 0 and saved[1] > 0:
        w0, w1 = saved[0], saved[1]
    else:
        w0 = viewport * _DEFAULT_NAME_RATIO // (
            _DEFAULT_NAME_RATIO + _DEFAULT_OID_RATIO
        )
        w1 = viewport - w0

    needed = _max_oid_width(tree)
    setter = getattr(tree, "set_content_oid_width", None)
    if callable(setter):
        setter(needed)

    w0, w1 = allocate_tree_widths(viewport, w0, w1, needed)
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
