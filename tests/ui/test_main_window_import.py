"""主窗口导入流程测试:_on_import(手动导入)与 _auto_reload_imports(启动重载)。

覆盖此前 main_window.py 最低覆盖的两条核心路径:
- 成功导入 → 装配树模型 + 初始化服务 + 状态栏更新
- 部分失败(有 errors 但有 loaded_modules)→ 仍成功装配
- 全失败(无 loaded_modules)→ 弹警告框,不装配树
- 启动自动重载 → 预置 imports.json 时按记录重新导入
- 启动无记录 → 无操作(空状态保持)

QFileDialog / QMessageBox 用 monkeypatch 替换,避免真实弹窗阻塞。
"""
import pytest

from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.ui.main_window import MainWindow


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path):
    """工厂:返回新窗口,UserData 指向临时目录,ImportService 含 fixture 路径。"""
    def _make():
        imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
        return MainWindow(imp, UserData(base_dir=tmp_path))
    return _make


def _patch_dialog(monkeypatch, paths):
    """替换 QFileDialog.getOpenFileNames 返回给定 paths。"""
    from hwtransmib.ui import main_window as mw
    monkeypatch.setattr(
        mw.QFileDialog, "getOpenFileNames",
        staticmethod(lambda *a, **k: (paths, "")),
    )


def _patch_message_box(monkeypatch):
    """替换 QMessageBox.warning 为无操作,避免阻塞弹窗。记录是否被调用。"""
    from hwtransmib.ui import main_window as mw
    calls: list[tuple] = []

    def _warning(parent, title, text):
        calls.append((title, text))
        return 0

    monkeypatch.setattr(mw.QMessageBox, "warning", staticmethod(_warning))
    return calls


# ---- _on_import:手动导入 ----

def test_on_import_success_assembles_tree(make_window, qtbot, fixtures_mibs_dir, monkeypatch):
    """成功导入 → 树模型装配、服务初始化、imports 持久化、状态栏更新。

    覆盖原 _on_import 主路径(此前未覆盖):_apply_loaded_tree 全流程。
    """
    w = make_window()
    qtbot.addWidget(w)
    if_mib = str(fixtures_mibs_dir / "IF-MIB")
    _patch_dialog(monkeypatch, [if_mib])

    # 初始状态:空状态页 + 无模型
    assert w._tree_stack.currentIndex() == 0
    assert w._model is None

    w._on_import()
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)

    # 导入后:树页 + 模型/服务就绪
    assert w._tree_stack.currentIndex() == 1
    assert w._model is not None
    assert w._oid_svc is not None
    assert w._templates is not None
    assert w._search_svc is not None
    # imports 持久化
    assert if_mib in w._ud.imports()["files"]
    # 状态栏含"已加载"与节点数
    assert "已加载" in w._status.text()
    assert "节点" in w._status.text()


def test_on_import_partial_failure_assembles(make_window, qtbot, fixtures_mibs_dir, monkeypatch):
    """部分文件失败但有成功模块 → 仍装配树,并弹"部分导入失败"警告框。

    混入一个不存在的文件触发 error,但 IF-MIB 仍成功。
    """
    w = make_window()
    qtbot.addWidget(w)
    calls = _patch_message_box(monkeypatch)
    _patch_dialog(
        monkeypatch,
        [str(fixtures_mibs_dir / "IF-MIB"), "/nonexistent/FAKE-MIB.txt"],
    )

    w._on_import()
    qtbot.waitUntil(
        lambda: w._model is not None and any(t == "部分导入失败" for t, _ in calls),
        timeout=20000,
    )

    # IF-MIB 成功 → 树装配
    assert w._model is not None
    assert w._tree_stack.currentIndex() == 1
    # 应弹出"部分导入失败"警告
    assert any("部分导入失败" == title for title, _ in calls)


