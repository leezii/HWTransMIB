"""收藏/历史表交互:刷新、双击、右键菜单(无状态函数 + 回调)。

从 main_window 抽出,通过 PanelCallbacks 回调 MainWindow 能力,
不持有状态、不依赖 MainWindow 类(避免循环依赖)。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QTableWidget, QTableWidgetItem

from hwtransmib.kernel.model import MibNode
from hwtransmib.ui.icons import icon


@dataclass
class PanelCallbacks:
    """详情面板交互所需的 MainWindow 回调。"""
    copy_text: Callable[[str], None]
    select_node: Callable[[MibNode], None]
    jump_to_oid: Callable[[str], None]
    refresh: Callable[[], None]


def format_index(values: dict[str, str]) -> str:
    """格式化索引值为多行文本:联合索引每组一行 '节点名 = 值'。

    空索引返回空字符串。用于历史表"索引"列显示。
    """
    if not values:
        return ""
    return "\n".join(f"{k} = {v}" for k, v in values.items())


def refresh_favorites(table: QTableWidget, items: list[dict]) -> None:
    """填充收藏表数据。"""
    table.setRowCount(len(items))
    for r, it in enumerate(items):
        table.setItem(r, 0, QTableWidgetItem(it.get("name", "")))
        table.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))


def refresh_history(table: QTableWidget, items: list[dict]) -> None:
    """填充历史表数据(按 timestamp 倒序)。"""
    items = sorted(items, key=lambda e: e.get("timestamp") or 0, reverse=True)
    table.setRowCount(len(items))
    for r, it in enumerate(items):
        ts = it.get("timestamp")
        time_text = ""
        if ts:
            time_text = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")
        table.setItem(r, 0, QTableWidgetItem(time_text))
        table.setItem(r, 1, QTableWidgetItem(it.get("oid", "")))
        table.setItem(r, 2, QTableWidgetItem(it.get("name", "")))
        table.setItem(r, 3, QTableWidgetItem(format_index(it.get("index_values", {}))))
    table.resizeRowsToContents()


def on_fav_double_click(table: QTableWidget, row: int, model, select_cb) -> None:
    """收藏表双击 → 在树中定位节点。"""
    oid_item = table.item(row, 1)
    if oid_item is None or model is None:
        return
    oid = oid_item.text()
    idx = model.index_from_oid(oid)
    if idx.isValid():
        node = model.node_from_index(idx)
        if node:
            select_cb(node)


def on_fav_context_menu(table: QTableWidget, pos, parent, ud, cbs: PanelCallbacks) -> None:
    """收藏表右键:复制 OID / 取消收藏。"""
    item = table.itemAt(pos)
    if item is None:
        return
    row = item.row()
    oid_item = table.item(row, 1)
    if oid_item is None:
        return
    oid = oid_item.text()
    menu = QMenu(parent)
    copy_act = QAction(icon("copy"), "复制 OID", parent)
    copy_act.triggered.connect(lambda: cbs.copy_text(oid))
    menu.addAction(copy_act)
    menu.addSeparator()

    def _remove_favorite() -> None:
        ud.remove_favorite(oid)
        cbs.refresh()

    remove_act = QAction(icon("star-off"), "取消收藏", parent)
    remove_act.triggered.connect(_remove_favorite)
    menu.addAction(remove_act)
    menu.exec(table.viewport().mapToGlobal(pos))
    menu.deleteLater()


def on_hist_double_click(table: QTableWidget, row: int, copy_cb) -> None:
    """历史表双击 → 复制该项 OID。"""
    oid_item = table.item(row, 1)
    if oid_item is None:
        return
    copy_cb(oid_item.text())


def on_hist_context_menu(table: QTableWidget, pos, parent, ud, model,
                         cbs: PanelCallbacks) -> None:
    """历史表右键:复制 OID / 跳转节点 / 删除。"""
    item = table.itemAt(pos)
    if item is None:
        return
    row = item.row()
    oid_item = table.item(row, 1)
    if oid_item is None:
        return
    oid = oid_item.text()
    menu = QMenu(parent)
    copy_act = QAction(icon("copy"), "复制 OID", parent)
    copy_act.triggered.connect(lambda: cbs.copy_text(oid))
    menu.addAction(copy_act)
    jump_act = QAction("跳转节点", parent)
    if model is not None and model.index_from_oid(oid).isValid():
        jump_act.triggered.connect(lambda: cbs.jump_to_oid(oid))
    else:
        jump_act.setEnabled(False)
    menu.addAction(jump_act)
    menu.addSeparator()

    def _delete_entry() -> None:
        ud.remove_history_entry(oid)
        cbs.refresh()

    del_act = QAction(icon("star-off"), "删除该项", parent)
    del_act.triggered.connect(_delete_entry)
    menu.addAction(del_act)
    menu.exec(table.viewport().mapToGlobal(pos))
    menu.deleteLater()
