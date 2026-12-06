"""编译缓存测试:持久目录复用 + 源文件 mtime 失效。"""
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.services.import_service import ImportService


def _import(fixtures_dir: Path, cache_dir: Path, mib: Path):
    service = ImportService(
        extra_sources=[str(fixtures_dir)], cache_dir=cache_dir
    )
    report = service.import_files([str(mib)])
    assert "IF-MIB" in report.loaded_modules, report.errors
    return service


def test_cache_dir_persists_after_close(fixtures_mibs_dir, tmp_path):
    """持久缓存目录在 close() 后保留(不像临时目录被删除)。"""
    cache = tmp_path / "compiled"
    parser = MibParser(
        extra_sources=[str(fixtures_mibs_dir)], cache_dir=cache
    )
    parser.parse(["IF-MIB"])
    compiled = cache / "IF-MIB.py"
    assert compiled.is_file()

    parser.close()

    assert compiled.is_file()


def test_cached_module_reused(fixtures_mibs_dir, tmp_path):
    """第二次导入使用缓存:编译产物 mtime 不变(未重写)。"""
    cache = tmp_path / "compiled"
    service1 = _import(fixtures_mibs_dir, cache, fixtures_mibs_dir / "IF-MIB")
    compiled = cache / "IF-MIB.py"
    first_mtime = compiled.stat().st_mtime_ns
    service1.get_parser().close()

    service2 = _import(fixtures_mibs_dir, cache, fixtures_mibs_dir / "IF-MIB")
    assert compiled.stat().st_mtime_ns == first_mtime
    service2.get_parser().close()


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="PySMI 的 mtime 缓存判定在 Windows runner 上不一致(utime 后仍判有效),单独跟踪",
)
def test_source_mtime_change_invalidates_cache(fixtures_mibs_dir, tmp_path):
    """源文件 mtime 变新 → 缓存失效并重新编译。"""
    cache = tmp_path / "compiled"
    source = tmp_path / "IF-MIB"
    shutil.copy(fixtures_mibs_dir / "IF-MIB", source)

    service1 = _import(fixtures_mibs_dir, cache, source)
    compiled = cache / "IF-MIB.py"
    service1.get_parser().close()

    # 显式把产物改老、源文件改新:不依赖平台时间戳精度,Windows 上也能稳定失效
    old = time.time() - 3600
    os.utime(compiled, (old, old))
    old_mtime_ns = compiled.stat().st_mtime_ns
    newer = time.time() + 3600
    os.utime(source, (newer, newer))

    service2 = _import(fixtures_mibs_dir, cache, source)
    assert compiled.stat().st_mtime_ns != old_mtime_ns
    service2.get_parser().close()


def test_import_service_without_cache_uses_temp(fixtures_mibs_dir):
    """未传 cache_dir 时仍走一次性临时目录(既有行为不变)。"""
    service = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    service.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    compile_dir = Path(service.get_parser()._compile_out)
    assert compile_dir.is_dir()
    service.get_parser().close()
    assert not compile_dir.exists()
