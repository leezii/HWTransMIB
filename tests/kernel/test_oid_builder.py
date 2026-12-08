"""OidBuilder 测试:标量与表列 OID 构造(核心)。

基于探测: getInstIdFromIndices(5) 返回 (5,),仅索引后缀。
拼接规则: column OID + "." + 索引后缀。
"""
import pytest

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import IndexSpec, NodeType
from hwtransmib.kernel.oid_builder import OidBuilder, OidBuildError
from hwtransmib.kernel.tree_builder import MibTreeBuilder


@pytest.fixture
def builder(fixtures_mibs_dir, mib_cache_dir):
    parser = MibParser(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    parser.parse(["IF-MIB"])
    root = MibTreeBuilder(parser).build()
    return OidBuilder(parser=parser, root=root)


@pytest.fixture
def ip_builder(fixtures_mibs_dir, mib_cache_dir):
    """IP-MIB 构造器,含多列索引(Integer32 + IpAddress)表。"""
    parser = MibParser(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    parser.parse(["IP-MIB"])
    root = MibTreeBuilder(parser).build()
    return OidBuilder(parser=parser, root=root)


def _find(root, oid):
    node = root.find(oid)
    assert node is not None, f"未找到节点 {oid}"
    return node


def test_scalar_appends_zero(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.1")  # ifNumber 标量
    assert node.node_type == NodeType.SCALAR
    result = builder.build(node, {})
    assert result == "1.3.6.1.2.1.2.1.0"


def test_column_single_integer_index(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")  # ifDescr COLUMN
    result = builder.build(node, {"ifIndex": "5"})
    assert result == "1.3.6.1.2.1.2.2.1.2.5"


def test_column_requires_index(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")
    with pytest.raises(OidBuildError):
        builder.build(node, {})


def test_column_non_integer_rejected(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")
    with pytest.raises(OidBuildError):
        builder.build(node, {"ifIndex": "abc"})


def test_non_constructible_node_raises(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2")  # ifTable TABLE
    with pytest.raises(OidBuildError):
        builder.build(node, {})


def test_validate_returns_errors(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")
    errors = builder.validate(node, {"ifIndex": "abc"})
    assert any("ifIndex" in e for e in errors)


def test_validate_ok(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")
    errors = builder.validate(node, {"ifIndex": "5"})
    assert errors == []


def test_validate_non_constructible(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2")  # TABLE
    errors = builder.validate(node, {})
    assert any("不可构造" in e for e in errors)


def test_validate_empty_index(builder):
    node = _find(builder._root, "1.3.6.1.2.1.2.2.1.2")
    errors = builder.validate(node, {"ifIndex": ""})
    assert any("未填写" in e for e in errors)


# --- 多列索引 + TC 包装类型(R1 回归) ---

def test_multi_column_index_integer_and_ip(ip_builder):
    """ipNetToMediaPhysAddress: INDEX {Integer32, IpAddress}。
    规格场景 C:多列索引,IP 编码为点分四段。
    """
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.22.1.2")  # ipNetToMediaPhysAddress
    result = ip_builder.build(node, {
        "ipNetToMediaIfIndex": "1",
        "ipNetToMediaNetAddress": "192.168.1.1",
    })
    # Integer32=1, IpAddress 192.168.1.1 → 编码为 1.192.168.1.1
    assert result == "1.3.6.1.2.1.4.22.1.2.1.192.168.1.1"


def test_multi_column_requires_all_indices(ip_builder):
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.22.1.2")
    errors = ip_builder.validate(node, {"ipNetToMediaIfIndex": "1"})
    # 第二列 ipNetToMediaNetAddress 未填写
    assert any("ipNetToMediaNetAddress" in e for e in errors)


def test_tc_wrapped_integer_does_not_crash(ip_builder):
    """R1 回归:TC 包装的整数索引(Integer32)输入非法值不崩溃。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.22.1.2")
    # 校验应捕获非法整数(而非让 PyAsn1Error 冒泡崩溃)
    errors = ip_builder.validate(node, {
        "ipNetToMediaIfIndex": "abc",
        "ipNetToMediaNetAddress": "192.168.1.1",
    })
    assert any("需要整数" in e for e in errors)


def test_tc_wrapped_integer_build_returns_error(ip_builder):
    """R1 回归:即使绕过校验,build 也转为 OidBuildError 而非崩溃。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.22.1.2")
    import pytest
    with pytest.raises(OidBuildError):
        ip_builder.build(node, {
            "ipNetToMediaIfIndex": "99999999999999999999",  # 溢出整数
            "ipNetToMediaNetAddress": "192.168.1.1",
        })


# --- 枚举名索引(Task 2:接受 TC 枚举名) ---

def test_enum_name_encoded_correctly(ip_builder):
    """枚举名 ipv4 + 数字 5 → 索引后缀 1.5(PySnmp 接受枚举名)。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")  # ipIfStatsInReceives
    result = ip_builder.build(node, {
        "ipIfStatsIPVersion": "ipv4",   # InetVersion 枚举名 → 编码 1
        "ipIfStatsIfIndex": "5",
    })
    assert result == "1.3.6.1.2.1.4.31.3.1.3.1.5"


def test_enum_numeric_still_works(ip_builder):
    """枚举列也接受纯数字输入(数字路径不变)。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")
    result = ip_builder.build(node, {
        "ipIfStatsIPVersion": "1",   # 纯数字
        "ipIfStatsIfIndex": "5",
    })
    assert result == "1.3.6.1.2.1.4.31.3.1.3.1.5"


def test_invalid_enum_name_rejected(ip_builder):
    """非枚举名非数字的输入应报错。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")
    errors = ip_builder.validate(node, {
        "ipIfStatsIPVersion": "foo",  # 既非枚举名也非数字
        "ipIfStatsIfIndex": "5",
    })
    assert any("枚举名或数字" in e for e in errors)


def test_out_of_range_enum_number_rejected(ip_builder):
    """枚举列输入超出范围的数字(如 InetVersion 输入 99)应被校验拒绝。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")
    errors = ip_builder.validate(node, {
        "ipIfStatsIPVersion": "99",  # 超出 InetVersion {0,1,2}
        "ipIfStatsIfIndex": "5",
    })
    assert any("不在枚举值" in e for e in errors)


def test_in_range_enum_number_accepted(ip_builder):
    """枚举列输入范围内的数字(如 InetVersion 输入 2=ipv6)应通过校验。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")
    errors = ip_builder.validate(node, {
        "ipIfStatsIPVersion": "2",  # ipv6, 在范围内
        "ipIfStatsIfIndex": "5",
    })
    assert errors == []


def test_non_enum_integer_rejection_unchanged(ip_builder):
    """无枚举列(InterfaceIndex)仍走原整数校验,abc 报'需要整数'。"""
    node = _find(ip_builder._root, "1.3.6.1.2.1.4.31.3.1.3")
    errors = ip_builder.validate(node, {
        "ipIfStatsIPVersion": "1",
        "ipIfStatsIfIndex": "abc",  # 无枚举列,非数字
    })
    assert any("需要整数" in e for e in errors)


@pytest.fixture
def community_builder(fixtures_mibs_dir, mib_cache_dir):
    """SNMP-COMMUNITY-MIB:snmpCommunityTable 以 DisplayString 为索引。"""
    parser = MibParser(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    parser.parse(["SNMP-COMMUNITY-MIB"])
    root = MibTreeBuilder(parser).build()
    return OidBuilder(parser=parser, root=root)


def test_string_index_numeric_input_encoded_as_string(community_builder):
    """DisplayString 索引输入 "100" 必须按 OCTET STRING 编码,不能转成整数。

    v0.8.x 的 isdigit 兜底会把 "100" 变成 int,PySnmp 按定长字符串编码 100 个
    字节,直接抛 ValueConstraintError;即便能编码也会得到错误 OID。
    """
    node = _find(community_builder._root, "1.3.6.1.6.3.18.1.1.1.2")
    row = _find(community_builder._root, "1.3.6.1.6.3.18.1.1.1")
    assert row.index_specs[0].is_integer is False

    result = community_builder.build(node, {"snmpCommunityIndex": "100"})

    # IMPLIED 索引不写长度前缀,直接是 ASCII 49 48 48
    assert result == "1.3.6.1.6.3.18.1.1.1.2.49.48.48"


def test_string_index_text_input_still_encoded(community_builder):
    """非数字字符串索引导向保持原行为(回归保护)。"""
    node = _find(community_builder._root, "1.3.6.1.6.3.18.1.1.1.2")
    result = community_builder.build(node, {"snmpCommunityIndex": "public"})
    assert result == "1.3.6.1.6.3.18.1.1.1.2.112.117.98.108.105.99"


def test_looks_integer_known_false_ignores_digits(builder):
    """已知非整数列(is_integer=False)的纯数字输入仍按字符串处理。"""
    spec = IndexSpec(
        column_name="snmpCommunityIndex",
        column_oid="1.3.6.1.6.3.18.1.1.1.1",
        implied=True,
        syntax="SnmpAdminString",
        is_integer=False,
    )
    assert builder._looks_integer(spec, "100") is False
    assert builder._coerce(spec, "100") == "100"


def test_looks_integer_legacy_missing_flag_still_uses_digits(builder):
    """is_integer 缺失(旧数据/None)时保留 isdigit 兜底。"""
    spec = IndexSpec(
        column_name="legacy",
        column_oid="1.3.6.1.2.1.1.1",
        implied=False,
        syntax="DisplayString",
        is_integer=None,  # type: ignore[arg-type]
    )
    assert builder._looks_integer(spec, "100") is True
    assert builder._coerce(spec, "100") == 100


def test_looks_integer_true_column_still_coerces(builder):
    spec = IndexSpec(
        column_name="ifIndex",
        column_oid="1.3.6.1.2.1.2.2.1.1",
        implied=False,
        syntax="InterfaceIndex",
        is_integer=True,
    )
    assert builder._looks_integer(spec, "100") is True
    assert builder._coerce(spec, "100") == 100


# ---- DateAndTime 索引:常见格式归一化 + 范围校验 ----

@pytest.fixture
def datetime_builder(fixtures_mibs_dir, mib_cache_dir):
    parser = MibParser(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
    )
    parser.parse(["TEST-DATETIME-MIB"])
    root = MibTreeBuilder(parser).build()
    return OidBuilder(parser=parser, root=root)


def _datetime_column(builder):
    return _find(builder._root, "1.3.6.1.4.1.99999.1.1.1.2")


def test_datetime_index_local_time(datetime_builder):
    node = _datetime_column(datetime_builder)
    oid = datetime_builder.build(node, {"testDatetimeIndex": "2026-12-08,19:44:43.0"})
    assert oid == "1.3.6.1.4.1.99999.1.1.1.2.8.7.234.12.8.19.44.43.0"


def test_datetime_index_with_timezone(datetime_builder):
    node = _datetime_column(datetime_builder)
    oid = datetime_builder.build(
        node, {"testDatetimeIndex": "2026-12-08 19:44:43.0+08:00"}
    )
    assert oid == "1.3.6.1.4.1.99999.1.1.1.2.11.7.234.12.8.19.44.43.0.43.8.0"


def test_datetime_index_invalid_month_rejected(datetime_builder):
    node = _datetime_column(datetime_builder)
    with pytest.raises(OidBuildError) as excinfo:
        datetime_builder.build(node, {"testDatetimeIndex": "2026-13-08,19:44:43.0"})
    assert "月份" in str(excinfo.value)


def test_datetime_index_validate_returns_friendly_error(datetime_builder):
    node = _datetime_column(datetime_builder)
    errors = datetime_builder.validate(
        node, {"testDatetimeIndex": "2026-12-08,19:44:43.10"}
    )
    assert any("十分之一秒" in error for error in errors)
