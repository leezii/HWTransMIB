"""MibTreeModel 测试:QAbstractItemModel 两列(名称+OID)。"""
from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.ui.mib_tree_model import MibTreeModel


def _tree() -> MibNode:
    root = MibNode("1", "iso", NodeType.SUBTREE)
    a = MibNode("1.3", "org", NodeType.SUBTREE, parent=root)
    b = MibNode("1.3.6", "dod", NodeType.SUBTREE, parent=a)
    leaf = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, parent=b)
    root.children = [a]
    a.children = [b]
    b.children = [leaf]
    return root


def test_column_count():
    model = MibTreeModel(_tree())
    assert model.columnCount() == 2  # 名称 + OID


def test_root_index_name():
    from PySide6.QtCore import Qt
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    assert "iso" in root_idx.data(Qt.ItemDataRole.DisplayRole)


def test_oid_column_data():
    from PySide6.QtCore import Qt
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    oid_idx = model.index(0, 1, root_idx)
    assert oid_idx.data(Qt.ItemDataRole.DisplayRole) == "1.3"


def test_row_count():
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    assert model.rowCount(root_idx) == 1  # org


def test_node_from_index():
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    node = model.node_from_index(root_idx)
    assert node.name == "iso"


def test_user_role_returns_node():
    from PySide6.QtCore import Qt
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    node = root_idx.data(Qt.ItemDataRole.UserRole)
    assert node.name == "iso"


def test_parent_relationship():
    model = MibTreeModel(_tree())
    root_idx = model.index(0, 0)
    child_idx = model.index(0, 0, root_idx)  # org
    parent_idx = model.parent(child_idx)
    assert parent_idx == root_idx


def test_tree_node_has_icon_decoration_role(qtbot):
    """节点第 0 列的 DecorationRole 返回非空 QIcon(而非 None/Emoji)。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon

    from hwtransmib.ui.mib_tree_model import MibTreeModel
    root = MibNode("1", "iso", NodeType.SUBTREE)
    model = MibTreeModel(root)
    idx = model.index(0, 0)
    decoration = model.data(idx, Qt.ItemDataRole.DecorationRole)
    assert isinstance(decoration, QIcon)
    assert not decoration.isNull()


def test_tree_node_display_role_no_emoji(qtbot):
    """节点第 0 列 DisplayRole 返回纯名称,不含 Emoji 字符。"""
    from PySide6.QtCore import Qt

    from hwtransmib.ui.mib_tree_model import MibTreeModel
    root = MibNode("1", "iso", NodeType.SUBTREE)
    model = MibTreeModel(root)
    idx = model.index(0, 0)
    text = model.data(idx, Qt.ItemDataRole.DisplayRole)
    assert text == "iso"  # 纯名称,无 📁 前缀


def _wide_tree(width: int = 200) -> MibNode:
    root = MibNode("1", "iso", NodeType.SUBTREE)
    wide = MibNode("1.3", "wide", NodeType.SUBTREE, parent=root)
    root.children = [wide]
    wide.children = [
        MibNode(f"1.3.{i}", f"c{i}", NodeType.SUBTREE, parent=wide)
        for i in range(width)
    ]
    return root


def test_parent_row_lookup_on_wide_parent(qtbot):
    """上千个兄弟时,parent() 与 index_from_oid() 仍落到正确行号。"""
    model = MibTreeModel(_wide_tree())
    wide_idx = model.index(0, 0, model.index(0, 0))

    for row in (0, 1, 99, 199):
        parent_idx = model.parent(model.index(row, 0, wide_idx))
        assert parent_idx.row() == 0
        assert model.index_from_oid(f"1.3.{row}").row() == row


def test_wide_parent_row_map_is_built_once(qtbot):
    """宽父节点只建一次行号映射,重复反查不重复构建。"""
    model = MibTreeModel(_wide_tree())

    assert model.index_from_oid("1.3.1").row() == 1
    assert len(model._row_maps) == 1

    assert model.index_from_oid("1.3.150").row() == 150
    assert len(model._row_maps) == 1


def test_parent_row_lookup_when_grandparent_is_wide(qtbot):
    """父节点自身有上千个兄弟时,parent() 也走缓存而不是线性扫描。"""
    root = MibNode("1", "iso", NodeType.SUBTREE)
    wide = MibNode("1.3", "wide", NodeType.SUBTREE, parent=root)
    root.children = [wide]
    subs = []
    for i in range(200):
        sub = MibNode(f"1.3.{i}", f"s{i}", NodeType.SUBTREE, parent=wide)
        sub.children = [
            MibNode(f"1.3.{i}.1", f"leaf{i}", NodeType.SUBTREE, parent=sub)
        ]
        subs.append(sub)
    wide.children = subs
    model = MibTreeModel(root)

    wide_idx = model.index(0, 0, model.index(0, 0))
    last_leaf_idx = model.index(0, 0, model.index(199, 0, wide_idx))

    assert model.parent(last_leaf_idx).row() == 199
    assert len(model._row_maps) == 1


def test_narrow_parent_does_not_build_row_map(qtbot):
    """窄父节点走线性扫描,不产生额外缓存。"""
    model = MibTreeModel(_tree())
    model.parent(model.index(0, 0, model.index(0, 0)))

    assert model._row_maps == {}
