"""封装 PySnmp 7.1 MibBuilder/MibViewController,提供 MIB 解析与查询能力。

关键: PySnmp 的 DirMibSource 只加载已编译的 .py 文件,不会自动编译纯文本
MIB 源文件。本模块在 parse() 中先用 PySMI 的 MibCompiler 把纯文本 MIB
(含内置标准 MIB 作依赖)统一编译到输出目录,再加载。

编译方案(基于探测,避开 PyFileBorrower 的 EXTENSION_SUFFIXES 缺陷):
- 把内置标准 MIB 纯文本目录 + 用户 MIB 目录都作为 FileReader source
- 搜索器先查本实例产物目录的持久缓存(mtime 未变则复用),
  StubSearcher 兜底内置基 MIB
- mc.compile(..., genTexts=True) 统一编译标准 + 私有 MIB 及其依赖
- MibBuilder 打开 loadTexts(必须在 add_mib_compiler 之前),否则生成的
  .py 里 DESCRIPTION/STATUS 等文本块不会生效
"""
from __future__ import annotations

import logging
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pysmi import error as pysmi_error
from pysmi.codegen.pysnmp import PySnmpCodeGen
from pysmi.compiler import MibCompiler
from pysmi.mibinfo import MibInfo
from pysmi.parser.smi import parserFactory
from pysmi.reader.callback import CallbackReader
from pysmi.reader.localfile import FileReader
from pysmi.searcher.pyfile import PyFileSearcher
from pysmi.searcher.stub import StubSearcher
from pysmi.writer.pyfile import PyFileWriter
from pysnmp.smi import builder, compiler, error, view


class MibParseError(Exception):
    """MIB 解析相关错误。"""


@dataclass
class ParseResult:
    """一次解析的结果。"""
    loaded_modules: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# 宽松 SMIv2 解析器: 容忍厂商 MIB 的真实世界语法瑕疵。
#   commaAtTheEndOfSequence — 枚举/SEQUENCE 末尾尾随逗号(华为/中兴常见)
#   commaAtTheEndOfImport   — IMPORT 末尾尾随逗号
#   mixOfCommasAndSpaces    — 枚举中逗号与空格混用
# 严格 SMIv2 解析器会拒绝这些瑕疵,导致大量合法厂商 MIB 导入失败。
_RelaxedParser = parserFactory(
    commaAtTheEndOfSequence=True,
    commaAtTheEndOfImport=True,
    mixOfCommasAndSpaces=True,
)


def _bundled_standard_mibs_dir() -> str:
    """随包分发的内置标准 MIB 纯文本目录。

    作为编译依赖来源(SNMPv2-SMI/TC 等),让私有 MIB 的 imports 能解析。
    """
    here = Path(__file__).resolve().parent
    candidate = here / "standard_mibs"
    return str(candidate)


class _ContentsReader(CallbackReader):
    """按模块名提供内存中的 MIB 内容,并保留源文件 mtime。

    PySMI 的 CallbackReader 固定用 time.time() 作为 mtime,会让编译缓存永远
    失效;这里用真实文件 mtime,使 PyFileSearcher 能按 mtime 正确判断复用。
    """

    def __init__(self, contents: dict[str, str],
                 mtimes: dict[str, float]) -> None:
        super().__init__(lambda name, ctx: contents.get(name))
        self._contents = contents
        self._mtimes = mtimes

    def get_data(self, mibname: str, **options: Any) -> tuple[MibInfo, str]:
        res = self._contents.get(mibname)
        if not res:
            raise pysmi_error.PySmiReaderFileNotFoundError(
                mibname=mibname, reader=self
            )
        return (
            MibInfo(
                path="file:///dev/stdin", file="", name=mibname,
                mtime=self._mtimes.get(mibname, 0.0),
            ),
            res,
        )


# PySMI/PLY 首次调用 lex.lex 时会编译一个巨大的主正则;在非主线程里首次
# 编译曾在 CI(Ubuntu + CPython 3.11)触发段错误。这里在主线程预热一次,
# 让后续工作线程直接命中 re 模块的编译缓存。
logger = logging.getLogger(__name__)

_warm_lock = threading.Lock()
_warmed = False
_shared_relaxed: Any = None

# PySMI 的解析器/词法器共享部分全局状态,串行化编译更稳妥。
_compile_lock = threading.Lock()


