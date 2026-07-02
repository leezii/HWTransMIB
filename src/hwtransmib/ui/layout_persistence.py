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