def test_on_import_all_fail_shows_warning_and_no_tree(make_window, qtbot, monkeypatch):
    """全部失败(无成功模块)→ 弹"导入失败",树保持空状态。

    不存在的文件 + 损坏内容,均无法加载。
    """
    w = make_window()
    qtbot.addWidget(w)
    calls = _patch_message_box(monkeypatch)
    _patch_dialog(monkeypatch, ["/nonexistent/NO-SUCH-MIB.txt"])

    w._on_import()
    qtbot.waitUntil(lambda: bool(calls), timeout=20000)

    # 无成功模块 → 不装配树,保持空状态页
    assert w._model is None
    assert w._tree_stack.currentIndex() == 0
    # 弹"导入失败"
    assert any("导入失败" == title for title, _ in calls)


def test_on_import_cancel_does_nothing(make_window, qtbot, monkeypatch):
    """用户取消文件选择(空 paths)→ 无操作,不报错。"""
    w = make_window()
    qtbot.addWidget(w)
    _patch_dialog(monkeypatch, [])

    before = w._status.text()
    w._on_import()
    assert w._status.text() == before
    assert w._model is None


# ---- _auto_reload_imports:启动自动重载 ----

def test_auto_reload_imports_on_startup(make_window, qtbot, fixtures_mibs_dir, tmp_path):
    """预置 imports.json → 启动时自动重载,树装配,状态栏显示"已重载"。"""
    if_mib = str(fixtures_mibs_dir / "IF-MIB")
    # 预置上次导入记录
    ud = UserData(base_dir=tmp_path)
    ud.set_imports([if_mib])

    w = make_window()
    qtbot.addWidget(w)

    # 自动重载在事件循环中执行(不阻塞窗口构造)
    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)
    assert w._model is not None
    assert w._tree_stack.currentIndex() == 1
    assert "已重载" in w._status.text()
    assert w._search_svc is not None


def test_auto_reload_skips_missing_files(make_window, qtbot, tmp_path):
    """imports.json 记录的文件已不存在 → 静默跳过,保持空状态。"""
    ud = UserData(base_dir=tmp_path)
    ud.set_imports(["/nonexistent/deleted-mib.txt"])

    w = make_window()
    qtbot.addWidget(w)
    qtbot.wait(100)  # 让单次定时器触发

    # 文件不存在 → 无重载,空状态保持
    assert w._model is None
    assert w._tree_stack.currentIndex() == 0


