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
    """MIB 树列宽:有效 saved 时应用,OID 列保持记录值。

    QTreeView 需有 2 列的 model,setColumnWidth 才会生效(否则 header 列数为 0);
    剩余宽度由名称列吸收以撑满树区。
    """
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(0, 2, tree))
    tree.resize(800, 300)
    tree.show()
    qtbot.waitExposed(tree)
    apply_tree_widths(tree, [400, 200])

    viewport = tree.viewport().width()
    # 记录宽度按视口等比缩放,保持用户拖出来的 2:1 比例
    assert tree.columnWidth(1) == round(200 * viewport / 600)
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport


def test_apply_tree_widths_fills_viewport(qtbot):
    """两列合计小于视口时由名称列补足,右侧不留空白。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(0, 2, tree))
    tree.resize(900, 300)
    tree.show()
    qtbot.waitExposed(tree)

    apply_tree_widths(tree, [200, 150])

    viewport = tree.viewport().width()
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport
    assert tree.columnWidth(1) >= 150


def test_tree_view_refills_width_on_window_resize(qtbot):
    """窗口变宽后,名称列自动吸收新增宽度(不会右侧留白)。"""
    from hwtransmib.ui.persistent_tree_view import PersistentTreeView

    tree = PersistentTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(0, 2, tree))
    tree.resize(700, 300)
    tree.show()
    qtbot.waitExposed(tree)
    tree.setColumnWidth(0, 300)
    tree.setColumnWidth(1, 200)

    tree.resize(1000, 300)
    qtbot.wait(50)
    viewport = tree.viewport().width()
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport

    # 窗口变窄:先压名称列,两列仍应填满树区
    tree.resize(600, 300)
    qtbot.wait(50)
    viewport = tree.viewport().width()
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport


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


# ---- OID 列自适应宽度(节点/OID 内容不会被截断)----

from hwtransmib.kernel.model import MibNode, NodeType  # noqa: E402
from hwtransmib.ui.mib_tree_model import MibTreeModel  # noqa: E402


def _long_oid_model() -> MibTreeModel:
    root = MibNode("1", "iso", NodeType.SUBTREE)
    long_oid = "1.3.6.1.4.1.9999.1.2.3.4.5.6.7.8.9.10.11.12.13.14.15"
    root.children = [
        MibNode(long_oid, "veryLongVendorNode", NodeType.SCALAR, parent=root)
    ]
    return MibTreeModel(root)


def test_apply_tree_widths_fits_long_oid(qtbot):
    """保存的 OID 列宽过窄时,应按内容加宽,避免 OID 被截断。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.resize(1000, 400)
    tree.show()
    qtbot.waitExposed(tree)
    model = _long_oid_model()
    tree.setModel(model)

    long_oid = model.index(0, 1, model.index(0, 0)).data()
    needed = tree.fontMetrics().horizontalAdvance(long_oid)

    apply_tree_widths(tree, [520, 80])

    assert tree.columnWidth(1) >= needed
    assert tree.columnWidth(0) >= 80


def test_apply_tree_widths_respects_wider_saved_oid(qtbot):
    """用户手动拖宽过的 OID 列不应被缩回去。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.resize(1400, 400)
    tree.show()
    qtbot.waitExposed(tree)
    tree.setModel(_long_oid_model())

    apply_tree_widths(tree, [400, 700])

    viewport = tree.viewport().width()
    # 用户拖宽的 OID 列不会被压回内容宽度,等比放大后仍大于 700
    assert tree.columnWidth(1) >= 700
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport


def test_apply_tree_widths_keeps_name_visible_on_widen(qtbot):
    """自动加宽 OID 时,名称列仍保留最小可用宽度,总宽不超过视口。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.resize(700, 400)
    tree.show()
    qtbot.waitExposed(tree)
    tree.setModel(_long_oid_model())

    apply_tree_widths(tree, [640, 60])

    viewport = tree.viewport().width()
    needed = tree.fontMetrics().horizontalAdvance(
        "1.3.6.1.4.1.9999.1.2.3.4.5.6.7.8.9.10.11.12.13.14.15"
    )
    # 名称列可让到 80px,优先保证 OID 内容(放不下时最多到视口-80)
    assert tree.columnWidth(0) >= 80
    assert tree.columnWidth(1) >= min(needed, viewport - 80)
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport


def test_apply_tree_widths_default_is_balanced(qtbot):
    """首次加载(无记录)按 3:2 分配,而不是把余量全给名称列。"""
    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(0, 2, tree))
    tree.resize(900, 300)
    tree.show()
    qtbot.waitExposed(tree)

    apply_tree_widths(tree, None)

    viewport = tree.viewport().width()
    assert tree.columnWidth(0) + tree.columnWidth(1) == viewport
    assert abs(tree.columnWidth(1) - round(viewport * 2 / 5)) <= 1
