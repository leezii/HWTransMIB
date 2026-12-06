"""OctetString 预填模板存储:按列 OID 精确查模板。

模板可来自多个文件(按加载顺序,后加载覆盖先加载):随包分发的公共
模板(kernel/data/templates.json)+ 用户自建模板(paths.data_dir()/templates.json)。
文件缺失/损坏/非 UTF-8 均只跳过该来源,返回已加载的部分,不抛异常。
"""
from __future__ import annotations

import json
from pathlib import Path


class StringTemplateStore:
    """按列 OID 精确查预填模板(支持多来源覆盖合并)。"""

    def __init__(self, *paths: Path) -> None:
        self._paths = [Path(p) for p in paths]
        self._table: dict[str, str] = {}

    def reload(self) -> None:
        """重新读盘按顺序合并所有来源。文件不存在/损坏 → 跳过该来源。"""
        self._table = {}
        for path in self._paths:
            self._table.update(self._read(path))

    @staticmethod
    def _read(path: Path) -> dict[str, str]:
        """读取单个来源,返回 OID → 模板的映射。任何读取问题返回空表。"""
        try:
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
        except (OSError, ValueError):
            # OSError: 文件缺失/不可读;ValueError: JSON 非法或非 UTF-8
            # (UnicodeDecodeError/JSONDecodeError 均为 ValueError 子类)。
            # 模板是辅助资源,任何读取问题都不应阻断主流程。
            return {}
        if not isinstance(data, dict):
            return {}
        table: dict[str, str] = {}
        # 同一文件内重复 OID:后出现的覆盖先出现的(数组写入顺序,后写生效)
        for entry in data.get("templates", []):
            if not isinstance(entry, dict):
                continue
            oid = entry.get("oid")
            template = entry.get("template")
            # 缺 oid 或 template 字段 → 跳过该条
            if not isinstance(oid, str) or not isinstance(template, str):
                continue
            table[oid] = template
        return table

    def lookup(self, oid: str) -> str | None:
        """按列 OID 精确查模板;未命中返回 None。"""
        return self._table.get(oid)
