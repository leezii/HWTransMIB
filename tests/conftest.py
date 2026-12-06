"""共享 pytest fixture。"""
from pathlib import Path

import pytest

from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui.main_window import MainWindow


@pytest.fixture(scope="session")
def fixtures_mibs_dir() -> Path:
    """测试用真实 MIB 文件目录。"""
    return Path(__file__).parent / "fixtures" / "mibs"


@pytest.fixture(scope="session")
def if_mib_path(fixtures_mibs_dir: Path) -> Path:
    """IF-MIB 文件路径。"""
    return fixtures_mibs_dir / "IF-MIB"


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path):
    """工厂:每次返回新窗口,UserData 指向临时目录。

    此前 5 个 UI 测试文件各写一份,构造参数变化只需改这里。
    """

    def _make():
        imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
        return MainWindow(imp, UserData(base_dir=tmp_path))

    return _make
