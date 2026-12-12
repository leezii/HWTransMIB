"""共享 pytest fixture。"""
import pathlib
from pathlib import Path

import pytest

from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui.main_window import MainWindow


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """所有测试隔离真实用户目录。

    `paths.data_dir()` 首次调用会把旧版 `~/.hwtransmib` 迁移到平台数据目录,
    测试若走默认路径就会去复制真实用户数据。这里统一把 `Path.home()`
    指向临时目录。
    """
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))


@pytest.fixture(scope="session")
def fixtures_mibs_dir() -> Path:
    """测试用真实 MIB 文件目录。"""
    return Path(__file__).parent / "fixtures" / "mibs"


@pytest.fixture(scope="session")
def if_mib_path(fixtures_mibs_dir: Path) -> Path:
    """IF-MIB 文件路径。"""
    return fixtures_mibs_dir / "IF-MIB"


@pytest.fixture(scope="session")
def mib_cache_dir(tmp_path_factory):
    """共享编译缓存:同一 MIB 只编译一次,后续走 PyFileSearcher 复用。

    实测单个解析 0.30s → 0.08s,是 setup 时间的主要来源。
    """
    return tmp_path_factory.mktemp("mib-compile-cache")


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    """工厂:每次返回新窗口,UserData 指向临时目录。

    此前 5 个 UI 测试文件各写一份,构造参数变化只需改这里。
    """

    def _make():
        imp = ImportService(
            extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir
        )
        return MainWindow(imp, UserData(base_dir=tmp_path))

    return _make
