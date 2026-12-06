"""导入编排服务:从文件路径解析 MIB,构建树,返回报告。

模块名优先取自文件内 DEFINITIONS 子句(OPTIX-OID-MIB DEFINITIONS ::= BEGIN),
而非文件名 —— 厂商 MIB 的文件名常与其声明的模块名不一致。提取出的模块名与
文件内容一同传给 MibParser,由其通过 CallbackReader 按模块名直接提供内容,
绕开 PySMI FileReader 的文件名匹配。
文件所在目录加入 PySnmp 搜索路径,自动补依赖。
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import MibNode
from hwtransmib.kernel.tree_builder import MibTreeBuilder

#: 进度回调:(已处理序号, 总数, 当前文件路径)
ProgressCallback = Callable[[int, int, str], None]
#: 取消检查:返回 True 表示放弃后续文件
CancelCheck = Callable[[], bool]


@dataclass
class ImportReport:
    """一次导入的结果。"""
    loaded_modules: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    node_count: int = 0


class ImportService:
    """MIB 文件导入服务。"""

    def __init__(self, extra_sources: list[str] | None = None,
                 cache_dir: str | Path | None = None) -> None:
        self._sources = list(extra_sources or [])
        self._cache_dir = cache_dir
        self._parser: MibParser | None = None
        self._root: MibNode | None = None

    def import_files(
        self,
        file_paths: list[str],
        *,
        progress: ProgressCallback | None = None,
        cancelled: CancelCheck | None = None,
    ) -> ImportReport:
        """导入给定文件。

        progress 在每个文件解析前回调 (index, total, path);
        cancelled 返回 True 时停止处理后续文件(已在进行的解析无法中断)。
        """
        report = ImportReport()
        source_dirs: set[str] = set(self._sources)
        module_names: list[str] = []
        # 模块名 -> 文件内容: 让 MibParser 通过 CallbackReader 按模块名直接
        # 提供内容,绕开 PySMI FileReader 的文件名匹配(文件名常≠模块名)。
        module_contents: dict[str, str] = {}
        module_mtimes: dict[str, float] = {}

        existing = [Path(fp) for fp in file_paths if Path(fp).exists()]
        for fp in file_paths:
            if not Path(fp).exists():
                report.errors.append(f"文件不存在: {fp}")

        total = len(existing)
        for index, path in enumerate(existing):
            if cancelled is not None and cancelled():
                report.errors.append("导入已取消")
                break
            if progress is not None:
                progress(index, total, str(path))
            source_dirs.add(str(path.parent))
            name, content, mtime = self._extract_module(path)
            module_names.append(name)
            if content is not None:
                module_contents[name] = content
                if mtime is not None:
                    module_mtimes[name] = mtime

        # 重新导入会替换 parser:先清理旧 parser 的编译临时目录
        if self._parser is not None:
            self._parser.close()
        self._parser = MibParser(
            extra_sources=list(source_dirs),
            user_contents=module_contents,
            cache_dir=self._cache_dir,
            user_mtimes=module_mtimes,
        )
        result = self._parser.parse(module_names)
        report.loaded_modules = result.loaded_modules
        report.errors.extend(result.errors)
        if result.loaded_modules:
            builder = MibTreeBuilder(self._parser)
            self._root = builder.build()
            report.node_count = builder.node_count
        return report

    def get_root(self) -> MibNode:
        if self._root is None:
            raise RuntimeError("尚未导入任何 MIB")
        return self._root

    def get_parser(self) -> MibParser:
        if self._parser is None:
            raise RuntimeError("尚未导入任何 MIB")
        return self._parser

    def _extract_module(
        self, path: Path
    ) -> tuple[str, str | None, float | None]:
        """从文件内容提取 DEFINITIONS 模块名、内容与 mtime。

        优先匹配 `XXX DEFINITIONS ::= BEGIN` 子句(容忍前导注释与空白)。
        提取失败时回退到文件名(去扩展名),并返回 None 内容(由 FileReader
        兜底,行为不劣于改动前)。

        返回 (module_name, content | None, mtime | None)。
        """
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            mtime = path.stat().st_mtime
        except OSError:
            return self._name_from_filename(path), None, None

        # SMIv2 模块头: 模块名(字母数字连字符) + DEFINITIONS ::= BEGIN
        # 文件头常有块注释,故搜索前若干行而非仅首行。
        m = re.search(
            r"^\s*([A-Za-z0-9-]+)\s+DEFINITIONS\s*::=\s*BEGIN",
            text,
            flags=re.MULTILINE,
        )
        if m:
            return m.group(1), text, mtime
        return self._name_from_filename(path), None, None

    @staticmethod
    def _name_from_filename(path: Path) -> str:
        """回退: 从文件名提取模块名(去扩展名)。"""
        name = path.name
        name = re.split(r"[.](txt|mib|my)$", name, flags=re.IGNORECASE)[0]
        return name
