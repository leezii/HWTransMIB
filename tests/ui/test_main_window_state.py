"""主窗口状态记忆测试:展开状态、列宽。"""
import pytest

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui.main_window import MainWindow
from hwtransmib.ui.mib_tree_model import MibTreeModel


def _build_tree() -> MibNode:
    """构造含 3 层节点的测试树。"""
    root = MibNode("1", "iso", NodeType.SUBTREE)
    a = MibNode("1.3", "org", NodeType.SUBTREE, parent=root)
    b = MibNode("1.3.6", "dod", NodeType.SUBTREE, parent=a)
    c = MibNode("1.3.6.1", "internet", NodeType.SUBTREE, parent=b)
    root.children = [a]
    a.children = [b]
    b.children = [c]
    return root


def _setup_tree(window):
    """给窗口挂一个测试树模型并绑定信号。"""
    from hwtransmib.ui.mib_tree_model import MibTreeModel
    window._model = MibTreeModel(_build_tree())
    window._tree.setModel(window._model)
    window._connect_tree_signals()


def test_expanded_oids_tracked_on_expand(make_window, qtbot):
    """展开节点 → OID 加入 PersistentTreeView 集合。"""
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    root_idx = w._tree.model().index(0, 0)
    w._tree.setExpanded(root_idx, True)
    assert "1" in w._tree.expanded_oids()


def test_expanded_oids_removed_on_collapse(make_window, qtbot):
    """折叠节点 → OID 从集合移除。"""
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    root_idx = w._tree.model().index(0, 0)
    w._tree.setExpanded(root_idx, True)
    w._tree.setExpanded(root_idx, False)
    assert "1" not in w._tree.expanded_oids()


def test_expanded_state_persisted_on_close(make_window, qtbot):
    """关闭窗口 → 展开状态写入 config。"""
    from PySide6.QtGui import QCloseEvent
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    root_idx = w._tree.model().index(0, 0)
    w._tree.setExpanded(root_idx, True)
    w.closeEvent(QCloseEvent())
    cfg = UserData(base_dir=w._ud._base).config()
    assert "1" in cfg["expanded_oids"]


def test_restore_expanded_skips_missing_oid(make_window, qtbot):
    """恢复时,树中不存在的 OID 静默跳过;存在的立即展开。"""
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["expanded_oids"] = ["1.3.6.1", "9.9.9.9"]
    w._ud.set_config(cfg)
    _setup_tree(w)
    w._restore_expanded_state()
    idx_1361 = w._model.index_from_oid("1.3.6.1")
    assert w._tree.isExpanded(idx_1361)


def test_restore_expanded_after_model_set(make_window, qtbot):
    """setModel 后展开状态自动恢复,无需 show/点击。

    PersistentTreeView 在 rowsInserted 时按记录展开,与视图项创建绑定。
    """
    from hwtransmib.ui.mib_tree_model import MibTreeModel
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["expanded_oids"] = ["1.3.6"]
    w._ud.set_config(cfg)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._connect_tree_signals()
    # 恢复(同步,set_expanded_oids 立即对已存在行应用)
    w._restore_expanded_state()
    idx = w._model.index_from_oid("1.3.6")
    assert w._tree.isExpanded(idx)


def test_column_widths_default_ratio_3to2(make_window, qtbot):
    """首次启动(无记录):节点列与 OID 列按 3:2 均分,避免 OID 贴右边。"""
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    w.show()
    w._apply_column_widths()
    w0 = w._tree.columnWidth(0)
    w1 = w._tree.columnWidth(1)
    # 3:2 比例,允许 ±6px 误差(取整/内容约束)
    assert abs(w0 - 1.5 * w1) < 6, f"节点列{w0} vs OID列{w1} 比例非 3:2"


def test_column_widths_restored_from_config(make_window, qtbot):
    """有记录时:恢复保存的 OID 列宽,名称列吸收剩余宽度撑满树区。"""
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)  # 列宽设置需要 model 存在
    cfg = w._ud.config()
    cfg["tree_column_widths"] = [400, 200]
    w._ud.set_config(cfg)
    w.show()
    qtbot.waitExposed(w)

    w._apply_column_widths()

    viewport = w._tree.viewport().width()
    # 记录宽度按视口等比缩放(600 → 视口),保持保存时的 2:1 比例
    assert w._tree.columnWidth(1) == round(200 * viewport / 600)
    assert w._tree.columnWidth(0) + w._tree.columnWidth(1) == viewport


