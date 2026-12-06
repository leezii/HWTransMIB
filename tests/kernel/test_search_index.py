"""SearchIndex 测试:名称/OID/描述模糊匹配 + 匹配维度。"""
from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.kernel.search_index import SearchIndex, SearchResult


def _make_tree() -> MibNode:
    root = MibNode("1.3", "org", NodeType.SUBTREE)
    a = MibNode("1.3.6.1.2.1.2.2.1.2", "ifDescr", NodeType.COLUMN,
                description="A textual string about the interface", parent=root)
    b = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, parent=root)
    root.children = [a, b]
    return root


def test_search_by_name_substring():
    idx = SearchIndex(_make_tree())
    results = idx.search("descr")
    names = [r.node.name for r in results]
    assert "ifDescr" in names
    assert "sysDescr" in names


def test_search_by_oid_substring():
    idx = SearchIndex(_make_tree())
    results = idx.search("2.2.1.2")
    assert any(r.node.name == "ifDescr" for r in results)


def test_search_case_insensitive():
    idx = SearchIndex(_make_tree())
    results = idx.search("IFDESCR")
    assert any(r.node.name == "ifDescr" for r in results)


def test_search_by_description_keyword():
    idx = SearchIndex(_make_tree())
    results = idx.search("interface")
    assert any(r.node.name == "ifDescr" for r in results)


def test_search_no_match():
    idx = SearchIndex(_make_tree())
    assert idx.search("zzzznotfound") == []


def test_search_empty_query():
    idx = SearchIndex(_make_tree())
    assert idx.search("   ") == []


def test_search_exact_oid_prioritized():
    idx = SearchIndex(_make_tree())
    results = idx.search("1.3.6.1.2.1.2.2.1.2")
    assert results and results[0].node.name == "ifDescr"


# --- 匹配维度(Task 1 新增)---

def test_matched_name_dimension():
    """名称命中 → matched 含 'name'。"""
    idx = SearchIndex(_make_tree())
    results = idx.search("sysDescr")
    r = [x for x in results if x.node.name == "sysDescr"][0]
    assert "name" in r.matched


def test_matched_oid_dimension():
    """OID 命中 → matched 含 'oid'。"""
    idx = SearchIndex(_make_tree())
    results = idx.search("2.2.1.2")
    r = [x for x in results if x.node.name == "ifDescr"][0]
    assert "oid" in r.matched


def test_matched_description_dimension():
    """描述命中 → matched 含 'description'。"""
    idx = SearchIndex(_make_tree())
    results = idx.search("interface")
    r = [x for x in results if x.node.name == "ifDescr"][0]
    assert "description" in r.matched


def test_matched_multiple_dimensions():
    """查询词同时命中名称和描述 → matched 含两者。"""
    root = MibNode("1", "root", NodeType.SUBTREE)
    node = MibNode("1.1", "matchme", NodeType.SCALAR,
                   description="matchme here too", parent=root)
    root.children = [node]
    idx = SearchIndex(root)
    results = idx.search("matchme")
    assert "name" in results[0].matched
    assert "description" in results[0].matched


def test_matched_dimension_order():
    """matched 维度顺序固定:name → oid → description。"""
    root = MibNode("9", "root", NodeType.SUBTREE)
    node = MibNode("1.1", "x1node", NodeType.SCALAR,
                   description="x1 desc", parent=root)
    root.children = [node]
    idx = SearchIndex(root)
    results = idx.search("1")
    assert results[0].matched == ["name", "oid", "description"]


def test_exact_oid_matched_is_oid():
    """精确 OID 命中 → matched 为 ['oid']。"""
    idx = SearchIndex(_make_tree())
    results = idx.search("1.3.6.1.2.1.2.2.1.2")
    assert results[0].matched == ["oid"]


def test_search_result_is_dataclass():
    """search 返回 SearchResult 类型。"""
    idx = SearchIndex(_make_tree())
    results = idx.search("descr")
    assert all(isinstance(r, SearchResult) for r in results)


def test_index_is_snapshot_of_lowercased_fields():
    """索引构建后就应固化小写字段,不再依赖搜索时的实时 lower()。"""
    node = MibNode("1.1", "ifDescr", NodeType.COLUMN,
                   description="Interface description", parent=None)
    root = MibNode("1", "root", NodeType.SUBTREE)
    root.children = [node]
    node.parent = root

    idx = SearchIndex(root)
    # 构建后改名/改描述,索引仍按构建时的内容命中(证明预计算生效)
    node.name = "renamed"
    node.description = "changed"

    names = [r.node.name for r in idx.search("ifdescr")]
    assert "renamed" in names
    assert any(r.node.name == "renamed" for r in idx.search("interface"))
