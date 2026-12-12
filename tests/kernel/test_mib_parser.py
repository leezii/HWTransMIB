"""MibParser 测试(封装 PySnmp 7.1)。"""
import pytest

from hwtransmib.kernel.mib_parser import MibParseError, MibParser, ParseResult


@pytest.fixture
def parser(fixtures_mibs_dir, mib_cache_dir):
    return MibParser(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
    )


def test_parse_single_mib(parser):
    result = parser.parse(["IF-MIB"])
    assert isinstance(result, ParseResult)
    assert "IF-MIB" in result.loaded_modules
    assert len(result.errors) == 0


def test_builder_loads_texts(parser):
    """MibBuilder 必须开着 loadTexts,否则所有 DESCRIPTION 都是空串。

    回归点:PySnmp 默认 loadTexts=False,且 add_mib_compiler 会快照该值
    到 PyFileBorrower(genTexts=...),顺序错了之后再也改不回来。
    """
    parser.parse(["IF-MIB"])

    (if_descr,) = parser.import_symbols("IF-MIB", "ifDescr")

    assert if_descr.getDescription(), "ifDescr 的描述为空:loadTexts 未生效"
    assert "manufacturer" in if_descr.getDescription()
    # STATUS 文本块同样由 loadTexts 守卫
    assert if_descr.getStatus() == "current"


def test_get_oid_by_name(parser):
    parser.parse(["IF-MIB"])
    assert parser.get_oid_by_name("ifDescr") == "1.3.6.1.2.1.2.2.1.2"


def test_get_oid_by_name_module_qualified(parser):
    parser.parse(["IF-MIB"])
    assert parser.get_oid_by_name("ifDescr", "IF-MIB") == "1.3.6.1.2.1.2.2.1.2"


def test_get_oid_before_load_raises(parser):
    with pytest.raises(MibParseError):
        parser.get_oid_by_name("ifDescr")


def test_parse_missing_module_reports_error(parser):
    result = parser.parse(["NONEXISTENT-MIB-XYZ"])
    assert "IF-MIB" not in result.loaded_modules
    assert any("NONEXISTENT-MIB-XYZ" in e for e in result.errors)


def test_is_loaded(parser):
    assert parser.is_loaded("IF-MIB") is False
    parser.parse(["IF-MIB"])
    assert parser.is_loaded("IF-MIB") is True


def test_view_property_raises_before_load(parser):
    with pytest.raises(MibParseError):
        _ = parser.view


def test_compile_dir_cleaned_on_close(fixtures_mibs_dir):
    """解析产物临时目录在 close() 后删除,不残留。"""
    from pathlib import Path

    p = MibParser(extra_sources=[str(fixtures_mibs_dir)])
    p.parse(["IF-MIB"])
    d = Path(p._compile_out)
    assert d.is_dir()
    p.close()
    assert not d.exists()


def test_reimport_cleans_previous_parser(fixtures_mibs_dir):
    """同一 ImportService 再次导入时,旧 parser 的临时目录被清理。"""
    from pathlib import Path

    from hwtransmib.services.import_service import ImportService

    svc = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    svc.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    old_dir = Path(svc.get_parser()._compile_out)
    assert old_dir.is_dir()
    svc.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    assert not old_dir.exists()


def test_warm_up_compiler_is_idempotent():
    """预热 PySMI 词法器:首次构建后重复调用直接返回,不抛异常。"""
    from hwtransmib.kernel.mib_parser import warm_up_compiler

    warm_up_compiler()
    warm_up_compiler()
