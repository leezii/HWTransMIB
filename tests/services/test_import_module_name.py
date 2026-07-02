"""模块名解析测试: 导入时应优先使用文件内 DEFINITIONS 定义的模块名,
而非文件名。

复现并锁定缺陷: 厂商 MIB 的文件名常常与其 DEFINITIONS 模块名不一致
(如文件名 optix.mib 实际定义 OPTIX-OID-MIB)。原实现从文件名派生模块名,
且 PySMI FileReader 按模块名匹配磁盘文件,导致这类文件导入失败。
修复:从文件内容提取 DEFINITIONS 模块名,并通过 CallbackReader 按模块名
直接提供内容,绕开文件名匹配;同时保留 FileReader 兜底跨文件依赖。
"""
from pathlib import Path

import pytest

from hwtransmib.services.import_service import ImportService


@pytest.fixture
def fixtures_mibs_dir() -> Path:
    return Path(__file__).parent.parent / "fixtures" / "mibs"


@pytest.fixture
def dep_dir() -> Path:
    return Path(__file__).parent.parent / "fixtures" / "mibs_dep"


def _copy_as(src: Path, dest_dir: Path, new_name: str) -> Path:
    """把 src 复制到 dest_dir 下并改名为 new_name(模拟文件名≠模块名)。"""
    dest = dest_dir / new_name
    dest.write_bytes(src.read_bytes())
    return dest


def test_import_file_with_mismatched_name(tmp_path, fixtures_mibs_dir):
    """文件名(IF-MIB 内容却叫 optix.mib)不等于模块名时仍应加载为 IF-MIB。"""
    mismatched = _copy_as(fixtures_mibs_dir / "IF-MIB", tmp_path, "optix.mib")
    svc = ImportService()
    report = svc.import_files([str(mismatched)])
    assert "IF-MIB" in report.loaded_modules
    assert not report.errors


def test_import_prefers_definitions_over_filename(tmp_path, fixtures_mibs_dir):
    """模块名取自 DEFINITIONS 子句,而非文件名 stem。"""
    mismatched = _copy_as(fixtures_mibs_dir / "IF-MIB", tmp_path, "vendor-x.txt")
    svc = ImportService()
    report = svc.import_files([str(mismatched)])
    assert report.loaded_modules == ["IF-MIB"]


def test_definitions_extraction_handles_leading_comments(tmp_path, fixtures_mibs_dir):
    """文件开头是注释、DEFINITIONS 子句在后,仍能正确提取模块名。"""
    src = (fixtures_mibs_dir / "IF-MIB").read_text()
    # 在开头插入若干注释行,模拟真实厂商 MIB 的文件头
    content = (
        "-- vendor MIB header\n"
        "-- copyright example\n\n"
        + src
    )
    target = tmp_path / "renamed-if.mib"
    target.write_text(content)

    svc = ImportService()
    report = svc.import_files([str(target)])
    assert "IF-MIB" in report.loaded_modules
    assert not report.errors


def test_unparseable_definitions_falls_back_to_filename(tmp_path):
    """无 DEFINITIONS 子句的文件: 回退到文件名,行为不劣于现状。

    这类文件本就不是合法 MIB,加载会在编译阶段失败;此处仅断言
    回退路径不会抛异常,且模块名取自文件名。
    """
    target = tmp_path / "NotAMib.mib"
    target.write_text("this is not a MIB file at all\n")
    svc = ImportService()
    report = svc.import_files([str(target)])
    # 既无 DEFINITIONS,编译必然失败 → 不应加载成功
    assert "NotAMib" not in report.loaded_modules
    assert report.errors  # 有可读错误


def test_cross_file_dependency_with_mismatched_names(tmp_path, dep_dir):
    """两个互相依赖的 MIB 各自改名后导入,依赖仍能解析(双源兜底)。

    MY-CHILD-MIB 依赖 MY-BASE-MIB(同目录)。改名后 CallbackReader
    只命中显式导入的两个文件;依赖解析走 FileReader 用户目录源。
    """
    base = _copy_as(dep_dir / "MY-BASE-MIB", tmp_path, "base-renamed.mib")
    child = _copy_as(dep_dir / "MY-CHILD-MIB", tmp_path, "child-renamed.mib")
    svc = ImportService()
    report = svc.import_files([str(child), str(base)])
    assert "MY-BASE-MIB" in report.loaded_modules
    assert "MY-CHILD-MIB" in report.loaded_modules
    assert not report.errors
    # 跨文件依赖节点可解析: myChildMIB ::= { myBaseMIB 1 }
    root = svc.get_root()
    node = root.find("1.3.6.1.4.1.88888.1")
    assert node is not None
    assert node.name == "myChildMIB"
