"""ImportService 测试:从文件路径解析 MIB 并构建树。"""
from pathlib import Path

import pytest

from hwtransmib.services.import_service import ImportReport, ImportService


@pytest.fixture
def service(fixtures_mibs_dir):
    return ImportService(extra_sources=[str(fixtures_mibs_dir)])


def test_import_returns_report(service, if_mib_path):
    report = service.import_files([str(if_mib_path)])
    assert isinstance(report, ImportReport)
    assert "IF-MIB" in report.loaded_modules
    assert report.node_count > 0


def test_get_root_after_import(service, if_mib_path):
    service.import_files([str(if_mib_path)])
    root = service.get_root()
    assert root.oid == "1"
    assert root.name == "iso"


def test_get_root_before_import_raises(service):
    with pytest.raises(RuntimeError):
        service.get_root()


def test_import_reports_missing_file(service):
    report = service.import_files(["/nonexistent/Fake-MIB"])
    assert report.errors
    assert "IF-MIB" not in report.loaded_modules


def test_get_parser_after_import(service, if_mib_path):
    service.import_files([str(if_mib_path)])
    assert service.get_parser().is_loaded("IF-MIB")


def test_import_multiple_files(service, fixtures_mibs_dir):
    report = service.import_files([
        str(fixtures_mibs_dir / "IF-MIB"),
        str(fixtures_mibs_dir / "SNMPv2-MIB"),
    ])
    assert "IF-MIB" in report.loaded_modules
    assert "SNMPv2-MIB" in report.loaded_modules


def test_import_reports_progress_per_file(service, fixtures_mibs_dir):
    """每个文件解析前回调一次 (index, total, path),供 UI 进度条使用。"""
    events: list[tuple[int, int, str]] = []
    paths = [
        str(fixtures_mibs_dir / "IF-MIB"),
        str(fixtures_mibs_dir / "SNMPv2-MIB"),
    ]

    report = service.import_files(
        paths,
        progress=lambda index, total, name: events.append((index, total, name)),
    )

    assert report.loaded_modules
    assert [(i, t) for i, t, _ in events] == [(0, 2), (1, 2)]
    assert [Path(name).name for _, _, name in events] == ["IF-MIB", "SNMPv2-MIB"]


def test_import_can_be_cancelled_between_files(service, fixtures_mibs_dir):
    """取消后不再解析后续文件,报告里标记取消且无模块加载。"""
    report = service.import_files(
        [str(fixtures_mibs_dir / "IF-MIB")],
        cancelled=lambda: True,
    )

    assert report.loaded_modules == []
    assert any("取消" in error for error in report.errors)


def test_cancel_after_compile_keeps_previous_state(service, if_mib_path):
    """编译完成后取消:丢弃本次结果,保留原有解析器与树。

    取消不能只丢 UI 结果而不回滚后台,否则界面显示旧树、后台却已换成新
    MIB,二者不一致。
    """
    service.import_files([str(if_mib_path)])
    old_parser = service.get_parser()
    old_root = service.get_root()

    prepared = service.prepare([str(if_mib_path)])
    report = service.execute(prepared, cancelled=lambda: True)

    # 编译本身已完成,但结果没有被提交
    assert report.loaded_modules == ["IF-MIB"]
    assert service.get_parser() is old_parser
    assert service.get_root() is old_root


def test_failed_reimport_keeps_previous_state(service, if_mib_path):
    """重新导入全部失败时,上一次成功的解析器与树保持不变。"""
    service.import_files([str(if_mib_path)])
    old_parser = service.get_parser()
    old_root = service.get_root()

    report = service.import_files(["/nonexistent/Fake-MIB"])

    assert report.loaded_modules == []
    assert service.get_parser() is old_parser
    assert service.get_root() is old_root