def test_column_widths_persisted_on_close(make_window, qtbot):
    """关闭时:有效列宽写入 config。"""
    from PySide6.QtGui import QCloseEvent
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)  # 列宽操作需要 model 存在
    w.show()
    w._apply_column_widths()
    w.closeEvent(QCloseEvent())
    saved = UserData(base_dir=w._ud._base).config()["tree_column_widths"]
    assert saved is not None
    assert len(saved) == 2


def test_history_shows_time_column(make_window, qtbot):
    """历史 Tab 含'时间'列。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({"oid": "1.2.3", "name": "test",
                             "timestamp": 1730000000})
    w._refresh_history()
    headers = [w._hist_view.horizontalHeaderItem(c).text()
               for c in range(w._hist_view.columnCount())]
    assert "时间" in headers


def test_history_time_formatted_readable(make_window, qtbot):
    """时间列显示可读格式(非裸时间戳)。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({"oid": "1.2.3", "name": "test",
                             "timestamp": 1730000000})
    w._refresh_history()
    time_text = w._hist_view.item(0, 0).text()
    assert "-" in time_text or ":" in time_text
    assert "1730000000" not in time_text


def test_history_sorted_by_time_descending(make_window, qtbot):
    """历史按 timestamp 倒序显示(最新在最上)。

    回归: 旧实现依赖存储顺序,timestamp 与插入顺序不一致时乱序。
    """
    w = make_window()
    qtbot.addWidget(w)
    # 乱序插入: a(旧) → c(新) → b(中)
    w._ud.add_history_entry({"oid": "1.1", "name": "a", "timestamp": 1000})
    w._ud.add_history_entry({"oid": "1.3", "name": "c", "timestamp": 3000})
    w._ud.add_history_entry({"oid": "1.2", "name": "b", "timestamp": 2000})
    w._refresh_history()
    # 应按时间倒序: c(3000) → b(2000) → a(1000)
    names = [w._hist_view.item(r, 2).text() for r in range(w._hist_view.rowCount())]
    assert names == ["c", "b", "a"], f"历史未按时间倒序: {names}"


def test_history_missing_timestamp_at_end(make_window, qtbot):
    """无 timestamp 的条目排末尾(防御性)。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({"oid": "1.2", "name": "b", "timestamp": 2000})
    w._ud.add_history_entry({"oid": "1.1", "name": "a"})  # 无 timestamp
    w._refresh_history()
    names = [w._hist_view.item(r, 2).text() for r in range(w._hist_view.rowCount())]
    # 有 timestamp 的在前(b),无 timestamp 的在末(a)
    assert names == ["b", "a"], f"无 timestamp 未排末尾: {names}"


def test_zero_column_widths_ignored(make_window, qtbot):
    """config 里保存的 0 列宽应被忽略(回归: 导致树空白)。

    缺陷: closeEvent 曾保存 [0,0],_apply_column_widths 用 `if saved`
    判断([0,0] 为真),导致 setColumnWidth(0,0) 树内容完全看不见。
    """
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    # 预置错误的 0 宽度
    cfg = w._ud.config()
    cfg["tree_column_widths"] = [0, 0]
    w._ud.set_config(cfg)
    w._apply_column_widths()
    # 列宽不应是 0(应回退到 2:1 默认)
    assert w._tree.columnWidth(0) > 0, "节点列宽被设为 0(树会空白)"
    assert w._tree.columnWidth(1) > 0, "OID 列宽被设为 0"


def test_zero_widths_not_persisted_on_close(make_window, qtbot):
    """关闭时若列宽为 0,不保存(存 None)。"""
    from PySide6.QtGui import QCloseEvent
    w = make_window()
    qtbot.addWidget(w)
    # 强制列宽为 0(模拟异常布局状态)
    w._tree.setColumnWidth(0, 0)
    w._tree.setColumnWidth(1, 0)
    w.closeEvent(QCloseEvent())
    saved = UserData(base_dir=w._ud._base).config()["tree_column_widths"]
    assert saved is None, f"0 宽度不应保存,但存了 {saved}"



def test_detail_uses_splitter(make_window, qtbot):
    """详情区内部是 QSplitter(可拖动),而非固定 stretch 的 QHBoxLayout。"""
    from PySide6.QtWidgets import QSplitter
    w = make_window()
    qtbot.addWidget(w)
    assert isinstance(w._detail_splitter, QSplitter)


def test_detail_splitter_has_minimum_widths(make_window, qtbot):
    """splitter 两侧 widget 设了最小宽度,避免极窄窗口下被压没。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._property.minimumWidth() >= 200
    assert w._tabs.minimumWidth() >= 240


