"""MibTreeBuilder 测试:从 PySnmp 产物构建 MibNode 树。"""
import pytest

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.kernel.search_index import SearchIndex
from hwtransmib.kernel.tree_builder import MibTreeBuilder


@pytest.fixture
def root(fixtures_mibs_dir, mib_cache_dir):
    parser = MibParser(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    parser.parse(["IF-MIB"])
    return MibTreeBuilder(parser).build()


def test_build_returns_root(root: MibNode):
    # 根是 iso (1)
    assert root.oid == "1"
    assert root.name == "iso"


def test_find_node_by_oid(root: MibNode):
    node = root.find("1.3.6.1.2.1.2.2.1.2")
    assert node is not None
    assert node.name == "ifDescr"
    assert node.node_type == NodeType.COLUMN


def test_description_propagates_to_tree(root: MibNode):
    """真实 MIB 的描述必须一路带到 MibNode。

    UI 测试用合成 MibNode 覆盖了"有描述怎么显示",但没有任何测试断言
    解析器真的取到了描述 —— 描述恒为空的问题正是从这个缺口漏过去的。
    """
    node = root.find("1.3.6.1.2.1.2.2.1.2")

    assert node is not None
    assert node.description, "ifDescr 的 description 为空"
    assert "manufacturer" in node.description


def test_description_is_searchable(root: MibNode):
    """按描述搜索依赖 description 非空,这里做端到端守护。"""
    results = SearchIndex(root).search("manufacturer")

    assert [r.node.name for r in results] == ["ifDescr"]
    assert "description" in results[0].matched


@pytest.mark.parametrize(
    ("oid", "expected"),
    [("1.3.6.1.2.1.2.2", NodeType.TABLE), ("1.3.6.1.2.1.2.2.1", NodeType.ROW)],
    ids=["table", "row"],
)
def test_node_type_inferred_for_table_and_row(root: MibNode, oid, expected):
    node = root.find(oid)
    assert node is not None
    assert node.node_type == expected


def test_if_entry_has_index_specs(root: MibNode):
    entry = root.find("1.3.6.1.2.1.2.2.1")
    assert entry is not None
    assert entry.index_specs is not None
    assert len(entry.index_specs) == 1
    assert entry.index_specs[0].column_name == "ifIndex"


def test_index_spec_has_oid(root: MibNode):
    entry = root.find("1.3.6.1.2.1.2.2.1")
    spec = entry.index_specs[0]
    assert spec.column_oid == "1.3.6.1.2.1.2.2.1.1"


def test_scalar_node_type(root: MibNode):
    node = root.find("1.3.6.1.2.1.2.1")  # ifNumber 标量
    assert node is not None
    assert node.node_type == NodeType.SCALAR


def test_node_has_attributes(root: MibNode):
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr
    assert node is not None
    assert node.module_name == "IF-MIB"
    # access 应是 read-only 或 read-write(非空)
    assert node.access is not None


def test_find_nonexistent_returns_none(root: MibNode):
    assert root.find("9.9.9.9") is None


def test_root_has_no_duplicate_iso_child(root: MibNode):
    """iso(1) 本身不得作为根的子节点再次插入(v0.8.x 的重复层缺陷)。"""
    assert [child.oid for child in root.children] != ["1"]
    assert all(child.oid != root.oid for child in root.children)


def test_tree_contains_each_oid_once(root: MibNode):
    """遍历整个树:OID 不得重复(重复层会让 UI 出现两个 iso)。"""
    seen: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        assert node.oid not in seen, f"OID 重复插入: {node.oid}"
        seen.add(node.oid)
        stack.extend(node.children)


def test_node_count_matches_actual_nodes(fixtures_mibs_dir, mib_cache_dir):
    """builder.node_count 必须等于树中实际节点数,不能把重复层也算进去。"""
    parser = MibParser(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    parser.parse(["IF-MIB"])
    builder = MibTreeBuilder(parser)
    root = builder.build()

    seen: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        seen.add(node.oid)
        stack.extend(node.children)

    assert builder.node_count == len(seen)



# ---- 异常/边界分支(覆盖 _probe/_call/_syntax_* 的兜底路径)----

from pysnmp.smi import error as smi_error  # noqa: E402

from hwtransmib.kernel.model import IndexSpec  # noqa: E402


class _FailingView:
    """get_node_location / get_next_node_name 均抛 SmiError。"""

    def get_node_location(self, oid):
        raise smi_error.SmiError("no location")

    def get_first_node_name(self):
        return (0,), ("itu-t",), None

    def get_next_node_name(self, oid):
        raise smi_error.SmiError("done")

    def get_node_name(self, name, module):
        raise smi_error.SmiError("no name")


class _OkView:
    def get_node_location(self, oid):
        return "IF-MIB", "ifDescr", None

    def get_node_name(self, name, module):
        return (1, 3, 6), None, None


class _FakeParser:
    def __init__(self, view=None, import_raises: bool = False) -> None:
        self.view = view or _FailingView()
        self._import_raises = import_raises
        self.imported: list[tuple[str, str]] = []

    def import_symbols(self, module, name):
        if self._import_raises:
            raise smi_error.SmiError("missing")
        self.imported.append((module, name))
        return (object(),)


def test_build_stops_when_traversal_raises():
    """get_next_node_name 抛 SmiError → 停止遍历,只保留根节点。"""
    builder = MibTreeBuilder(_FakeParser())
    root = builder.build()

    assert root.oid == "1"
    assert root.children == []
    assert builder.node_count == 1


def test_probe_returns_empty_when_location_fails():
    builder = MibTreeBuilder(_FakeParser())
    assert builder._probe((1, 3)) == (None,) * 8


def test_probe_swallows_import_error():
    builder = MibTreeBuilder(_FakeParser(view=_OkView(), import_raises=True))
    module, sym, syntax, access, status, desc, units, specs = builder._probe((1, 3))

    assert module == "IF-MIB"
    assert sym is None and syntax is None and access is None
    assert status is None and desc is None and units is None and specs is None


def test_classify_unknown_symbol_falls_back_to_subtree():
    builder = MibTreeBuilder(_FakeParser())
    assert builder._classify(object()) is NodeType.SUBTREE


def test_syntax_name_returns_none_on_error():
    class _BadSyntax:
        def getSyntax(self):
            raise RuntimeError("boom")

    builder = MibTreeBuilder(_FakeParser())
    assert builder._syntax_name(_BadSyntax()) is None


def test_call_with_non_callable_returns_none():
    builder = MibTreeBuilder(_FakeParser())
    assert builder._call(object(), "getStatus") is None


def test_call_returns_none_when_method_raises():
    class _Raising:
        def getStatus(self):
            raise RuntimeError("boom")

    builder = MibTreeBuilder(_FakeParser())
    assert builder._call(_Raising(), "getStatus") is None


def test_call_falls_back_to_type_name_when_str_raises():
    class _BadStr:
        def __str__(self):
            raise RuntimeError("boom")

    class _Holder:
        def getStatus(self):
            return _BadStr()

    builder = MibTreeBuilder(_FakeParser())
    assert builder._call(_Holder(), "getStatus") == "_BadStr"


def test_extract_index_specs_uses_fallbacks_when_symbols_missing():
    """索引列的 OID/syntax 查不到时仍生成 spec,不抛异常。"""
    class _Row:
        indexNames = ((False, "MISSING-MIB", "idx"),)

    # 符号导入失败 → OID 为空串、syntax 回退 INTEGER,但 spec 仍可用
    builder = MibTreeBuilder(_FakeParser(import_raises=True))
    specs = builder._extract_index_specs(_Row())

    assert specs is not None
    assert len(specs) == 1
    assert isinstance(specs[0], IndexSpec)
    assert specs[0].column_name == "idx"
    assert specs[0].column_oid == ""
    assert specs[0].syntax == "INTEGER"
    assert specs[0].is_integer is False


def test_extract_named_values_swallows_broken_mapping():
    class _BrokenItems:
        def items(self):
            raise RuntimeError("boom")

    class _Syntax:
        namedValues = _BrokenItems()

    builder = MibTreeBuilder(_FakeParser())
    assert builder._extract_named_values(_Syntax()) == []


def test_classify_none_returns_subtree():
    """没有符号对象(探测失败)时按子树处理。"""
    builder = MibTreeBuilder(_FakeParser())
    assert builder._classify(None) is NodeType.SUBTREE


# ---- DateAndTime 索引类型识别 ----



@pytest.fixture
def datetime_root(fixtures_mibs_dir, mib_cache_dir):
    parser = MibParser(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
    )
    parser.parse(["TEST-DATETIME-MIB"])
    return MibTreeBuilder(parser).build()


def test_datetime_index_is_tagged_with_value_kind(datetime_root):
    """DateAndTime 索引应标记为专用类型,供编码层做格式解析与校验。"""
    row = datetime_root.find("1.3.6.1.4.1.99999.1.1.1")
    assert row is not None and row.index_specs
    spec = row.index_specs[0]
    assert spec.syntax == "DateAndTime"
    assert spec.is_integer is False
    assert spec.value_kind == "dateandtime"


def test_string_index_keeps_default_value_kind():
    """普通字符串索引仍是 string(不误判为 DateAndTime)。"""
    spec = IndexSpec(
        column_name="name", column_oid="1.1", implied=False, syntax="DisplayString"
    )
    assert spec.value_kind == "string"


# ---- 枚举索引类型识别 ----


@pytest.fixture
def enum_root(fixtures_mibs_dir, mib_cache_dir):
    parser = MibParser(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
    )
    parser.parse(["TEST-ENUM-INDEX-MIB"])
    return MibTreeBuilder(parser).build()


def test_integer_enum_index_is_tagged_as_enum(enum_root):
    """整数型枚举索引标记为 enum,而不是笼统的 integer。

    枚举列本身也是整数类型,判定顺序若先看 is_integer,`value_kind="enum"`
    就永远取不到,编码层也无法区分"纯整数"与"只能取枚举名/枚举值"。
    """
    row = enum_root.find("1.3.6.1.4.1.99998.1.1.1")
    assert row is not None and row.index_specs
    spec = row.index_specs[0]
    assert spec.is_integer is True
    assert dict(spec.named_values) == {"alpha": 1, "beta": 2, "gamma": 3}
    assert spec.value_kind == "enum"
