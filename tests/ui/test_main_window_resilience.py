"""主窗口健壮性与交互细节回归测试(P0 修复)。

覆盖:
- 收藏/历史表禁用内联编辑(双击只触发跳转/复制)
- 键盘切换树节点时属性面板同步刷新(currentChanged)
- 导入抛异常时弹错误框而非崩溃、树保持空状态
- 启动自动重载抛异常时不阻断启动
"""
import pytest
from PySide6.QtWidgets import QAbstractItemView

from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui import main_window as mw
from hwtransmib.ui.main_window import MainWindow

IF_DESCR_OID = "1.3.6.1.2.1.2.2.1.2"


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path):
    """工厂:每次返回新窗口(UserData 指向临时目录)。"""
    def _make():
        imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
        return MainWindow(imp, UserData(base_dir=tmp_path))
    return _make


def _patch_dialog(monkeypatch, paths):
    monkeypatch.setattr(
        mw.QFileDialog, "getOpenFileNames",
        staticmethod(lambda *a, **k: (paths, "")),
    )


def _patch_critical(monkeypatch):
    calls: list[tuple] = []

    def _critical(parent, title, text):
        calls.append((title, text))
        return 0

    monkeypatch.setattr(mw.QMessageBox, "critical", staticmethod(_critical))
    return calls


def test_favorite_and_history_tables_not_editable(make_window, qtbot):
    """双击收藏/历史行不应进入单元格编辑(默认 EditTriggers 含 DoubleClicked)。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._fav_view.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    assert w._hist_view.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers


def test_current_index_change_updates_property_panel(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    """键盘/程序化切换当前节点 → 属性面板同步更新(不只响应鼠标点击)。"""
    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)

    assert w._model is not None
    idx = w._model.index_from_oid(IF_DESCR_OID)
    assert idx.isValid()
    w._tree.setCurrentIndex(idx)

    assert "ifDescr" in w._property._title.text()


def test_import_exception_shows_error_and_keeps_empty_state(
    make_window, qtbot, monkeypatch
):
    """import_files 抛异常 → 弹错误框,不向上抛,树保持空状态。"""
    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, ["/fake/broken-mib.txt"])
    calls = _patch_critical(monkeypatch)

    def _raise(_paths, **kwargs):
        raise RuntimeError("boom-import")

    monkeypatch.setattr(w._import, "import_files", _raise)

    w._on_import()  # 不应抛异常
    qtbot.waitUntil(lambda: bool(calls), timeout=20000)

    assert calls, "应弹出错误提示"
    title, text = calls[0]
    assert title == "导入失败"
    assert "boom-import" in text
    assert w._model is None
    assert w._tree_stack.currentIndex() == 0


def test_auto_reload_exception_does_not_crash(
    fixtures_mibs_dir, tmp_path, qtbot, monkeypatch
):
    """启动自动重载抛异常 → 窗口仍能构造,状态栏提示失败。"""
    if_mib = str(fixtures_mibs_dir / "IF-MIB")
    ud = UserData(base_dir=tmp_path)
    ud.set_imports([if_mib])
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])

    def _raise(_paths, **kwargs):
        raise RuntimeError("boom-reload")

    monkeypatch.setattr(imp, "import_files", _raise)

    w = MainWindow(imp, ud)  # 不应抛异常
    qtbot.addWidget(w)

    qtbot.waitUntil(lambda: "失败" in w._status.text(), timeout=20000)
    assert w._model is None


# ---- 收藏/复制/跳转/构造 等交互路径 ----


def test_toggle_favorite_adds_then_removes(make_window, qtbot):
    """收藏切换:首次添加,再次取消,状态栏同步。"""
    from hwtransmib.kernel.model import MibNode, NodeType

    w = make_window()
    qtbot.addWidget(w)
    node = MibNode("1.3.6.1", "internet", NodeType.SUBTREE)

    w._toggle_favorite(node)
    assert w._fav_view.rowCount() == 1
    assert "已收藏" in w._status.text()

    w._toggle_favorite(node)
    assert w._fav_view.rowCount() == 0
    assert "已取消收藏" in w._status.text()


def test_copy_text_sets_clipboard_and_status(make_window, qtbot):
    """复制文本:写入剪贴板并提示状态。"""
    from PySide6.QtWidgets import QApplication

    w = make_window()
    qtbot.addWidget(w)

    w._copy_text("1.3.6.1.2.1")

    assert QApplication.clipboard().text() == "1.3.6.1.2.1"
    assert "已复制" in w._status.text()


def test_jump_to_oid_selects_node_after_import(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    """收藏/历史跳转:按 OID 定位并选中树节点、刷新属性面板。"""
    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)

    w._jump_to_oid(IF_DESCR_OID)

    assert w._tree.currentIndex().isValid()
    assert "ifDescr" in w._property._title.text()


def test_open_builder_invokes_dialog(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    """双击/右键构造 OID:为可构造节点打开构造对话框。"""
    opened: list = []

    class _FakeDialog:
        def __init__(self, node, *args, **kwargs):
            opened.append(node)

        def exec(self):
            return 0

        def deleteLater(self):
            return None

    monkeypatch.setattr(mw, "OidBuilderDialog", _FakeDialog)

    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)

    node = w._model.node_from_index(w._model.index_from_oid(IF_DESCR_OID))
    assert node is not None
    w._open_builder(node)

    assert opened == [node]
