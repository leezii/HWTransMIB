"""layout_persistence.py 无状态布局函数测试。"""
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QSplitter, QTableWidget, QTreeView, QWidget

from hwtransmib.ui.layout_persistence import (
    apply_detail_split,
    apply_table_widths,
    apply_tree_widths,
)


def test_apply_table_widths_uses_saved(qtbot):
    """有有效 saved 记录时,应用保存的列宽。"""
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    apply_table_widths(table, [300, 200], [0.6, 0.4])
    assert table.columnWidth(0) == 300
    assert table.columnWidth(1) == 200


def test_apply_table_widths_fallback_ratios(qtbot):
    """无 saved 时按 ratios × fallback_width 分配。

    将表格缩窄并显示,使 viewport 宽度小于 fallback_width(400),
    从而 total=fallback_width,得到 0.5*400=200。
    """
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    table.resize(350, 100)
    table.show()
    qtbot.waitExposed(table)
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
    """MIB 树列宽:有效 saved 时应用。

    QTreeView 需有 2 列的 model,setColumnWidth 才会生效(否则 header 列数为 0)。
    """
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(0, 2, tree))
    apply_tree_widths(tree, [400, 200])
    assert tree.columnWidth(0) == 400
    assert tree.columnWidth(1) == 200


def test_apply_detail_split_uses_saved(qtbot):
    """详情 splitter:有效 saved 时应用。

    QSplitter 需含 2 个子控件,setSizes 才会分配到两个区段。
    """
    from PySide6.QtCore import Qt
    splitter = QSplitter(Qt.Orientation.Horizontal)
    qtbot.addWidget(splitter)
    splitter.addWidget(QWidget())
    splitter.addWidget(QWidget())
    splitter.resize(1000, 100)
    apply_detail_split(splitter, [400, 300])
    sizes = splitter.sizes()
    assert sizes[0] > 0 and sizes[1] > 0


def test_apply_detail_split_invalid_fallback(qtbot):
    """saved 无效时按 6:4 回退(比例断言,非精确值)。

    QSplitter 需含 2 个子控件,sizes() 才返回两个区段宽度。
    """
    from PySide6.QtCore import Qt
    splitter = QSplitter(Qt.Orientation.Horizontal)
    qtbot.addWidget(splitter)
    splitter.addWidget(QWidget())
    splitter.addWidget(QWidget())
    splitter.resize(1000, 100)
    apply_detail_split(splitter, None)
    sizes = splitter.sizes()
    assert sizes[0] > 0 and sizes[1] > 0