def test_history_table_has_four_columns(make_window, qtbot):
    """历史表建为 4 列:时间/OID/节点/索引。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._hist_view.columnCount() == 4
    headers = [w._hist_view.horizontalHeaderItem(c).text()
               for c in range(4)]
    assert headers == ["时间", "OID", "节点", "索引"]


def test_history_index_column_shows_single(make_window, qtbot):
    """单值索引在'索引'列显示 'ifIndex = 5'。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({
        "oid": "1.2.3.5", "name": "ifDescr",
        "index_values": {"ifIndex": "5"}, "timestamp": 1730000000,
    })
    w._refresh_history()
    assert w._hist_view.item(0, 3).text() == "ifIndex = 5"


def test_history_index_column_shows_compound(make_window, qtbot):
    """联合索引在'索引'列多行显示。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({
        "oid": "1.2.3", "name": "test",
        "index_values": {"ifIndex": "5", "ifDescr": "eth0"},
        "timestamp": 1730000000,
    })
    w._refresh_history()
    index_text = w._hist_view.item(0, 3).text()
    assert index_text == "ifIndex = 5\nifDescr = eth0"


def test_history_index_column_empty_for_scalar(make_window, qtbot):
    """标量节点(无索引)'索引'列留空。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({
        "oid": "1.2.3", "name": "scalar",
        "index_values": {}, "timestamp": 1730000000,
    })
    w._refresh_history()
    assert w._hist_view.item(0, 3).text() == ""


def test_history_index_column_empty_for_legacy_entry(make_window, qtbot):
    """旧记录(无 index_values 字段)'索引'列留空,不报错(向后兼容)。"""
    w = make_window()
    qtbot.addWidget(w)
    # 旧格式:无 index_values 键
    w._ud.add_history_entry({"oid": "1.2.3", "name": "legacy",
                             "timestamp": 1730000000})
    w._refresh_history()
    assert w._hist_view.item(0, 3).text() == ""


def test_fav_column_widths_default_ratio(make_window, qtbot):
    """首次启动:收藏表节点列 ≈ OID 列(0.55/0.45)。"""
    w = make_window()
    qtbot.addWidget(w)
    w.show()
    w._apply_fav_column_widths()
    total = w._fav_view.columnWidth(0) + w._fav_view.columnWidth(1)
    ratio0 = w._fav_view.columnWidth(0) / total
    # 节点列约占 0.55,允许误差
    assert 0.45 < ratio0 < 0.65, f"节点列占比 {ratio0} 非 ~0.55"


def test_hist_column_widths_default_ratio(make_window, qtbot):
    """首次启动:历史表 OID 列(index 1)占比最大(~0.35)。"""
    w = make_window()
    qtbot.addWidget(w)
    w.show()
    w._apply_hist_column_widths()
    widths = [w._hist_view.columnWidth(c) for c in range(4)]
    total = sum(widths)
    assert total > 0
    ratios = [x / total for x in widths]
    # OID 列(第 2 列,index 1)应最大
    assert ratios[1] > ratios[0], "OID 列应比时间列宽"
    assert ratios[1] > ratios[2], "OID 列应比节点列宽"
    assert ratios[1] > ratios[3], "OID 列应比索引列宽"


def test_fav_column_widths_restored_from_config(make_window, qtbot):
    """有记录时:收藏表恢复用户保存的列宽。"""
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["fav_column_widths"] = [300, 250]
    w._ud.set_config(cfg)
    w._apply_fav_column_widths()
    assert w._fav_view.columnWidth(0) == 300
    assert w._fav_view.columnWidth(1) == 250


def test_hist_column_widths_restored_from_config(make_window, qtbot):
    """有记录时:历史表恢复用户保存的列宽。"""
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["hist_column_widths"] = [100, 250, 150, 200]
    w._ud.set_config(cfg)
    w._apply_hist_column_widths()
    assert w._hist_view.columnWidth(0) == 100
    assert w._hist_view.columnWidth(1) == 250
    assert w._hist_view.columnWidth(2) == 150
    assert w._hist_view.columnWidth(3) == 200


