"""detail_panels.py 收藏/历史表交互测试。"""
from hwtransmib.ui.detail_panels import format_index, PanelCallbacks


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
