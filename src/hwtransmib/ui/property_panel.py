"""节点属性面板:键值对表格 + 独立 DESCRIPTION 文本区。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hwtransmib.kernel.model import MibNode, NodeType

_NO_EDIT = ~Qt.ItemFlag.ItemIsEditable
# 描述区高度上限:再长就在框内滚动,避免把属性表挤出面板
_MAX_DESCRIPTION_HEIGHT = 220
_MIN_DESCRIPTION_HEIGHT = 44
# 测量高度时最多排版的字符数。高度有 _MAX_DESCRIPTION_HEIGHT 上限,
# 截断后一旦超过上限就无需再排全文(超长描述从 ~70ms/次降到几 ms)。
_MAX_MEASURED_CHARS = 4000


class PropertyPanel(QWidget):
    """属性表格(不含 DESCRIPTION)+ 下方可滚动 DESCRIPTION 文本区。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self._title = QLabel("属性")
        layout.addWidget(self._title)
        # 属性表格(不含 DESCRIPTION,高度按内容自适应)
        self._table = QTableWidget(0, 2)
        self._table.setAlternatingRowColors(True)
        self._table.setHorizontalHeaderLabels(["属性", "值"])
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self._table.verticalHeader().setVisible(False)
        layout.addWidget(self._table)
        # DESCRIPTION 文本区(等宽字体由全局 QSS 设定);有内容才显示,
        # 高度按文本行数自适应
        self._desc_label = QLabel("描述")
        layout.addWidget(self._desc_label)
        self._desc_view = QPlainTextEdit()
        self._desc_view.setReadOnly(True)
        layout.addWidget(self._desc_view)
        layout.addStretch(1)
        # 测量专用文档,避免每次重排都新建(排版是描述区的主要开销)
        self._measure_doc = QTextDocument()
        self._desc_text = ""
        self._measured_text: str | None = None
        self._measured_width: int | None = None
        self._needed_height: float = 0.0

    def show_node(self, node: MibNode) -> None:
        """填充属性表格(不含 DESCRIPTION),DESCRIPTION 写入文本区。"""
        rows = [
            ("名称", node.name),
            ("完整 OID", node.oid),
            ("类型", node.node_type.value),
            ("SYNTAX", node.syntax or "—"),
            ("MAX-ACCESS", node.access or "—"),
            ("STATUS", node.status or "—"),
            ("UNITS", node.units or "—"),
            ("所属模块", node.module_name or "—"),
            ("可构造 OID", "是" if node.is_constructible else "否"),
            # DESCRIPTION 不在表格,移到文本区
        ]

        # 追加索引构成(ROW 直接取,TABLE 取子 ROW)
        index_specs, source_row = self._resolve_index_specs(node)
        if source_row is not None and source_row is not node:
            rows.append((f"索引构成(来自 {source_row.name})", ""))
        if index_specs:
            for i, spec in enumerate(index_specs, start=1):
                value = f"{spec.column_name} ({spec.column_oid}) · {spec.syntax}"
                if spec.implied:
                    value += " · IMPLIED"
                rows.append((f"索引列 {i}", value))
        elif source_row is not None:
            rows.append(("索引构成", "无"))

        self._title.setText(f"属性 — {node.name}")
        self._table.setRowCount(len(rows))
        for r, (k, v) in enumerate(rows):
            key_item = QTableWidgetItem(k)
            key_item.setFlags(key_item.flags() & _NO_EDIT)
            val_item = QTableWidgetItem(str(v))
            val_item.setFlags(val_item.flags() & _NO_EDIT)
            self._table.setItem(r, 0, key_item)
            self._table.setItem(r, 1, val_item)
        self._table.resizeRowsToContents()
        # DESCRIPTION 写入独立文本区(无描述时整块隐藏)
        self._set_description(node.description or "")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._desc_view.isVisible():
            self._fit_description()

    def _set_description(self, text: str) -> None:
        """显示/隐藏描述块,并让高度贴合内容。"""
        text = text.strip()
        self._desc_text = text
        visible = bool(text)
        self._desc_label.setVisible(visible)
        self._desc_view.setVisible(visible)
        self._desc_view.setPlainText(text)
        if visible:
            self._fit_description()

    def _fit_description(self) -> None:
        """把描述区高度调整到贴合内容,并限制在可用空间内。

        测量结果按 (文本, 宽度) 缓存:拖动窗口只改变高度时直接复用,只有
        宽度或文本变化才重新排版。排版是主要开销(40KB 文本约 17ms),
        而高度上限只有 220px,见 `_measure_needed_height` 的截断策略。
        """
        width = self._text_width()
        if width <= 0:
            return
        font = self._desc_view.font()
        if (
            self._desc_text != self._measured_text
            or width != self._measured_width
            or self._measure_doc.defaultFont() != font
        ):
            self._measure_doc.setDefaultFont(font)
            self._needed_height = self._measure_needed_height(width)
            self._measured_text = self._desc_text
            self._measured_width = width

        reserved = self._table.height() + self._desc_label.height() + 32
        available = max(_MIN_DESCRIPTION_HEIGHT, self.height() - reserved)
        limit = min(_MAX_DESCRIPTION_HEIGHT, available)
        self._desc_view.setFixedHeight(
            max(_MIN_DESCRIPTION_HEIGHT, min(int(self._needed_height), limit))
        )

    def _text_width(self) -> int:
        """可用的文本排版宽度。

        用面板宽度推算:resizeEvent 触发时子控件尚未重排,直接取 viewport
        宽度会拿到旧值,导致换行高度不更新。
        """
        margin = 6 + 6 + self._desc_view.frameWidth() * 2
        width = self.width() - margin
        if width <= 0:
            width = max(self._desc_view.viewport().width(), 160)
        return width

    def _measure_needed_height(self, width: int) -> float:
        """按给定宽度排版,返回文本所需高度(含内边距)。

        QPlainTextEdit 的 document().size() 不随控件宽度换行,所以用独立的
        测量文档按目标宽度排版。高度随文本长度单调递增,而显示高度有
        `_MAX_DESCRIPTION_HEIGHT` 上限,因此超长文本只排前
        `_MAX_MEASURED_CHARS` 个字符:一旦已超过上限即可提前返回。
        """
        document = self._measure_doc
        text = self._desc_text
        document.setPlainText(text[:_MAX_MEASURED_CHARS])
        document.setTextWidth(width)
        needed = document.size().height()
        if needed < _MAX_DESCRIPTION_HEIGHT and len(text) > _MAX_MEASURED_CHARS:
            # 极宽面板下截断部分仍未触顶,只能用全文才能得到真实高度
            document.setPlainText(text)
            document.setTextWidth(width)
            needed = document.size().height()
        return needed + self._desc_view.frameWidth() * 2 + 12

    def _resolve_index_specs(self, node: MibNode):
        """返回 (index_specs, source_row)。

        ROW:直接用 node.index_specs,source_row=node。
        TABLE:取第一个 ROW 子节点的 index_specs,source_row=该子节点。
        其他:返回 (None, None)。
        """
        row = node.row_ancestor()
        if row is None and node.node_type == NodeType.TABLE:
            row = node.first_row_child()
        if row is not None and row.index_specs is not None:
            return row.index_specs, row
        return None, (node if node.node_type == NodeType.TABLE else None)
