"""从 MibParser 构建 OID 驱动的 MibNode 树,推断节点类型与索引定义。

基于 PySnmp 7.1 探测结果:
- 遍历: get_first_node_name / get_next_node_name,从 iso(1) 开始
- 定位节点: get_node_location(oid) → (module, sym, suffix)
- 节点类型: 按 MRO 类名 MibTable/MibTableRow/MibTableColumn/MibScalar
- 索引: row.indexNames → ((implied, module, name), ...)
"""
from __future__ import annotations

import logging
from typing import Any

from pysnmp.smi import error

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import IndexSpec, MibNode, NodeType

logger = logging.getLogger(__name__)

#: _probe 返回的节点属性元组(module, sym, syntax, access, status, desc, units, index_specs)
ProbeResult = tuple[
    str | None,
    Any,
    str | None,
    str | None,
    str | None,
    str | None,
    str | None,
    list[IndexSpec] | None,
]


class MibTreeBuilder:
    """遍历 MibParser 已加载的所有节点,构建 OID 层级树。"""

    def __init__(self, parser: MibParser) -> None:
        self._parser = parser
        # 最近一次 build() 构建的节点总数(含根)。build() 期间更新,供调用方
        # 复用,避免对树再做一次递归计数。
        self.node_count: int = 0

    def build(self) -> MibNode:
        """返回 OID 树根节点(iso / 1)。"""
        root = MibNode(oid="1", name="iso", node_type=NodeType.SUBTREE)
        view = self._parser.view
        node_cache: dict[str, MibNode] = {"1": root}

        # 从 iso(1) 开始遍历所有节点
        oid, label, _ = view.get_first_node_name()
        # 推进到第一个非根节点
        while True:
            try:
                oid, label, _ = view.get_next_node_name(oid)
            except error.SmiError:
                break
            if not self._add_node(oid, label, root, node_cache):
                break
        # 计数含根节点,与原 ImportService._count 语义一致;
        # cache 以 OID 为键,天然排除被跳过的 itu-t(0.x) 与重复 iso(1)。
        self.node_count = len(node_cache)
        return root

    def _add_node(self, oid: tuple[int, ...], label: tuple[str, ...],
                  root: MibNode, cache: dict[str, MibNode]) -> bool:
        """添加一个节点到树。返回 False 表示遍历应停止。"""
        oid_str = ".".join(map(str, oid))
        # 只处理 iso(1) 子树下的节点;iso(1) 自身已经是根,不能再插一层。
        if oid_str == "1" or not oid_str.startswith("1."):
            return True  # 跳过 itu-t(0.x) 与根 iso(1),继续遍历

        name = label[-1] if label else oid_str
        module, sym, syntax, access, status, desc, units, index_specs = (
            self._probe(oid)
        )

        # 找父节点:回溯 OID 直到命中缓存
        parent_oid = ".".join(map(str, oid[:-1]))
        parent = cache.get(parent_oid, root)
        node = MibNode(
            oid=oid_str, name=name, node_type=self._classify(sym),
            syntax=syntax, access=access, status=status, description=desc,
            units=units, parent=parent, module_name=module,
            index_specs=index_specs,
        )
        parent.children.append(node)
        cache[oid_str] = node
        return True

    def _probe(self, oid: tuple[int, ...]) -> ProbeResult:
        """探测节点属性。

        返回 (module, sym_obj, syntax, access, status, desc, units, index_specs)。
        """
        module = None
        sym = None
        syntax = access = status = desc = units = None
        index_specs: list[IndexSpec] | None = None

        try:
            module, sym_name, _ = self._parser.view.get_node_location(oid)
        except error.SmiError:
            logger.debug("探测节点 %s 失败: 无法定位", oid, exc_info=True)
            return module, sym, syntax, access, status, desc, units, index_specs

        if module and sym_name:
            try:
                (sym,) = self._parser.import_symbols(module, sym_name)
                syntax = self._syntax_name(sym)
                access = self._call(sym, "getMaxAccess")
                status = self._call(sym, "getStatus")
                desc = self._call(sym, "getDescription")
                units = self._call(sym, "getUnits")
                index_specs = self._extract_index_specs(sym)
            except error.SmiError:
                logger.debug("探测节点 %s 失败: 导入符号/读取属性异常", oid, exc_info=True)
                pass
        return module, sym, syntax, access, status, desc, units, index_specs

    def _classify(self, sym: Any) -> NodeType:
        """根据 PySnmp 节点对象类名推断 NodeType。"""
        if sym is None:
            return NodeType.SUBTREE
        mro_names = {cls.__name__ for cls in type(sym).__mro__}
        if "MibTable" in mro_names:
            return NodeType.TABLE
        if "MibTableRow" in mro_names:
            return NodeType.ROW
        if "MibTableColumn" in mro_names:
            return NodeType.COLUMN
        if "MibScalar" in mro_names:
            return NodeType.SCALAR
        return NodeType.SUBTREE

    def _syntax_name(self, sym: Any) -> str | None:
        """安全获取 SYNTAX 类型名(用类名,避免 pyasn1 schema 对象的 bool 异常)。"""
        try:
            syn = sym.getSyntax()
        except Exception:
            logger.debug("读取 SYNTAX 失败,返回 None", exc_info=True)
            return None
        if syn is None:
            return None
        # 用类名作为类型标识,避免触发 pyasn1 schema 对象的 __bool__
        return type(syn).__name__

    def _call(self, sym: Any, method: str) -> str | None:
        fn = getattr(sym, method, None)
        if not callable(fn):
            return None
        try:
            value = fn()
        except Exception:
            logger.debug("调用 %s 失败", method, exc_info=True)
            return None
        # pyasn1 对象可能在 str() 时触发异常,用 type 名兜底
        try:
            return str(value)
        except Exception:
            logger.debug("调用 %s 返回值的 str() 失败,回退类名", method, exc_info=True)
            return type(value).__name__

    def _extract_index_specs(self, sym: Any) -> list[IndexSpec] | None:
        """从 ROW 节点提取 INDEX 列定义。仅 MibTableRow 有 indexNames。"""
        index_names = getattr(sym, "indexNames", None)
        if not index_names:
            return None
        specs: list[IndexSpec] = []
        for entry in index_names:
            # indexNames 结构: ((implied, module, name), ...)
            implied, mod, col_name = entry[0], entry[1], entry[2]
            col_oid = self._oid_of_symbol(mod, col_name)
            col_syntax, is_integer, named_values, value_kind = (
                self._syntax_info_of_symbol(mod, col_name)
            )
            specs.append(IndexSpec(
                column_name=col_name, column_oid=col_oid,
                implied=bool(implied), syntax=col_syntax or "INTEGER",
                is_integer=is_integer, named_values=named_values,
                value_kind=value_kind,
            ))
        return specs

    def _syntax_info_of_symbol(
        self, module: str, name: str
    ) -> tuple[str | None, bool, list[tuple[str, int]], str]:
        """返回 (syntax 名, 是否整数类型, 枚举值列表)。

        用 PySnmp syntax 对象的基类链判断整数(准确覆盖 TC 包装类型如
        InetVersion/InterfaceIndex),回退到 syntax 名子串匹配。
        枚举值取自 syntax 对象的 namedValues(如 InetVersion → unknown/ipv4/ipv6)。
        """
        try:
            (sym,) = self._parser.import_symbols(module, name)
            syn = sym.getSyntax()
            syntax_name = type(syn).__name__
            mro_names = [c.__name__ for c in type(syn).__mro__]
            is_integer = any("Integer" in n for n in mro_names)
            named_values = self._extract_named_values(syn)
            # 枚举优先:整数枚举列也是 is_integer=True,先判整数会让
            # value_kind="enum" 永远取不到。
            if named_values:
                value_kind = "enum"
            elif is_integer:
                value_kind = "integer"
            elif "DateAndTime" in mro_names:
                value_kind = "dateandtime"
            else:
                value_kind = "string"
            return syntax_name, is_integer, named_values, value_kind
        except error.SmiError:
            logger.debug("读取符号 %s.%s 的 syntax 信息失败", module, name, exc_info=True)
            return None, False, [], "string"

    def _extract_named_values(self, syn: Any) -> list[tuple[str, int]]:
        """从 syntax 对象提取枚举值 (name, value) 列表;无枚举返回空列表。"""
        nv = getattr(syn, "namedValues", None)
        if nv is None:
            return []
        try:
            items = list(nv.items())
            return [(str(name), int(value)) for name, value in items]
        except Exception:
            logger.debug("解析枚举值失败,按无枚举处理", exc_info=True)
            return []

    def _oid_of_symbol(self, module: str, name: str) -> str:
        try:
            oid, _, _ = self._parser.view.get_node_name((name,), module)
            return ".".join(map(str, oid))
        except error.SmiError:
            logger.debug("解析符号 %s.%s 的 OID 失败", module, name, exc_info=True)
            return ""
