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


@dataclass
class PreparedImport:
    """导入的"读文件 + 建解析器"阶段产物。

    解析器(PySMI/PLY)的构造必须在调用线程完成:PLY 的 lex/yacc 建表不是
    线程安全的,在后台线程首次构造曾在 CI 上段错误。因此把构造与真正的
    编译/加载拆开:prepare() 在 UI 线程跑,execute() 在线程池跑。
    """

    module_names: list[str]
    report: ImportReport
    parser: MibParser | None = None
    cancelled: bool = False


class ImportService:
    """MIB 文件导入服务。"""

    def __init__(self, extra_sources: list[str] | None = None,
                 cache_dir: str | Path | None = None) -> None:
        self._sources = list(extra_sources or [])
        self._cache_dir = cache_dir
        self._parser: MibParser | None = None
        self._root: MibNode | None = None

    def prepare(
        self,
        file_paths: list[str],
        *,
        progress: ProgressCallback | None = None,
        cancelled: CancelCheck | None = None,
    ) -> PreparedImport:
        """读文件并构造解析器(应在主线程调用)。

        progress 在每个文件读取前回调 (index, total, path);
        cancelled 返回 True 时停止处理后续文件。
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
        was_cancelled = False
        for index, path in enumerate(existing):
            if cancelled is not None and cancelled():
                report.errors.append("导入已取消")
                was_cancelled = True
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

        if was_cancelled:
            return PreparedImport(module_names, report, None, True)

        # 重新导入会替换 parser:先清理旧 parser 的编译临时目录
        if self._parser is not None:
            self._parser.close()
        self._parser = MibParser(
            extra_sources=list(source_dirs),
            user_contents=module_contents,
            cache_dir=self._cache_dir,
            user_mtimes=module_mtimes,
        )
        return PreparedImport(module_names, report, self._parser)

    def execute(self, prepared: PreparedImport) -> ImportReport:
        """编译并装载 MIB(可在线程池执行)。"""
        report = prepared.report
        if prepared.cancelled or prepared.parser is None:
            return report

        result = prepared.parser.parse(prepared.module_names)
        report.loaded_modules = result.loaded_modules
        report.errors.extend(result.errors)
        if result.loaded_modules:
            builder = MibTreeBuilder(prepared.parser)
            self._root = builder.build()
            report.node_count = builder.node_count
        return report

    def import_files(
        self,
        file_paths: list[str],
        *,
        progress: ProgressCallback | None = None,
        cancelled: CancelCheck | None = None,
    ) -> ImportReport:
        """同步导入(同步调用方/测试用):prepare + execute。"""
        prepared = self.prepare(file_paths, progress=progress, cancelled=cancelled)
        return self.execute(prepared)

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