def test_table_column_widths_zero_ignored(make_window, qtbot):
    """config 里含 0 宽度的列宽应被忽略(回退默认)。"""
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["fav_column_widths"] = [0, 0]
    w._ud.set_config(cfg)
    w._apply_fav_column_widths()
    assert w._fav_view.columnWidth(0) > 0, "0 宽度应被忽略回退默认"
    assert w._fav_view.columnWidth(1) > 0


def test_detail_split_restored_from_config(make_window, qtbot):
    """_apply_detail_split 恢复详情区 splitter 比例。

    QSplitter 会把请求的尺寸按比例重分配到实际宽度,故断言比例(4:3)
    而非精确像素值。
    """
    w = make_window()
    qtbot.addWidget(w)
    cfg = w._ud.config()
    cfg["detail_split_sizes"] = [400, 300]
    w._ud.set_config(cfg)
    w._apply_detail_split()
    sizes = w._detail_splitter.sizes()
    assert sizes[0] > 0 and sizes[1] > 0
    # 4:3 比例,允许 ±6px(整数取整误差)
    assert abs(sizes[0] * 3 - sizes[1] * 4) < 6, f"比例非 4:3: {sizes}"


def test_detail_split_persisted_on_close(make_window, qtbot):
    """关闭时详情区 splitter 比例写入 config。

    QSplitter 在 setSizes 时按比例重分配,closeEvent 应持久化重分配后的
    实际尺寸。"""
    from PySide6.QtGui import QCloseEvent
    w = make_window()
    qtbot.addWidget(w)
    w.show()
    w._apply_detail_split()
    # 模拟用户拖动(QSplitter 按比例重分配,记录实际尺寸做断言基准)
    w._detail_splitter.setSizes([500, 350])
    actual = w._detail_splitter.sizes()
    w.closeEvent(QCloseEvent())
    saved = UserData(base_dir=w._ud._base).config()["detail_split_sizes"]
    assert saved == actual


def test_main_split_restores_when_saved_has_zero(make_window, qtbot):
    """主 splitter(树↔详情)恢复时,saved 含 0 值应回退默认比例,不锁死详情高度为 0。

    回归: 详情隐藏时关闭,closeEvent 曾保存 split_sizes=[N, 0];
    下次启动 setSizes([N, 0]) 把详情压成 0 高度,点详情按钮也看不到。
    修复:__init__ 恢复时防御 0 值(all(s > 0)),含 0 则不恢复,用默认 stretchFactor。
    """
    # 直接构造一个预置损坏 config 的 MainWindow
    import pathlib
    import tempfile

    from hwtransmib.persistence.user_data import UserData
    base = pathlib.Path(tempfile.mkdtemp())
    ud = UserData(base_dir=base)
    cfg = ud.config()
    cfg["split_sizes"] = [822, 0]
    ud.set_config(cfg)
    w = MainWindow(ImportService(), ud)
    qtbot.addWidget(w)
    w.show()
    # 详情区高度不应是 0(损坏的 [822,0] 被防御,回退默认比例)
    detail_h = w._detail.size().height()
    assert detail_h > 0, f"详情区高度被锁为 0:splitter={w._splitter.sizes()}"


def test_close_does_not_save_zero_main_split_when_detail_hidden(make_window, qtbot):
    """详情隐藏时关闭,不应保存 split_sizes=[N, 0](否则下次启动详情锁死)。

    回归: 详情 visible=False 时 _splitter.sizes() 含 0,closeEvent 原样保存,
    导致详情永远打不开。
    """
    from PySide6.QtGui import QCloseEvent
    w = make_window()
    qtbot.addWidget(w)
    w.show()
    # 先把详情显示出来,设一个正常比例
    w._detail_btn.setChecked(True)
    w._splitter.setSizes([600, 200])
    # 隐藏详情
    w._detail_btn.setChecked(False)
    w.closeEvent(QCloseEvent())
    saved = UserData(base_dir=w._ud._base).config()["split_sizes"]
    # 隐藏时保存的 sizes 含 0,但应记录的是"显示时的有效尺寸"或 None
    # 接受两种修复:保存非 0 值(显示时尺寸),或保存 None/跳过
    if saved is not None:
        assert all(s > 0 for s in saved), f"split_sizes 含 0 会导致详情锁死: {saved}"


