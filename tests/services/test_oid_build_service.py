"""OidBuildService 测试:构造 + 记录历史。"""
import pytest

from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.services.oid_build_service import OidBuildService


@pytest.fixture
def setup(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    imp = ImportService(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
    )
    imp.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    root = imp.get_root()
    parser = imp.get_parser()
    ud = UserData(base_dir=tmp_path)
    return OidBuildService(parser=parser, root=root, user_data=ud), root, ud


def test_build_records_history(setup):
    svc, root, ud = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr
    oid = svc.build_and_record(node, {"ifIndex": "5"})
    assert oid == "1.3.6.1.2.1.2.2.1.2.5"
    items = ud.history()["items"]
    assert items[0]["oid"] == oid
    assert items[0]["name"] == "ifDescr"


def test_build_scalar(setup):
    svc, root, ud = setup
    node = root.find("1.3.6.1.2.1.2.1")  # ifNumber 标量
    oid = svc.build_and_record(node, {})
    assert oid.endswith(".0")
    assert ud.history()["items"][0]["oid"] == oid


def test_validate_delegates_to_kernel_builder(setup, monkeypatch):
    """行为由 kernel 测试保证;服务层只需确认 validate 确实转发给 OidBuilder。"""
    svc, root, _ = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")
    calls: list[tuple] = []

    def spy(node_, values):
        calls.append((node_, values))
        return []

    monkeypatch.setattr(svc.builder, "validate", spy)

    assert svc.validate(node, {"ifIndex": "5"}) == []
    assert calls and calls[0][0] is node


def test_build_and_record_stores_index_values(setup):
    """构造并记录时,entry 含 index_values 字段且内容正确。"""
    svc, root, ud = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr
    svc.build_and_record(node, {"ifIndex": "5"})
    entry = ud.history()["items"][0]
    assert entry["index_values"] == {"ifIndex": "5"}


def test_build_and_record_scalar_empty_index(setup):
    """标量节点(无索引):index_values 为空 dict。"""
    svc, root, ud = setup
    node = root.find("1.3.6.1.2.1.2.1")  # ifNumber 标量
    svc.build_and_record(node, {})
    entry = ud.history()["items"][0]
    assert entry["index_values"] == {}
