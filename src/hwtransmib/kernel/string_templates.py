"""OctetString 预填模板存储:按列 OID 精确查模板。

模板可来自多个文件(按加载顺序,后加载覆盖先加载):随包分发的公共
模板(kernel/data/templates.json)+ 用户自建模板(paths.data_dir()/templates.json)。
文件缺失/损坏/非 UTF-8 均只跳过该来源,返回已加载的部分,不抛异常。
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


class StringTemplateStore:
    """按列 OID 精确查预填模板(支持多来源覆盖合并)。"""

    def __init__(self, *paths: Path, write_path: Path | None = None) -> None:
        self._paths = [Path(p) for p in paths]
        self._write_path = Path(write_path) if write_path is not None else None
        self._table: dict[str, str] = {}

    def reload(self) -> None:
        """重新读盘按顺序合并所有来源。文件不存在/损坏 → 跳过该来源。"""
        self._table = {}
        for path in self._paths:
            self._table.update(self._read(path))

    @property
    def can_edit(self) -> bool:
        """是否支持写入(需要用户模板文件路径)。"""
        return self._write_path is not None

    def set_template(self, oid: str, template: str) -> None:
        """写入/覆盖用户模板并落盘(原子替换,避免写坏文件)。"""
        if self._write_path is None:
            raise RuntimeError("模板存储为只读,未配置用户模板路径")
        self._table[oid] = template
        self._persist(oid, template)

    def _persist(self, oid: str, template: str) -> None:
        """更新用户模板文件:保留其他条目,同一 OID 覆盖而非重复追加。"""
        assert self._write_path is not None
        entries = self._read_entries(self._write_path)
        for entry in entries:
            if entry.get("oid") == oid:
                entry["template"] = template
                break
        else:
            entries.append({"oid": oid, "template": template})
        payload = {"templates": entries}
        self._write_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            dir=self._write_path.parent, prefix=".templates-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temp_path, self._write_path)
        except BaseException:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise

    @staticmethod
    def _read_entries(path: Path) -> list[dict]:
        """读取原始条目列表(保留顺序,供写入时合并)。"""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, dict):
            return []
        entries = data.get("templates")
        if not isinstance(entries, list):
            return []
        valid = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if not isinstance(entry.get("oid"), str):
                continue
            if not isinstance(entry.get("template"), str):
                continue
            valid.append({"oid": entry["oid"], "template": entry["template"]})
        return valid

    @staticmethod
    def _read(path: Path) -> dict[str, str]:
        """读取单个来源,返回 OID → 模板的映射。任何读取问题返回空表。"""
        table: dict[str, str] = {}
        # 同一文件内重复 OID:后出现的覆盖先出现的(数组写入顺序,后写生效)
        for entry in StringTemplateStore._read_entries(path):
            table[entry["oid"]] = entry["template"]
        return table

    def lookup(self, oid: str) -> str | None:
        """按列 OID 精确查模板;未命中返回 None。"""
        return self._table.get(oid)