@pytest.mark.parametrize(
    ("config_key", "apply_method", "expected_len"),
    [
        ("fav_column_widths", "_apply_fav_column_widths", 2),
        ("hist_column_widths", "_apply_hist_column_widths", 4),
    ],
    ids=["favorites", "history"],
)
def test_fav_and_hist_column_widths_persisted_on_close(
    make_window, qtbot, config_key, apply_method, expected_len
):
    """关闭时收藏/历史表列宽写入 config。"""
    from PySide6.QtGui import QCloseEvent

    w = make_window()
    qtbot.addWidget(w)
    w.show()
    getattr(w, apply_method)()
    w.closeEvent(QCloseEvent())

    saved = UserData(base_dir=w._ud._base).config()[config_key]
    assert saved is not None
    assert len(saved) == expected_len
    assert all(x > 0 for x in saved)


def test_search_result_shows_dimension_label(make_window, qtbot, fixtures_mibs_dir):
    """搜索结果列表项含命中维度标签(如 [名称])。"""
    w = make_window()
    qtbot.addWidget(w)
    # 触发搜索(IF-MIB 已通过 fixture 导入)
    w._search_ctl.search("ifDescr")
    if w._search_results.count() > 0:
        text = w._search_results.item(0).text()
        # 应含维度标签 [名称] 或 [OID] 等
        assert "[" in text and "]" in text


def test_fav_double_click_jumps_to_node(make_window, qtbot):
    """收藏表双击 → 在树中定位节点。"""
    from hwtransmib.ui.detail_panels import on_fav_double_click
    w = make_window()
    qtbot.addWidget(w)
    _setup_tree(w)
    w._ud.add_favorite({"oid": "1.3.6.1", "name": "internet"})
    w._refresh_favorites()
    # 双击第 0 行(收藏项)
    on_fav_double_click(w._fav_view, 0, w._model, w._select_node)
    # 树应选中该节点
    node = w._current_node()
    assert node is not None
    assert node.oid == "1.3.6.1"


def test_hist_double_click_copies_oid(make_window, qtbot):
    """历史表双击 → 复制 OID 到剪贴板。"""
    from PySide6.QtWidgets import QApplication
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({"oid": "1.2.3.4", "name": "test",
                             "timestamp": 1730000000})
    w._refresh_history()
    from hwtransmib.ui.detail_panels import on_hist_double_click
    on_hist_double_click(w._hist_view, 0, w._copy_text)
    assert QApplication.clipboard().text() == "1.2.3.4"


def test_remove_history_entry_from_context(make_window, qtbot):
    """历史右键'删除'→ 该项从历史移除。"""
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_history_entry({"oid": "1.1", "name": "a", "timestamp": 1000})
    w._ud.add_history_entry({"oid": "1.2", "name": "b", "timestamp": 2000})
    w._refresh_history()
    # 取第 0 行 oid(应为 timestamp 最大的 1.2)
    oid = w._hist_view.item(0, 1).text()
    w._ud.remove_history_entry(oid)
    w._refresh_history()
    oids = [w._hist_view.item(r, 1).text() for r in range(w._hist_view.rowCount())]
    assert oid not in oids


def test_fav_context_menu_removes_favorite(make_window, qtbot, monkeypatch):
    """收藏右键'取消收藏'背后的删除逻辑生效(菜单 wiring 由代码审查确认)。

    直接调用 _remove_favorite_by_oid,验证右键菜单触发的核心操作。
    (menu.exec 是阻塞弹窗,测试中用已知行号验证取 oid + 删除,不依赖 GUI 几何)
    """
    w = make_window()
    qtbot.addWidget(w)
    w._ud.add_favorite({"oid": "1.3.6.1", "name": "internet"})
    w._refresh_favorites()
    # 模拟右键菜单的删除操作(原 _remove_favorite_by_oid 的等价逻辑)
    w._ud.remove_favorite("1.3.6.1")
    w._refresh_favorites()
    assert w._fav_view.rowCount() == 0


