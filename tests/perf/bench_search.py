"""搜索性能基准:真实 MIB + 合成大 MIB,测量单次搜索耗时。

判断是否需要优化(YAGNI):
- 平均 < 50ms:当前可接受,无需优化
- 平均 >= 50ms:需实现预计算/索引

用法:
    uv run python tests/perf/bench_search.py            # 默认 20 万节点
    uv run python tests/perf/bench_search.py --nodes 50000
"""
import argparse
import statistics
import time

from hwtransmib.kernel.mib_parser import MibParser
from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.kernel.search_index import SearchIndex
from hwtransmib.kernel.tree_builder import MibTreeBuilder


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _measure(index: SearchIndex, queries: list[str], rounds: int) -> list[float]:
    timings: list[float] = []
    for query in queries:
        for _ in range(rounds):
            start = time.perf_counter()
            index.search(query)
            timings.append(time.perf_counter() - start)
    return timings


def _report(label: str, node_count: int, timings: list[float]) -> None:
    avg_ms = statistics.mean(timings) * 1000
    p95_ms = sorted(timings)[int(len(timings) * 0.95)] * 1000
    print(f"[{label}] 节点数 {node_count}: 平均 {avg_ms:.2f}ms, P95 {p95_ms:.2f}ms")


def _build_synthetic(node_target: int, width: int = 10) -> MibNode:
    """按层构建约 node_target 个节点的合成树(含 20 倍重复描述)。

    描述故意写长,模拟真实 MIB 的 DESCRIPTION,用于衡量子串搜索的最坏开销。
    """
    root = MibNode(oid="1", name="iso", node_type=NodeType.SUBTREE)
    current = [root]
    total = 1
    depth = 0
    while total < node_target:
        next_level: list[MibNode] = []
        for parent in current:
            for i in range(width):
                node = MibNode(
                    oid=f"{parent.oid}.{i}",
                    name=f"node{depth}_{i}",
                    node_type=NodeType.SUBTREE,
                    parent=parent,
                    description="A long description " * 20,
                )
                parent.children.append(node)
                next_level.append(node)
                total += 1
                if total >= node_target:
                    break
            if total >= node_target:
                break
        current = next_level
        depth += 1
    return root


def _bench_real_mib() -> None:
    parser = MibParser(
        extra_sources=["tests/fixtures/mibs", "src/hwtransmib/kernel/standard_mibs"]
    )
    parser.parse(["IF-MIB"])
    root = MibTreeBuilder(parser).build()
    index = SearchIndex(root)
    node_count = sum(1 for _ in _walk(root))

    queries = ["if", "Descr", "2.2.1.2", "table", "interface", "MIB", "zzzzzz"]
    _report("真实 IF-MIB", node_count, _measure(index, queries, rounds=100))


def _bench_synthetic(node_target: int) -> None:
    root = _build_synthetic(node_target)
    index = SearchIndex(root)
    node_count = sum(1 for _ in _walk(root))

    # 有大量命中(提前截断) + 无命中(全量扫描最坏情况)
    queries = ["node1", "description", "zzzzzz", "not-present-anywhere"]
    timings = _measure(index, queries, rounds=10)
    _report("合成大 MIB", node_count, timings)

    avg_ms = statistics.mean(timings) * 1000
    if avg_ms < 50:
        print("结论: 平均 <50ms,当前搜索性能可接受(继续 YAGNI)")
    else:
        print("结论: 平均 >=50ms,建议预计算小写字段或引入索引")


def main() -> None:
    parser = argparse.ArgumentParser(description="搜索性能基准")
    parser.add_argument(
        "--nodes", type=int, default=200_000, help="合成 MIB 节点数(默认 200000)"
    )
    args = parser.parse_args()

    _bench_real_mib()
    _bench_synthetic(args.nodes)


if __name__ == "__main__":
    main()
