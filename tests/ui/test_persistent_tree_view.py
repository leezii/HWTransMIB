"""PersistentTreeView 展开状态持久化测试。"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel

from hwtransmib.ui.persistent_tree_view import PersistentTreeView


def test_expanded_oids_add_remove(qtbot):
    """内存集合的增删与读取。"""
    view = PersistentTreeView()
    qtbot.addWidget(view)
    assert view.expanded_oids() == set()
    view.add_expanded("1.3")
    assert view.expanded_oids() == {"1.3"}
    view.remove_expanded("1.3")
    assert view.expanded_oids() == set()


def test_set_expanded_oids_without_model_is_noop(qtbot):
    """无模型时只记录集合,不抛异常。"""
    view = PersistentTreeView()
    qtbot.addWidget(view)
    view.set_expanded_oids({"1.3"})
    assert view.expanded_oids() == {"1.3"}


def test_set_expanded_oids_with_plain_model_is_noop(qtbot):
    """模型无 index_from_oid(QStandardItemModel)→ 空 index,安全跳过。"""
    view = PersistentTreeView()
    qtbot.addWidget(view)
    model = QStandardItemModel()
    view.setModel(model)
    view.set_expanded_oids({"1.3"})
    assert view.expanded_oids() == {"1.3"}


def test_rows_inserted_auto_expands(qtbot):
    """行插入时(视图项创建),命中集合的子节点自动展开。"""
    view = PersistentTreeView()
    qtbot.addWidget(view)
    model = QStandardItemModel()
    view.setModel(model)

    parent = QStandardItem("root")
    model.appendRow(parent)

    view.set_expanded_oids({"1.3.6"})
    child = QStandardItem("child")
    child.setData("1.3.6", Qt.ItemDataRole.UserRole)
    parent.appendRow(child)

    child_idx = model.index(0, 0, model.index(0, 0))
    assert child_idx.isValid()
    assert view.isExpanded(child_idx)
