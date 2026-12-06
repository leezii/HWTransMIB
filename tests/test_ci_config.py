"""CI 配置守护:测试套件复用、Windows 覆盖、并发与 macOS 签名。

这些是 YAML 配置,不做行为测试,但要求结构不退回"复制一份 job"的老样子
(曾出现 build.yml 整段复制 test.yml,改一处漏一处)。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
REUSABLE = "./.github/workflows/test-suite.yml"


def _read(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def test_reusable_suite_exists_and_covers_windows():
    """测试套件抽成可复用工作流,且包含 Windows 与 Linux 矩阵。"""
    suite = _read("test-suite.yml")

    assert "workflow_call" in suite
    assert "windows-latest" in suite
    assert "ubuntu-latest" in suite
    # Windows 没有 xvfb,测试命令需按平台分流
    assert "runner.os == 'Linux'" in suite


def test_test_workflow_delegates_to_suite():
    """test.yml 只保留触发与并发控制,不再重复实现测试步骤。"""
    text = _read("test.yml")

    assert REUSABLE in text
    assert "concurrency:" in text
    assert "uv run pytest" not in text


def test_build_workflow_reuses_test_suite():
    """build.yml 发布前复用同一套测试(避免两处同时改漏)。"""
    text = _read("build.yml")

    assert REUSABLE in text
    assert "needs: test" in text
    assert "concurrency:" in text
    # 发布流程不应被新 push 取消
    assert "cancel-in-progress: false" in text


def test_macos_release_signing_is_optional():
    """macOS 签名/公证步骤存在,但缺少 secrets 时必须自动跳过。"""
    text = _read("build.yml")

    assert "HAS_APPLE_CERT" in text
    assert "MACOS_CERT_P12" in text
    assert "codesign" in text
    assert "notarytool" in text
    # 用 env 标志做门控(GitHub 不允许在 if 里直接读 secrets)
    assert "env.HAS_APPLE_CERT" in text


def test_weekly_schedule_enables_perf_gate():
    """每周定时任务打开 HWTRANMIB_PERF,让性能门禁真正跑起来。"""
    assert "schedule:" in _read("test.yml")
    assert "HWTRANMIB_PERF" in _read("test-suite.yml")


def test_kernel_uses_strict_type_checking():
    """内核先收紧类型检查:无注解函数在 kernel 下应报错。"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert 'module = "hwtransmib.kernel.*"' in pyproject
    assert "disallow_untyped_defs = true" in pyproject


def test_perf_marker_is_registered():
    """pytest 需注册 perf 标记,否则 --strict-markers 下会报错。"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "perf:" in pyproject
