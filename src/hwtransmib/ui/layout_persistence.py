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
MIN_OID_WIDTH = 120
_OID_PADDING = 16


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
    widest = 0
    for oid in iter_oids():
        dots = oid.count(".")
        width = (len(oid) - dots) * digit_width + dots * dot_width
        if width > widest:
            widest = width
    return widest + _OID_PADDING if widest else 0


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
        total = max(viewport, 600)
        w0 = total * 2 // 3
        w1 = total - w0

    needed = _max_oid_width(tree)
    if needed > 0:
        max_oid = max(MIN_OID_WIDTH, viewport - MIN_NAME_WIDTH)
        w1 = min(max(w1, needed), max_oid)
        if w0 + w1 > viewport:
            w0 = max(MIN_NAME_WIDTH, viewport - w1)

    w0 = max(w0, MIN_NAME_WIDTH)
    w1 = max(w1, MIN_OID_WIDTH)
    # 撑满树区:剩余宽度给名称列(OID 只需容纳内容)
    if viewport > 0 and w0 + w1 < viewport:
        w0 += viewport - (w0 + w1)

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
