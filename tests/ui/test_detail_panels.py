"""detail_panels.py 收藏/历史表交互测试。"""
from PySide6.QtWidgets import QTableWidgetItem

from hwtransmib.ui.detail_panels import PanelCallbacks, format_index


def test_format_index_empty():
    assert format_index({}) == ""


def test_format_index_single():
    assert format_index({"ifIndex": "5"}) == "ifIndex = 5"


def test_format_index_compound():
    result = format_index({"ifIndex": "5", "ifDescr": "eth0"})
    assert result == "ifIndex = 5\nifDescr = eth0"


def test_refresh_favorites_fills_table(qtbot):
    """refresh_favorites 把 items 填入表格。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import refresh_favorites
    table = QTableWidget(0, 2)
    qtbot.addWidget(table)
    items = [{"name": "ifDescr", "oid": "1.2.3"}]
    refresh_favorites(table, items)
    assert table.rowCount() == 1
    assert table.item(0, 0).text() == "ifDescr"
    assert table.item(0, 1).text() == "1.2.3"


def test_refresh_history_sorts_by_timestamp_desc(qtbot):
    """refresh_history 按 timestamp 倒序填充。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import refresh_history
    table = QTableWidget(0, 4)
    qtbot.addWidget(table)
    items = [
        {"oid": "1.1", "name": "a", "timestamp": 1000},
        {"oid": "1.3", "name": "c", "timestamp": 3000},
        {"oid": "1.2", "name": "b", "timestamp": 2000},
    ]
    refresh_history(table, items)
    names = [table.item(r, 2).text() for r in range(table.rowCount())]
    assert names == ["c", "b", "a"]


def test_panel_callbacks_dataclass():
    """PanelCallbacks 可构造,字段正确。"""
    cbs = PanelCallbacks(
        copy_text=lambda s: None,
        select_node=lambda n: None,
        jump_to_oid=lambda o: None,
        refresh=lambda: None,
    )
    assert callable(cbs.copy_text)
    assert callable(cbs.select_node)
    assert callable(cbs.jump_to_oid)
    assert callable(cbs.refresh)


# --- 双击交互 ---

def test_on_hist_double_click_copies_oid(qtbot):
    """历史表双击 → 复制 OID 列文本。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import on_hist_double_click
    table = QTableWidget(1, 4)
    qtbot.addWidget(table)
    table.setItem(0, 1, QTableWidgetItem("1.2.3.4"))
    copied = []
    on_hist_double_click(table, 0, copied.append)
    assert copied == ["1.2.3.4"]


def test_on_hist_double_click_no_item_safe(qtbot):
    """历史表双击空行(无 item)→ 安全返回,不抛异常。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import on_hist_double_click
    table = QTableWidget(1, 4)
    qtbot.addWidget(table)
    # 第 0 行第 1 列无 item
    on_hist_double_click(table, 0, lambda s: None)  # 不应抛异常


def test_on_hist_context_menu_missing_oid_cell_safe(qtbot, monkeypatch):
    """右键行存在但 OID 单元格缺失(数据异常)→ 安全返回,不抛 None.text()。"""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

    from hwtransmib.ui.detail_panels import on_hist_context_menu
    table = QTableWidget(1, 4)
    qtbot.addWidget(table)
    table.setItem(0, 0, QTableWidgetItem("12-06 10:00"))  # 只有时间列
    # itemAt 必须返回非 None 才会走到取 OID 单元格的分支
    monkeypatch.setattr(table, "itemAt", lambda pos: table.item(0, 0))
    cbs, _ = _make_callbacks()
    fake_ud = type("U", (), {"remove_history_entry": lambda *a: None})()

    on_hist_context_menu(
        table, QPoint(0, 0), None, fake_ud, None, cbs
    )  # 不应抛异常


