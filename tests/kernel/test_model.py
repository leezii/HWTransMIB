"""MibNode / NodeType / IndexSpec 领域模型测试。"""
import pytest

from hwtransmib.kernel.model import IndexSpec, MibNode, NodeType


def test_node_type_values():
    assert NodeType.SCALAR.value == "scalar"
    assert NodeType.COLUMN.value == "column"
    assert NodeType.TABLE.value == "table"
    assert NodeType.ROW.value == "row"


@pytest.mark.parametrize(
    ("node_type", "oid", "name"),
    [
        (NodeType.SCALAR, "1.3.6.1.2.1.1.1", "sysDescr"),
        (NodeType.COLUMN, "1.3.6.1.2.1.2.2.1.2", "ifDescr"),
    ],
    ids=["scalar", "column"],
)
def test_is_constructible_for_scalar_and_column(node_type, oid, name):
    assert MibNode(oid=oid, name=name, node_type=node_type).is_constructible is True


def test_not_constructible_table():
    node = MibNode(oid="1.3.6.1.2.1.2.2", name="ifTable", node_type=NodeType.TABLE)
    assert node.is_constructible is False


def test_child_relationship():
    root = MibNode(oid="1.3", name="org", node_type=NodeType.SUBTREE)
    child = MibNode(oid="1.3.6", name="dod", node_type=NodeType.SUBTREE, parent=root)
    root.children.append(child)
    assert child.parent is root
    assert root.children == [child]


def test_index_spec_defaults():
    spec = IndexSpec(column_name="ifIndex", column_oid="1.3.6.1.2.1.2.2.1.1",
                     implied=False, syntax="INTEGER")
    assert spec.implied is False
    assert spec.syntax == "INTEGER"


def test_find_by_oid():
    root = MibNode(oid="1.3", name="org", node_type=NodeType.SUBTREE)
    mid = MibNode(oid="1.3.6", name="dod", node_type=NodeType.SUBTREE, parent=root)
    leaf = MibNode(oid="1.3.6.1", name="internet", node_type=NodeType.SUBTREE, parent=mid)
    root.children.append(mid)
    mid.children.append(leaf)
    assert root.find("1.3.6.1") is leaf
    assert root.find("1.3.6") is mid
    assert root.find("1.3.6.1") is leaf
    assert root.find("9.9.9") is None


# ---- 表行/索引规格查询(收敛三处重复逻辑)----


def _if_table() -> MibNode:
    table = MibNode(oid="1.3.6.1.2.1.2.2", name="ifTable", node_type=NodeType.TABLE)
    row = MibNode(oid="1.3.6.1.2.1.2.2.1", name="ifEntry",
                  node_type=NodeType.ROW, parent=table)
    row.index_specs = [
        IndexSpec(column_name="ifIndex", column_oid="1.3.6.1.2.1.2.2.1.1",
                  implied=False, syntax="InterfaceIndex", is_integer=True)
    ]
    col = MibNode(oid="1.3.6.1.2.1.2.2.1.2", name="ifDescr",
                  node_type=NodeType.COLUMN, parent=row)
    table.children.append(row)
    row.children.append(col)
    return table


def test_index_specs_of_column_walks_to_row():
    table = _if_table()
    col = table.children[0].children[0]
    specs = col.index_specs_of()
    assert [spec.column_name for spec in specs] == ["ifIndex"]


def test_index_specs_of_row_returns_own_specs():
    table = _if_table()
    row = table.children[0]
    assert row.index_specs_of() == row.index_specs


def test_index_specs_of_without_specs_returns_empty():
    lonely = MibNode(oid="1.3.6.1", name="internet", node_type=NodeType.SUBTREE)
    assert lonely.index_specs_of() == []


def test_row_ancestor_finds_nearest_row():
    table = _if_table()
    row = table.children[0]
    col = row.children[0]
    assert col.row_ancestor() is row
    assert row.row_ancestor() is row
    assert table.row_ancestor() is None


def test_first_row_child_returns_row():
    table = _if_table()
    assert table.first_row_child() is table.children[0]


def test_first_row_child_none_when_absent():
    table = MibNode(oid="1.3.6.1.2.1.2.2", name="ifTable", node_type=NodeType.TABLE)
    table.children.append(
        MibNode(oid="1.3.6.1.2.1.2.2.1", name="ifEntry", node_type=NodeType.ROW, parent=table)
    )
    only_col = MibNode(oid="1.3.6.1.2.1.2.2.9", name="x", node_type=NodeType.COLUMN)
    assert MibNode("1", "iso", NodeType.SUBTREE).first_row_child() is None
    assert only_col.first_row_child() is None
