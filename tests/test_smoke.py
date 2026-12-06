"""冒烟测试:所有项目模块可导入(捕获语法错误、循环导入、依赖缺失)。"""
import importlib
import pkgutil

import hwtransmib


def test_all_modules_importable():
    prefix = hwtransmib.__name__ + "."
    modules = [m.name for m in pkgutil.walk_packages(hwtransmib.__path__, prefix)]
    assert modules, "未发现任何子模块"
    for name in modules:
        importlib.import_module(name)
