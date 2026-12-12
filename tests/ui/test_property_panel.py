"""PropertyPanel 索引构成显示测试。"""

from hwtransmib.kernel.model import IndexSpec, MibNode, NodeType
from hwtransmib.ui.property_panel import PropertyPanel


def _row_with_index() -> MibNode:
    """构造 ifEntry(ROW)含单列索引 ifIndex。"""
    root = MibNode("1.3.6.1.2.1.2.2.1", "ifEntry", NodeType.ROW,
                   index_specs=[IndexSpec(
                       column_name="ifIndex",
                       column_oid="1.3.6.1.2.1.2.2.1.1",
                       implied=False, syntax="INTEGER",
                   )])
    return root


def _multi_index_row() -> MibNode:
    """构造多列索引 ROW(Integer32 + IpAddress)。"""
    return MibNode("1.3.6.1.2.1.4.22.1", "ipNetToMediaEntry", NodeType.ROW,
                   index_specs=[
                       IndexSpec("ipNetToMediaIfIndex", "1.3.6.1.2.1.4.22.1.1",
                                 implied=False, syntax="Integer32"),
                       IndexSpec("ipNetToMediaNetAddress", "1.3.6.1.2.1.4.22.1.3",
                                 implied=False, syntax="IpAddress"),
                   ])


def _find_row(panel, label: str) -> int:
    """找属性列文本为 label 的行号。"""
    for r in range(panel._table.rowCount()):
        if panel._table.item(r, 0).text() == label:
            return r
    raise AssertionError(f"未找到行: {label}")


def test_row_shows_index_rows(qtbot):
    """ROW 节点显示索引构成行。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.show_node(_row_with_index())
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    assert "索引列 1" in labels


def test_row_index_row_content(qtbot):
    """索引行的值含列名、OID、类型。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.show_node(_row_with_index())
    idx = _find_row(panel, "索引列 1")
    value = panel._table.item(idx, 1).text()
    assert "ifIndex" in value
    assert "1.3.6.1.2.1.2.2.1.1" in value
    assert "INTEGER" in value


def test_multi_index_shows_all_rows(qtbot):
    """多列索引显示多行。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.show_node(_multi_index_row())
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    assert "索引列 1" in labels
    assert "索引列 2" in labels


def test_scalar_has_no_index_rows(qtbot):
    """SCALAR 节点不显示索引行。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.show_node(MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR))
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    assert not any("索引" in label for label in labels)


def test_table_shows_child_row_index(qtbot):
    """TABLE 节点自动取子 ROW 的索引,标注来源。"""
    table = MibNode("1.3.6.1.2.1.2.2", "ifTable", NodeType.TABLE)
    row = MibNode("1.3.6.1.2.1.2.2.1", "ifEntry", NodeType.ROW,
                  parent=table, index_specs=[IndexSpec(
                      "ifIndex", "1.3.6.1.2.1.2.2.1.1", False, "INTEGER")])
    table.children = [row]
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.show_node(table)
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    # 标注来源行
    assert any("索引构成" in label and "ifEntry" in label for label in labels)
    assert "索引列 1" in labels


def test_description_not_in_table(qtbot):
    """DESCRIPTION 不再出现在属性表格的行中。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR,
                   description="A textual description of the entity.")
    panel.show_node(node)
    labels = [panel._table.item(r, 0).text() for r in range(panel._table.rowCount())]
    assert "DESCRIPTION" not in labels


def test_description_in_text_area(qtbot):
    """DESCRIPTION 内容出现在独立文本区。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    desc = "A textual description of the entity."
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, description=desc)
    panel.show_node(node)
    assert desc in panel._desc_view.toPlainText()


def test_description_empty_when_none(qtbot):
    """无 description 时文本区为空。"""
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    node = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR)
    panel.show_node(node)
    assert panel._desc_view.toPlainText() == ""


# ---- 描述区:按内容自适应高度,无描述时隐藏 ----


def _shown_panel(qtbot, width: int = 460, height: int = 620) -> PropertyPanel:
    panel = PropertyPanel()
    qtbot.addWidget(panel)
    panel.resize(width, height)
    panel.show()
    qtbot.waitExposed(panel)
    return panel


def _scalar(description: str | None = None) -> MibNode:
    return MibNode(
        "1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, description=description
    )


def test_description_block_hidden_when_node_has_none(qtbot):
    """节点没有 DESCRIPTION 时,标题和文本框都隐藏,不占高度。"""
    panel = _shown_panel(qtbot)

    panel.show_node(_scalar(None))

    assert panel._desc_view.isHidden()
    assert panel._desc_label.isHidden()


def test_description_block_shown_and_fits_short_text(qtbot):
    """有描述时显示,且高度贴合一行文本而不是撑满整块。"""
    panel = _shown_panel(qtbot)

    panel.show_node(_scalar("A textual description of the entity."))

    assert panel._desc_view.isVisible()
    assert panel._desc_label.isVisible()
    assert panel._desc_view.height() < 120


def test_description_height_capped_for_long_text(qtbot):
    """长描述不会无限撑高,超过上限后在框内滚动。"""
    panel = _shown_panel(qtbot)
    long_text = "\n".join(f"line {i}: some description text" for i in range(80))

    panel.show_node(_scalar(long_text))

    assert panel._desc_view.height() <= 220
    assert panel._desc_view.height() >= 80


def test_description_height_reflows_with_width(qtbot):
    """面板变窄后换行变多,描述区高度应随之增加。"""
    panel = _shown_panel(qtbot, width=640)
    text = "This sentence is long enough to wrap several times. " * 8
    panel.show_node(_scalar(text))
    wide_height = panel._desc_view.height()

    panel.resize(320, 620)
    qtbot.wait(50)

    assert panel._desc_view.height() > wide_height


def test_description_hides_after_selecting_node_without_one(qtbot):
    """先看有描述的节点、再选中无描述节点时,描述块要收起来。"""
    panel = _shown_panel(qtbot)
    panel.show_node(_scalar("Some description."))
    assert panel._desc_view.isVisible()

    panel.show_node(_scalar(None))

    assert panel._desc_view.isHidden()
    assert panel._desc_label.isHidden()


def test_description_not_remeasured_when_only_height_changes(qtbot, monkeypatch):
    """只改变高度时不重新排版:拖动窗口纵向缩放应零成本。

    排版是描述区的主要开销,测量结果按 (文本, 宽度) 缓存,宽度不变就复用。
    """
    panel = _shown_panel(qtbot, width=640)
    panel.show_node(_scalar("This sentence is long enough to wrap. " * 6))

    calls: list[int] = []
    original = panel._measure_needed_height

    def counting(width: int) -> float:
        calls.append(width)
        return original(width)

    monkeypatch.setattr(panel, "_measure_needed_height", counting)

    panel.resize(640, 700)
    qtbot.wait(20)

    assert calls == []


def test_very_long_description_measurement_is_truncated(qtbot):
    """超长描述只排版到高度上限所需,不再全文测量,但高度仍停在 220px。"""
    panel = _shown_panel(qtbot)
    panel.show_node(_scalar("A long MIB description sentence. " * 2500))  # ~80KB

    assert panel._desc_view.height() <= 220
    assert panel._desc_view.height() >= 80
    # 全文仍在控件里(用户可滚动查看),只是测量被截断
    assert len(panel._desc_view.toPlainText()) > 80_000
