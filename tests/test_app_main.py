"""应用入口 main() 装配测试(用替身避免真实事件循环)。"""
from pathlib import Path

import hwtransmib.ui.app as app_mod


class _FakeSignal:
    def __init__(self):
        self.connected = []

    def connect(self, callback):
        self.connected.append(callback)


class _FakeHints:
    def __init__(self):
        self.colorSchemeChanged = _FakeSignal()


class _FakeApp:
    def __init__(self, argv):
        self.argv = argv
        self.hints = _FakeHints()
        self.icon = None

    def styleHints(self):
        return self.hints

    def setWindowIcon(self, icon):
        self.icon = icon

    def exec(self):
        return 7


class _FakeWindow:
    instances: list = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.shown = False
        _FakeWindow.instances.append(self)

    def show(self):
        self.shown = True


class _FakeInstance:
    instances: list["_FakeInstance"] = []

    def __init__(self, key: str = "hwtransmib"):
        self.key = key
        self.released = False
        self.acquired = True
        _FakeInstance.instances.append(self)

    def acquire(self) -> bool:
        return self.acquired

    def release(self) -> None:
        self.released = True


def _install_fakes(monkeypatch, icon_path=None):
    _FakeWindow.instances = []
    _FakeInstance.instances = []
    monkeypatch.setattr(app_mod, "QApplication", _FakeApp)
    monkeypatch.setattr(app_mod, "MainWindow", _FakeWindow)
    monkeypatch.setattr(app_mod, "ImportService", lambda **kw: kw)
    monkeypatch.setattr(app_mod, "UserData", lambda: "user-data")
    monkeypatch.setattr(app_mod, "SingleInstance", _FakeInstance)
    monkeypatch.setattr(
        app_mod, "_compile_cache_dir", lambda: Path("/tmp/fake-compiled")
    )
    monkeypatch.setattr(
        app_mod, "setup_logging", lambda: Path("/tmp/fake-hwtransmib.log")
    )
    monkeypatch.setattr(
        app_mod, "install_excepthook", lambda on_error=None: None
    )
    monkeypatch.setattr(app_mod, "apply_app_style", lambda app: None)
    monkeypatch.setattr(app_mod, "_app_icon_path", lambda: icon_path)
    monkeypatch.setattr(app_mod, "_standard_mibs_dir", lambda: None)


def test_main_wires_app_and_returns_exec_code(monkeypatch):
    _install_fakes(monkeypatch)
    app = {}

    def _capture_app(*args, **kwargs):
        app["instance"] = _FakeApp(args[0])
        return app["instance"]

    monkeypatch.setattr(app_mod, "QApplication", _capture_app)

    assert app_mod.main() == 7
    assert _FakeWindow.instances[-1].shown
    assert _FakeWindow.instances[-1].kwargs["user_data"] == "user-data"
    import_service = _FakeWindow.instances[-1].kwargs["import_service"]
    assert import_service["cache_dir"] == Path("/tmp/fake-compiled")
    # 系统深浅色切换已接线
    assert app["instance"].hints.colorSchemeChanged.connected
    # 实例锁在退出时释放
    assert _FakeInstance.instances[-1].released


def test_main_exits_quietly_when_already_running(monkeypatch):
    """已有实例运行时直接返回 0,不创建 QApplication/主窗口。"""
    _install_fakes(monkeypatch)

    class _BusyInstance(_FakeInstance):
        def acquire(self) -> bool:
            return False

    monkeypatch.setattr(app_mod, "SingleInstance", _BusyInstance)

    def _no_app(*_args, **_kwargs):
        raise AssertionError("已有实例时不应创建 QApplication")

    monkeypatch.setattr(app_mod, "QApplication", _no_app)

    assert app_mod.main() == 0
    assert _FakeWindow.instances == []


def test_main_sets_icon_when_available(monkeypatch):
    _install_fakes(monkeypatch, icon_path="/tmp/app-icon.png")
    icons: list = []

    class _App(_FakeApp):
        def setWindowIcon(self, icon):
            icons.append(icon)

    monkeypatch.setattr(app_mod, "QApplication", _App)

    assert app_mod.main() == 7
    assert icons, "有图标路径时应设置窗口图标"