def warm_up_compiler() -> None:
    """在主线程构造并缓存 PySMI 解析器(幂等,首次约 20ms)。

    PLY 的 lex/yacc 建表依赖模块级全局状态且不是线程安全的;在 worker 里
    首次构造曾于 CI(CPython 3.11)触发段错误。这里在主线程构造两个解析器
    实例并复用:编译用的 _RelaxedParser 与 PySnmp 默认解析器(MibBuilder
    构建时需要)。
    """
    global _warmed, _shared_relaxed
    with _warm_lock:
        if _warmed:
            return
        try:
            _shared_relaxed = _RelaxedParser()
            from pysnmp.smi import builder as pysnmp_builder
            from pysnmp.smi import compiler as pysnmp_compiler

            pysnmp_compiler.add_mib_compiler(pysnmp_builder.MibBuilder())
        except Exception:  # 预热失败不影响真正导入(仍会按原路径重试)
            logger.debug("PySMI 预热失败", exc_info=True)
        _warmed = True


def _relaxed_parser() -> Any:
    """共享的编译解析器(首次调用时构造;调用方需持 _compile_lock)。"""
    global _shared_relaxed
    if _shared_relaxed is None:
        _shared_relaxed = _RelaxedParser()
    return _shared_relaxed


class MibParser:
    """封装 PySnmp 的 MIB 加载与查询。

    extra_sources: MIB 文件搜索目录(用户私有 MIB 目录)。
    user_contents: 模块名 -> 文件内容的映射,用于显式导入的 MIB。这些模块
        通过 CallbackReader 按模块名直接提供内容,绕开 FileReader 的文件名
        匹配(厂商 MIB 文件名常与其 DEFINITIONS 模块名不一致)。依赖与未在
        此映射中的模块仍走 FileReader 兜底。
    cache_dir: 编译产物持久化目录。提供时跨进程复用已编译 .py(PyFileSearcher
        按 mtime 判断是否过期);为 None 时使用一次性临时目录(测试/默认)。
        该目录同时作为 MibBuilder 的搜索源,并接收 PySnmp 运行时编译产物,
        因此不会去读写 ~/.pysnmp/mibs 这类全局目录。
    """

    def __init__(
        self,
        extra_sources: list[str] | None = None,
        user_contents: dict[str, str] | None = None,
        cache_dir: str | Path | None = None,
        user_mtimes: dict[str, float] | None = None,
    ) -> None:
        self._sources = list(extra_sources or [])
        self._user_contents = dict(user_contents or {})
        self._user_mtimes = dict(user_mtimes or {})
        self._view: view.MibViewController | None = None
        self._loaded: set[str] = set()

        # 产物目录必须先确定:它同时会作为 MIB 搜索源(见下面的 add_mib_compiler)。
        if cache_dir is None:
            # 一次性临时目录:持有生命周期,close()/GC 时删除
            self._temp_dir: tempfile.TemporaryDirectory | None = (
                tempfile.TemporaryDirectory(prefix="hwtransmib_compile_")
            )
            self._compile_out = self._temp_dir.name
        else:
            # 持久缓存:目录保留,靠编译产物 mtime 判断复用/重编译
            self._temp_dir = None
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            self._compile_out = str(cache_dir)

        self._builder = builder.MibBuilder()
        # DESCRIPTION/STATUS/UNITS 等文本块在生成的 .py 里由
        # `if mibBuilder.loadTexts:` 守卫,而 PySnmp 默认 loadTexts=False,
        # 于是所有描述在运行时都是空串。必须在此打开,且必须早于
        # add_mib_compiler —— 后者会把当前值快照进 PyFileBorrower(genTexts=...),
        # 之后再改就不生效了。
        self._builder.loadTexts = True
        # destination 指向本实例的产物目录,而不是 PySnmp 默认的
        # ~/.pysnmp/mibs:set_mib_compiler 会把该目录注册成搜索源,且排在
        # 应用缓存之前;那里的 .py 是无文本的旧产物,也不受本项目的缓存
        # 失效管理,会静默遮蔽刚编译出来的版本。
        compiler.add_mib_compiler(self._builder, destination=self._compile_out)

    def parse(self, module_names: list[str]) -> ParseResult:
        """加载给定 MIB 模块(自动编译纯文本源文件 + 按依赖顺序补齐)。

        部分失败不中断。
        """
        result = ParseResult()
        if not module_names:
            return result

        # 1. 先用 PySMI MibCompiler 编译纯文本 MIB(含标准依赖)→ .py
        self._compile_plain_text(module_names, result)

        # 2. 再用 builder 加载编译产物
        for name in module_names:
            try:
                self._builder.load_modules(name)
                self._loaded.add(name)
                result.loaded_modules.append(name)
            except error.MibNotFoundError as exc:
                result.errors.append(f"模块 {name} 未找到(可能依赖缺失): {exc}")
            except error.SmiError as exc:
                result.errors.append(f"模块 {name} 解析失败: {exc}")

        if self._loaded:
            self._view = view.MibViewController(self._builder)
        return result

    def _compile_plain_text(self, module_names: list[str],
                            result: ParseResult) -> None:
        """用 PySMI MibCompiler 编译纯文本 MIB(标准 + 私有)到输出目录。

        显式导入的 MIB 通过 CallbackReader 按模块名直接提供内容,绕开
        FileReader 的文件名匹配(厂商 MIB 文件名常与其 DEFINITIONS 模块名
        不一致)。内置标准 MIB 目录 + 用户目录仍作为 FileReader source,
        让编译器统一编译,私有 MIB 的标准依赖(SNMPv2-SMI 等)与同目录跨文件
        依赖能被解析。避开 PyFileBorrower 的 EXTENSION_SUFFIXES 缺陷。

        compiler 按 self._sources 顺序逐个尝试,故 CallbackReader 在前命中
        显式文件,FileReader 兜底其余依赖。
        """
        out_dir = self._compile_out

        # PySMI 的 PyFileWriter 用 os.rename 落盘,而 Windows 的 rename
        # 不能覆盖已存在文件:缓存过期时写入会抛 FileExistsError,旧 .py
        # 继续被加载(改过的 MIB 永远不更新)。先删过期产物,让写入总是新建。
        self._drop_stale_compiled(module_names)

        # PySMI/PLY 共享全局状态,串行化整个编译过程
        with _compile_lock:
            mc = MibCompiler(_relaxed_parser(), PySnmpCodeGen(), PyFileWriter(out_dir))
            # 显式导入的 MIB: 按模块名提供内容(str),优先命中
            if self._user_contents:
                mc.add_sources(
                    _ContentsReader(self._user_contents, self._user_mtimes)
                )
            # 内置标准 MIB 纯文本目录作依赖来源
            std_dir = _bundled_standard_mibs_dir()
            if Path(std_dir).is_dir():
                mc.add_sources(FileReader(std_dir))
            # 用户私有 MIB 目录(同目录跨文件依赖、extra_sources 兜底)
            for src in self._sources:
                mc.add_sources(FileReader(src))
            # 先查持久缓存(mtime 未变则跳过编译),StubSearcher 兜底强制编译
            mc.add_searchers(PyFileSearcher(out_dir), StubSearcher())

            # genTexts=True:让生成的 .py 带上 setDescription/setStatus 等文本块。
            # 不加则产物永久是无文本版本,loadTexts 打开也没用。
            compiled = mc.compile(*module_names, genTexts=True)
        for name, status in compiled.items():
            status_str = str(status)
            # 仅用户请求的模块失败才记录错误(标准依赖被顺带编译不算)
            if name in module_names and "fail" in status_str.lower():
                err = getattr(status, "error", None)
                result.errors.append(
                    f"模块 {name} 编译失败: {err or status_str}"
                )

        # 产物目录已在 __init__ 经 add_mib_compiler(destination=...) 注册为
        # 搜索源,这里不再重复添加。

    def _drop_stale_compiled(self, module_names: list[str]) -> None:
        """删除比源文件旧的编译产物(含 pyc),规避 Windows rename 限制。"""
        out = Path(self._compile_out)
        pycache = out / "__pycache__"
        for name in module_names:
            source_mtime = self._user_mtimes.get(name)
            if source_mtime is None:
                continue
            py_file = out / f"{name}.py"
            try:
                if not py_file.exists() or py_file.stat().st_mtime >= source_mtime:
                    continue
                py_file.unlink()
                for pyc in pycache.glob(f"{name}.*.pyc"):
                    pyc.unlink()
                logger.debug("已删除过期编译缓存: %s", py_file)
            except OSError:
                logger.debug("清理过期编译缓存失败: %s", py_file, exc_info=True)

    def close(self) -> None:
        """清理一次性编译临时目录(持久缓存目录保留)。"""
        if self._temp_dir is None:
            return
        try:
            self._temp_dir.cleanup()
        except OSError:
            pass

    def is_loaded(self, module_name: str) -> bool:
        return module_name in self._loaded

    @property
    def view(self) -> view.MibViewController:
        if self._view is None:
            raise MibParseError("尚未加载任何 MIB 模块")
        return self._view

    def get_oid_by_name(self, name: str, module: str | None = None) -> str:
        """根据节点名查询完整 OID。

        PySnmp 7.1 get_node_name 签名: get_node_name(nodeName, modName="")。
        nodeName 是名称路径元组,modName 限定模块。
        """
        try:
            oid, _, _ = self.view.get_node_name((name,), module or "")
        except error.SmiError as exc:
            raise MibParseError(f"找不到节点 {name}: {exc}") from exc
        return ".".join(map(str, oid))

    def import_symbols(self, module: str, symbol: str) -> tuple[Any, ...]:
        """导入模块符号(返回 PySnmp 原生节点对象列表)。"""
        return self._builder.import_symbols(module, symbol)

