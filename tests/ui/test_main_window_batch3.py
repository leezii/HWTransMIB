"""第三批 3A:对象释放、搜索提示、导入目录记忆、拖拽导入。

先于实现编写,覆盖:
- 右键菜单/构造对话框关闭后 deleteLater 释放
- 搜索框提示与结果截断提示
- 文件对话框复用上次导入目录
- 拖拽本地 MIB 文件导入
"""
import pytest
from PySide6.QtCore import QMimeData, QPoint, QUrl
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.kernel.search_index import SEARCH_LIMIT, SearchResult
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui import detail_panels as dp
from hwtransmib.ui import main_window as mw
from hwtransmib.ui.main_window import MainWindow

IF_DESCR_OID = "1.3.6.1.2.1.2.2.1.2"


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path):
    def _make():
        imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
        return MainWindow(imp, UserData(base_dir=tmp_path))
    return _make


def _patch_dialog(monkeypatch, paths, record_dirs=None):
    def _dialog(parent, caption, directory, file_filter):
        if record_dirs is not None:
            record_dirs.append(directory)
        return paths, ""

    monkeypatch.setattr(
        mw.QFileDialog, "getOpenFileNames", staticmethod(_dialog)
    )


class _FakeMenu:
    """替代 QMenu,记录动作并标记 deleteLater 是否被调用。"""

    instances: list["_FakeMenu"] = []

    def __init__(self, parent=None):
        self.parent = parent
        self.actions: list = []
        self.deleted = False
        _FakeMenu.instances.append(self)

    def addAction(self, action):
        self.actions.append(action)

    def addSeparator(self):
        pass

    def exec(self, *args, **kwargs):
        return None

    def deleteLater(self):
        self.deleted = True


@pytest.fixture
def fake_menus(monkeypatch):
    _FakeMenu.instances = []
    for module in (mw, dp):
        monkeypatch.setattr(module, "QMenu", _FakeMenu)
    return _FakeMenu


def _callbacks():
    return dp.PanelCallbacks(
        copy_text=lambda s: None,
        select_node=lambda n: None,
        jump_to_oid=lambda o: None,
        refresh=lambda: None,
    )


# ---- 对象释放 ----


def test_fav_context_menu_released(qtbot, monkeypatch, fake_menus):
    table = QTableWidget(1, 2)
    qtbot.addWidget(table)
    table.setItem(0, 1, QTableWidgetItem("1.2.3"))
    monkeypatch.setattr(table, "itemAt", lambda pos: table.item(0, 1))
    fake_ud = type("U", (), {"remove_favorite": lambda *a: None})()

    dp.on_fav_context_menu(table, QPoint(0, 0), None, fake_ud, _callbacks())

    assert fake_menus.instances, "应创建菜单"
    assert fake_menus.instances[-1].deleted, "菜单应在 exec 后 deleteLater"


def test_hist_context_menu_released(qtbot, monkeypatch, fake_menus):
    table = QTableWidget(1, 4)
    qtbot.addWidget(table)
    table.setItem(0, 1, QTableWidgetItem("1.2.3"))
    monkeypatch.setattr(table, "itemAt", lambda pos: table.item(0, 1))
    fake_ud = type("U", (), {"remove_history_entry": lambda *a: None})()

    dp.on_hist_context_menu(
        table, QPoint(0, 0), None, fake_ud, None, _callbacks()
    )

    assert fake_menus.instances[-1].deleted


def test_tree_context_menu_released(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch, fake_menus
):
    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)

    idx = w._model.index_from_oid(IF_DESCR_OID)
    monkeypatch.setattr(w._tree, "indexAt", lambda pos: idx)

    w._on_context_menu(QPoint(0, 0))

    assert fake_menus.instances[-1].deleted


def test_builder_dialog_released(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    class _FakeDialog:
        instances: list = []

        def __init__(self, *args, **kwargs):
            self.deleted = False
            _FakeDialog.instances.append(self)

        def exec(self):
            return 0

        def deleteLater(self):
            self.deleted = True

    monkeypatch.setattr(mw, "OidBuilderDialog", _FakeDialog)

    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)
    node = w._model.node_from_index(w._model.index_from_oid(IF_DESCR_OID))

    w._open_builder(node)

    assert _FakeDialog.instances[-1].deleted


# ---- 搜索提示 ----


def test_search_placeholder_mentions_description(make_window, qtbot):
    w = make_window()
    qtbot.addWidget(w)
    assert "描述" in w._search.placeholderText()


def test_search_shows_truncation_hint(make_window, qtbot, monkeypatch):
    w = make_window()
    qtbot.addWidget(w)
    nodes = [
        MibNode(oid=f"1.3.{i}", name=f"n{i}", node_type=NodeType.SUBTREE)
        for i in range(SEARCH_LIMIT)
    ]

    class _FakeService:
        def search(self, query):
            return [SearchResult(n, ["name"]) for n in nodes]

    w._search_svc = _FakeService()
    w._on_search("n")
    # 搜索已改为线程池异步执行
    qtbot.waitUntil(lambda: w._search_results.count() > 1, timeout=3000)

    last = w._search_results.item(w._search_results.count() - 1)
    assert f"前 {SEARCH_LIMIT} 条" in last.text()


# ---- 导入目录记忆 ----


def test_import_dialog_reuses_last_dir(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    dirs: list[str] = []
    _patch_dialog(
        monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")], record_dirs=dirs
    )
    w = make_window()
    qtbot.addWidget(w)

    w._on_import()
    qtbot.waitUntil(lambda: not w._import_running, timeout=20000)
    w._on_import()
    qtbot.waitUntil(lambda: not w._import_running, timeout=20000)

    assert dirs[0] == ""
    assert dirs[1] == str(fixtures_mibs_dir)


# ---- 拖拽导入 ----


class _FakeDropEvent:
    def __init__(self, urls: list[QUrl]):
        self._mime = QMimeData()
        self._mime.setUrls(urls)
        self.accepted = False

    def mimeData(self):
        return self._mime

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


def test_drag_enter_accepts_local_files(make_window, qtbot, fixtures_mibs_dir):
    w = make_window()
    qtbot.addWidget(w)
    event = _FakeDropEvent([QUrl.fromLocalFile(str(fixtures_mibs_dir / "IF-MIB"))])
    w.dragEnterEvent(event)
    assert event.accepted


def test_drag_enter_ignores_non_local_urls(make_window, qtbot):
    w = make_window()
    qtbot.addWidget(w)
    event = _FakeDropEvent([QUrl("https://example.com/IF-MIB")])
    w.dragEnterEvent(event)
    assert not event.accepted


def test_drop_imports_local_files(make_window, qtbot, fixtures_mibs_dir, monkeypatch):
    captured: list[list[str]] = []
    w = make_window()
    qtbot.addWidget(w)
    monkeypatch.setattr(w, "_import_paths", lambda paths: captured.append(paths))

    event = _FakeDropEvent([
        QUrl.fromLocalFile(str(fixtures_mibs_dir / "IF-MIB")),
        QUrl("https://example.com/ignored"),
    ])
    w.dropEvent(event)

    assert captured == [[str(fixtures_mibs_dir / "IF-MIB")]]
    assert event.accepted
