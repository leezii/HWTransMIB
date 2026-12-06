"""MIB 节点搜索索引:按名称/OID/描述模糊匹配。

不区分大小写的子串匹配。完整 OID 精确命中优先排在首位。
返回 SearchResult(带命中维度),供 UI 显示匹配标签。
"""
from __future__ import annotations

from dataclasses import dataclass

from hwtransmib.kernel.model import MibNode

# 单次搜索最多返回的结果数(UI 超出时提示用户细化关键词)
SEARCH_LIMIT = 100


@dataclass
class SearchResult:
    """搜索结果:节点 + 命中的维度列表。"""
    node: MibNode
    matched: list[str]  # ["name", "oid", "description"] 的子集,按此顺序


class SearchIndex:
    """对所有节点建立索引,支持名称/OID/描述的子串匹配。"""

    def __init__(self, root: MibNode) -> None:
        self._nodes: list[MibNode] = []
        self._collect(root)

    def _collect(self, node: MibNode) -> None:
        self._nodes.append(node)
        for child in node.children:
            self._collect(child)

    def search(self, query: str, limit: int = SEARCH_LIMIT) -> list[SearchResult]:
        """返回匹配结果(含命中维度)。完整 OID 精确匹配优先排在首位。"""
        q = query.strip().lower()
        if not q:
            return []
        raw_query = query.strip()
        exact: list[SearchResult] = []
        partial: list[SearchResult] = []
        for node in self._nodes:
            if node.oid == raw_query:
                exact.append(SearchResult(node, ["oid"]))
                continue
            matched = []
            if q in node.name.lower():
                matched.append("name")
            if q in node.oid.lower():
                matched.append("oid")
            if q in (node.description or "").lower():
                matched.append("description")
            if matched:
                partial.append(SearchResult(node, matched))
            if len(exact) + len(partial) >= limit:
                break
        seen = {r.node.oid for r in exact}
        return exact + [r for r in partial if r.node.oid not in seen]
