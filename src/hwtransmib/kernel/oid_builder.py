"""OID 构造引擎。复用 PySnmp getInstIdFromIndices 的 SNMP 索引编码能力。

基于探测: row.getInstIdFromIndices(5) 返回 (5,),仅索引后缀(不含 column 前缀)。
拼接规则:
- 标量: base_oid + ".0"
- 表列: base_oid + "." + 索引后缀(由 getInstIdFromIndices 按声明顺序编码)
"""
from __future__ import annotations

from typing import Any

from pysnmp.smi import error as smi_error

from hwtransmib.kernel.index_codec import parse_date_and_time
from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import IndexSpec, MibNode, NodeType


class OidBuildError(Exception):
    """OID 构造错误。"""


class OidBuilder:
    """构造完整 OID 访问字符串。"""

    def __init__(self, parser: MibParser, root: MibNode) -> None:
        self._parser = parser
        self._root = root

    def build(self, node: MibNode, index_values: dict[str, str]) -> str:
        """构造并返回完整 OID。校验失败抛 OidBuildError。"""
        errors = self.validate(node, index_values)
        if errors:
            raise OidBuildError("; ".join(errors))

        if node.node_type == NodeType.SCALAR:
            return f"{node.oid}.0"
        if node.node_type == NodeType.COLUMN:
            return self._build_column(node, index_values)
        raise OidBuildError(
            f"节点 {node.name} 不可构造(类型 {node.node_type.value})"
        )

    def validate(self, node: MibNode, index_values: dict[str, str]) -> list[str]:
        """返回校验错误列表(空列表表示通过)。"""
        errors: list[str] = []
        if not node.is_constructible:
            errors.append(f"节点 {node.name} 不可构造")
            return errors

        specs = self._row_index_specs(node)
        for spec in specs:
            raw = (index_values.get(spec.column_name, "") or "").strip()
            if raw == "":
                errors.append(f"索引 {spec.column_name} 未填写")
                continue
            errors.extend(self._validate_value(spec, raw))
        return errors

    def _build_column(self, node: MibNode, index_values: dict[str, str]) -> str:
        specs = self._row_index_specs(node)
        row_node = self._row_raw_node(node)
        if row_node is None:
            raise OidBuildError(f"找不到节点 {node.name} 所属的表行定义")

        # 按索引列声明顺序构造类型化值
        typed_values = []
        for spec in specs:
            raw = (index_values.get(spec.column_name, "") or "").strip()
            typed_values.append(self._coerce(spec, raw))

        try:
            inst_id = row_node.getInstIdFromIndices(*typed_values)
        except Exception as exc:
            # Exception 兜底:pyasn1 的 PyAsn1Error 是 Exception 直接子类,
            # 不属于 SmiError,TC 包装类型索引输入非法时会抛出。
            # 这里统一转为友好的 OidBuildError,避免应用崩溃。
            raise OidBuildError(f"索引编码失败: {exc}") from exc

        # getInstIdFromIndices 返回纯索引后缀(不含 column 前缀)
        suffix = ".".join(map(str, tuple(inst_id)))
        return f"{node.oid}.{suffix}" if suffix else node.oid

    def _row_index_specs(self, node: MibNode) -> list[IndexSpec]:
        """所属表行的索引规格(领域逻辑在 MibNode 上,避免多处重复)。"""
        return node.index_specs_of()

    def _row_raw_node(self, node: MibNode) -> Any:
        """返回所属 ROW 的 PySnmp 原生节点对象。"""
        row = node.row_ancestor()
        if row is None or not row.module_name:
            return None
        try:
            (raw,) = self._parser.import_symbols(row.module_name, row.name)
            return raw
        except smi_error.SmiError:
            return None

    @staticmethod
    def _is_date_and_time(spec: IndexSpec) -> bool:
        """是否为 DateAndTime 索引(含厂商基于它的派生 TC)。"""
        return getattr(spec, "value_kind", "string") == "dateandtime" or (
            spec.syntax or ""
        ) == "DateAndTime"

    def _is_enum_name(self, spec: IndexSpec, raw: str) -> bool:
        """raw 是否为该列的合法枚举名(仅对带枚举列有效)。"""
        if not spec.named_values:
            return False
        return any(name == raw for name, _ in spec.named_values)

    def _looks_integer(self, spec: IndexSpec, raw: str) -> bool:
        """判断索引列是否应为整数。

        优先用 IndexSpec.is_integer(基于 PySnmp 基类链,准确覆盖 TC 包装
        类型如 InetVersion/InterfaceIndex)。is_integer 为 False 表示已确定
        是非整数列(如 DisplayString),此时纯数字输入也必须按字符串编码;
        只有 is_integer 缺失(旧数据)时才用 syntax 名与输入形态兜底。
        """
        is_integer = getattr(spec, "is_integer", None)
        if is_integer is True:
            return True
        if is_integer is False:
            return False
        # 兜底:is_integer 未填充的旧数据
        syntax = (spec.syntax or "").upper()
        if "INT" in syntax or "INTEGER" in syntax:
            return True
        return raw.lstrip("-").isdigit()

    def _coerce(self, spec: IndexSpec, raw: str) -> str | int | bytes:
        """将字符串输入转为 PySnmp 期望的索引值类型。

        带枚举的列:枚举名原样返回字符串(PySnmp getInstIdFromIndices 接受枚举名);
        其余按整数处理。
        """
        if self._is_enum_name(spec, raw):
            return raw  # PySnmp 按枚举名编码为对应整数
        if self._is_date_and_time(spec):
            try:
                return parse_date_and_time(raw)
            except ValueError as exc:
                raise OidBuildError(str(exc)) from None
        if self._looks_integer(spec, raw):
            try:
                return int(raw)
            except ValueError:
                raise OidBuildError(
                    f"{spec.column_name} 需要整数,得到 {raw!r}"
                ) from None
        # 字符串/IP/MAC 直接传字符串,PySnmp 按 INDEX syntax 编码
        return raw

    def _validate_value(self, spec: IndexSpec, raw: str) -> list[str]:
        # 带枚举的列:接受枚举名或在枚举值范围内的数字
        if spec.named_values:
            if self._is_enum_name(spec, raw):
                return []
            if raw.lstrip("-").isdigit():
                valid_nums = {value for _, value in spec.named_values}
                if int(raw) in valid_nums:
                    return []
                return [f"{spec.column_name} 值 {raw!r} 不在枚举值 {sorted(valid_nums)} 内"]
            return [f"{spec.column_name} 需要枚举名或数字,得到 {raw!r}"]
        if self._is_date_and_time(spec):
            try:
                parse_date_and_time(raw)
            except ValueError as exc:
                return [str(exc)]
            return []
        # 无枚举列:保持原整数校验
        if self._looks_integer(spec, raw):
            try:
                int(raw)
            except ValueError:
                return [f"{spec.column_name} 需要整数,得到 {raw!r}"]
        return []