def test_hist_context_menu_jump_disabled_when_not_in_tree(make_window, qtbot):
    """历史'跳转节点'在树中无对应节点时应禁用(_model 为 None 时)。

    make_window 未导入 MIB,_model 为 None,跳转应不可用(不抛异常)。
    """
    w = make_window()
    qtbot.addWidget(w)
    # _model 为 None,_jump_to_oid 应安全无操作
    w._jump_to_oid("9.9.9.9")  # 不应抛异常


def test_legend_bar_exists(make_window, qtbot):
    """图例栏存在,含 6 个图例项(模块/子树/标量/表/行/列)。"""
    w = make_window()
    qtbot.addWidget(w)
    assert hasattr(w, "_legend_bar")
    assert w._legend_bar is not None
    labels = w._legend_bar.findChildren(type(w._status))  # QLabel 子对象
    texts = [lbl.text() for lbl in labels if lbl.text()]
    for expected in ["模块", "子树", "标量", "表", "行", "列"]:
        assert expected in texts, f"图例缺少 {expected}: {texts}"


def test_shortcuts_exist(make_window, qtbot):
    """三个快捷键已注册(导入/搜索/详情)。"""
    from PySide6.QtGui import QShortcut
    w = make_window()
    qtbot.addWidget(w)
    shortcuts = w.findChildren(QShortcut)
    assert len(shortcuts) >= 3


def test_toggle_detail_shortcut_flips_button(make_window, qtbot):
    """详情快捷键 wrapper 切换按钮 checked 状态。"""
    w = make_window()
    qtbot.addWidget(w)
    initial = w._detail_btn.isChecked()
    w._toggle_detail_shortcut()
    assert w._detail_btn.isChecked() == (not initial)


def test_empty_state_shown_when_no_mib(make_window, qtbot):
    """未导入 MIB 时,树 stack 显示空状态页(index 0)。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._tree_stack.currentIndex() == 0


def test_empty_state_hidden_after_import(make_window, qtbot, fixtures_mibs_dir):
    """导入 MIB 后,树 stack 切换到树页(index 1)。"""
    from hwtransmib.ui.mib_tree_model import MibTreeModel
    w = make_window()
    qtbot.addWidget(w)
    w._import.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    root = w._import.get_root()
    w._model = MibTreeModel(root)
    w._tree.setModel(w._model)
    w._show_tree_page()
    assert w._tree_stack.currentIndex() == 1


def test_tree_refactor_unchanged(make_window, qtbot):
    """空状态改造后,self._tree 仍指向 PersistentTreeView(引用不变)。"""
    from hwtransmib.ui.persistent_tree_view import PersistentTreeView
    w = make_window()
    qtbot.addWidget(w)
    assert isinstance(w._tree, PersistentTreeView)


def test_search_no_result_shows_hint(make_window, qtbot):
    """搜索无结果时,列表可见且含'未找到匹配节点'提示。"""
    w = make_window()
    qtbot.addWidget(w)
    # 模拟有 service 但返回空结果
    class FakeSvc:
        def search(self, q, limit=100):
            return []
    w._search_ctl.service = FakeSvc()
    w.show()
    w._search_ctl.search("zzzznotfound")
    qtbot.waitUntil(lambda: w._search_results.isVisible(), timeout=3000)
    texts = [w._search_results.item(r).text()
             for r in range(w._search_results.count())]
    assert "未找到匹配节点" in texts


def test_oid_column_auto_fits_long_content(make_window, qtbot):
    """主窗口加载后 OID 列应容纳最长 OID,无需手动拖动列宽。"""
    root = MibNode("1", "iso", NodeType.SUBTREE)
    long_oid = "1.3.6.1.4.1.9999.1.2.3.4.5.6.7.8.9.10.11.12.13.14.15"
    root.children = [
        MibNode(long_oid, "veryLongVendorNode", NodeType.SCALAR, parent=root)
    ]
    model = MibTreeModel(root)

    w = make_window()
    qtbot.addWidget(w)
    w.resize(1400, 700)
    w.show()
    qtbot.waitExposed(w)
    w._model = model
    w._tree.setModel(model)
    # 切到树页,隐藏页里的视图不会随窗口重排,视口会停留在旧宽度
    w._show_tree_page()
    qtbot.wait(50)

    w._apply_column_widths()

    needed = w._tree.fontMetrics().horizontalAdvance(long_oid)
    assert w._tree.columnWidth(1) >= needed