def test_auto_reload_no_records_stays_empty(make_window, qtbot):
    """无 imports 记录 → 启动后保持空状态(不触发导入)。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._model is None
    assert w._tree_stack.currentIndex() == 0


# ---- 内置模板 + 用户模板合并 ----

IF_DESCR_OID = "1.3.6.1.2.1.2.2.1.2"


def _write_templates(path, entries):
    import json

    path.write_text(
        json.dumps({"templates": entries}, ensure_ascii=False), encoding="utf-8"
    )


def _import_if_mib(w, fixtures_mibs_dir, monkeypatch):
    _patch_dialog(monkeypatch, [str(fixtures_mibs_dir / "IF-MIB")])
    w._on_import()
    qtbot_import_done(w)


def test_default_bundled_templates_path_resolved(make_window, qtbot):
    """未显式传入时,默认解析到随包分发的内置模板文件。"""
    w = make_window()
    qtbot.addWidget(w)
    assert w._bundled_templates_path is not None
    assert w._bundled_templates_path.is_file()


def test_builtin_templates_loaded_after_import(
    fixtures_mibs_dir, tmp_path, qtbot, monkeypatch
):
    """导入后内置模板可用(不依赖用户目录是否有文件)。"""
    builtin = tmp_path / "builtin.json"
    _write_templates(builtin, [{"oid": IF_DESCR_OID, "template": "builtin-value"}])
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    w = MainWindow(
        imp,
        UserData(base_dir=tmp_path / "user"),
        bundled_templates_path=builtin,
    )
    qtbot.addWidget(w)

    _import_if_mib(w, fixtures_mibs_dir, monkeypatch)

    assert w._templates is not None
    assert w._templates.lookup(IF_DESCR_OID) == "builtin-value"


def test_user_templates_override_builtin(
    fixtures_mibs_dir, tmp_path, qtbot, monkeypatch
):
    """用户文件同 OID 覆盖内置值,未冲突条目仍合并。"""
    builtin = tmp_path / "builtin.json"
    _write_templates(
        builtin,
        [
            {"oid": IF_DESCR_OID, "template": "builtin-value"},
            {"oid": "9.9.9", "template": "builtin-only"},
        ],
    )
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _write_templates(
        user_dir / "templates.json",
        [{"oid": IF_DESCR_OID, "template": "user-value"}],
    )
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    w = MainWindow(
        imp, UserData(base_dir=user_dir), bundled_templates_path=builtin
    )
    qtbot.addWidget(w)

    _import_if_mib(w, fixtures_mibs_dir, monkeypatch)

    assert w._templates is not None
    assert w._templates.lookup(IF_DESCR_OID) == "user-value"
    assert w._templates.lookup("9.9.9") == "builtin-only"


def test_missing_user_templates_falls_back_to_builtin(
    fixtures_mibs_dir, tmp_path, qtbot, monkeypatch
):
    """用户目录无 templates.json → 仍命中内置值(核心回归点)。"""
    builtin = tmp_path / "builtin.json"
    _write_templates(builtin, [{"oid": IF_DESCR_OID, "template": "builtin-value"}])
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    w = MainWindow(
        imp,
        UserData(base_dir=tmp_path / "user"),
        bundled_templates_path=builtin,
    )
    qtbot.addWidget(w)

    _import_if_mib(w, fixtures_mibs_dir, monkeypatch)

    assert w._templates is not None
    assert w._templates.lookup(IF_DESCR_OID) == "builtin-value"


def qtbot_import_done(window, timeout: int = 20000) -> None:
    """等待窗口当前的异步导入任务结束。"""
    from PySide6.QtTest import QTest

    QTest.qWait(0)
    deadline = timeout
    while window._import_running and deadline > 0:
        QTest.qWait(10)
        deadline -= 10
    assert not window._import_running, "导入任务超时未结束"


# ---- 异步导入 ----

def test_import_runs_off_ui_thread(
    make_window, qtbot, fixtures_mibs_dir, monkeypatch
):
    """导入解析必须在线程池执行,避免大 MIB 包阻塞 UI。"""
    import threading

    w = make_window()
    qtbot.addWidget(w)
    seen: dict[str, object] = {}
    original = w._import.import_files

    def spy(paths, **kwargs):
        seen["thread"] = threading.current_thread()
        return original(paths, **kwargs)

    monkeypatch.setattr(w._import, "import_files", spy)

    w._import_paths([str(fixtures_mibs_dir / "IF-MIB")])

    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)
    assert seen["thread"] is not threading.main_thread()


def test_import_shows_progress_dialog_then_closes(
    make_window, qtbot, fixtures_mibs_dir
):
    """手动导入期间显示进度条,完成后关闭。"""
    w = make_window()
    qtbot.addWidget(w)

    w._import_paths([str(fixtures_mibs_dir / "IF-MIB")])

    assert w._import_progress_dialog is not None, "导入开始后应出现进度条"
    qtbot.waitUntil(lambda: w._import_progress_dialog is None, timeout=20000)
    assert w._model is not None


def test_cancelled_import_reports_status(make_window, qtbot):
    """取消后的导入结果不再弹错误框,状态栏提示已取消。"""
    from hwtransmib.services.import_service import ImportReport

    w = make_window()
    qtbot.addWidget(w)
    ctl = w._import_ctl
    ctl._running = True
    ctl._auto = False
    ctl._cancel_event.set()

    ctl._on_finished(ImportReport(errors=["导入已取消"]))

    assert "已取消导入" in w._status.text()
    assert not ctl.running


def test_startup_reload_is_deferred(fixtures_mibs_dir, tmp_path, qtbot):
    """构造窗口时不应同步解析 MIB(回重载放到事件循环之后)。"""
    from hwtransmib.ui.main_window import MainWindow as _MW

    if_mib = str(fixtures_mibs_dir / "IF-MIB")
    ud = UserData(base_dir=tmp_path)
    ud.set_imports([if_mib])
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])

    w = _MW(imp, ud)
    qtbot.addWidget(w)

    # 构造期间不得同步完成解析
    assert w._model is None

    qtbot.waitUntil(lambda: w._model is not None, timeout=20000)