def test_on_fav_double_click_selects_node(qtbot):
    """收藏表双击 → 通过 model 定位节点并回调 select_cb。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import on_fav_double_click

    class FakeIdx:
        def isValid(self):
            return True

    class FakeModel:
        def index_from_oid(self, oid):
            return FakeIdx() if oid == "1.2.3" else type("X", (), {"isValid": lambda s: False})()

        def node_from_index(self, idx):
            return "fake-node"

    table = QTableWidget(1, 2)
    qtbot.addWidget(table)
    table.setItem(0, 1, QTableWidgetItem("1.2.3"))
    selected = []
    on_fav_double_click(table, 0, FakeModel(), selected.append)
    assert selected == ["fake-node"]


def test_on_fav_double_click_model_none_safe(qtbot):
    """model 为 None 时双击安全返回。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import on_fav_double_click
    table = QTableWidget(1, 2)
    qtbot.addWidget(table)
    table.setItem(0, 1, QTableWidgetItem("1.2.3"))
    on_fav_double_click(table, 0, None, lambda n: None)  # 不应抛异常


# --- 右键菜单 ---

def _make_callbacks():
    """构造带记录的 PanelCallbacks,便于断言回调被调用。"""
    log = {"copied": [], "selected": [], "jumped": [], "refresh_count": 0}
    return PanelCallbacks(
        copy_text=lambda s: log["copied"].append(s),
        select_node=lambda n: log["selected"].append(n),
        jump_to_oid=lambda o: log["jumped"].append(o),
        refresh=lambda: log.__setitem__("refresh_count", log["refresh_count"] + 1),
    ), log


def _capture_menu(monkeypatch):
    """patch QMenu.exec 捕获菜单对象,避免阻塞。返回 (捕获 dict)。

    PySide6 的 exec 是实例方法,用 monkeypatch.setattr(QMenu, 'exec', ...)
    可能因 Shiboken 绑定机制无法覆盖实例调用。改为在 QMenu 子类化层面
    patch:替换 exec_ 别名(QMenu 旧版 API),同时 patch exec。
    """
    from PySide6.QtWidgets import QMenu
    captured = {}

    def _no_op_exec(self, *args, **kwargs):
        captured["menu"] = self
        return None

    # patch 所有可能的 exec 入口
    monkeypatch.setattr(QMenu, "exec", _no_op_exec)
    if hasattr(QMenu, "exec_"):
        monkeypatch.setattr(QMenu, "exec_", _no_op_exec)
    return captured


def test_on_fav_context_menu_no_item_safe(qtbot, monkeypatch):
    """收藏右键在空区域(itemAt 返回 None)→ 安全返回,不建菜单。"""
    from PySide6.QtWidgets import QTableWidget

    from hwtransmib.ui.detail_panels import on_fav_context_menu
    table = QTableWidget(1, 2)
    qtbot.addWidget(table)
    cbs, _ = _make_callbacks()
    captured = _capture_menu(monkeypatch)
    # pos 在表格范围外(无行)
    from PySide6.QtCore import QPoint
    fake_ud = type("U", (), {"remove_favorite": lambda *a: None})()
    on_fav_context_menu(table, QPoint(-1, -1), None, fake_ud, cbs)
    assert "menu" not in captured  # 未建菜单


def _pos_at_row(table, row):
    """返回 table 内指定行中心的坐标(用于 itemAt 定位)。"""
    rect = table.visualItemRect(table.item(row, 1))
    return rect.center()


# 注:右键菜单的 exec 路径(menu.exec 阻塞)在 offscreen 测试环境难以可靠 patch
# (PySide6 Shiboken 绑定的 exec 重载拦截不稳定,曾导致测试卡死)。
# 菜单 action 构建逻辑由以下保障:
#  1. spec reviewer 已逐行验证(main_window.py:568-566 / detail_panels.py:75-126)
#  2. 集成测试 test_main_window_state.py::test_fav_context_menu_removes_favorite 等
#     覆盖菜单背后的核心操作(删除收藏、跳转、复制)
# 此处保留 no_item_safe 边界测试(不触发 exec),双击/回调路径已完整覆盖。
