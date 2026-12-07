"""StringTemplateStore 测试:按列 OID 精确查预填模板。

容错优先:文件缺失/损坏/某条缺字段都不崩溃,返回空表或跳过该条。
"""
import json

import pytest

from hwtransmib.kernel.string_templates import StringTemplateStore


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_lookup_hit(tmp_path):
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"oid": "1.3.6.1.2.1.4.22.1.3", "template": "192.168.1.1"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.3.6.1.2.1.4.22.1.3") == "192.168.1.1"


def test_lookup_miss(tmp_path):
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"oid": "1.3.6.1.2.1.4.22.1.3", "template": "192.168.1.1"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("9.9.9") is None


def test_lookup_miss_when_empty(tmp_path):
    """未 reload 前查询命中 None(构造后内存表为空)。"""
    store = StringTemplateStore(tmp_path / "templates.json")
    assert store.lookup("1.1") is None


def test_missing_file_yields_empty(tmp_path):
    """文件不存在 → 空表,所有 lookup 返回 None,不抛异常。"""
    store = StringTemplateStore(tmp_path / "nope.json")
    store.reload()
    assert store.lookup("1.1") is None


def test_corrupt_json_yields_empty(tmp_path):
    """JSON 非法 → 空表,不崩溃。"""
    f = tmp_path / "templates.json"
    f.write_text("{not valid json", encoding="utf-8")
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") is None


def test_non_utf8_file_yields_empty(tmp_path):
    """非 UTF-8 文件 → 空表,不崩溃(UnicodeDecodeError 是 ValueError 子类)。

    回归: reload() 在 MainWindow 导入流程中同步调用,若 templates.json 用
    错误编码保存,必须降级为空表而非中断整个 MIB 导入。
    """
    f = tmp_path / "templates.json"
    f.write_bytes(b"\xff\xfe\x00\x01\x80")  # 无效 UTF-8 字节
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") is None


def test_entry_missing_oid_skipped(tmp_path):
    """某条缺 oid → 跳过该条,其余正常加载。"""
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"template": "no-oid-here"},  # 缺 oid,跳过
        {"oid": "1.2", "template": "ok"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.2") == "ok"
    assert store.lookup("no-oid-here") is None


def test_entry_missing_template_skipped(tmp_path):
    """某条缺 template → 跳过该条。"""
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"oid": "1.1"},  # 缺 template,跳过
        {"oid": "1.2", "template": "ok"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") is None
    assert store.lookup("1.2") == "ok"


def test_duplicate_oid_last_wins(tmp_path):
    """重复 OID:数组中后出现的覆盖先出现的。"""
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"oid": "1.1", "template": "first"},
        {"oid": "1.1", "template": "second"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") == "second"


def test_reload_refreshes(tmp_path):
    """reload() 重新读盘:文件中途替换后刷新内存表。"""
    f = tmp_path / "templates.json"
    _write(f, {"templates": [{"oid": "1.1", "template": "old"}]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") == "old"
    # 替换文件内容
    _write(f, {"templates": [{"oid": "1.1", "template": "new"}]})
    store.reload()
    assert store.lookup("1.1") == "new"


def test_comment_field_ignored(tmp_path):
    """comment 字段不影响匹配/预填(纯标注,程序不使用)。"""
    f = tmp_path / "templates.json"
    _write(f, {"templates": [
        {"oid": "1.1", "template": "tpl", "comment": "just a note"},
    ]})
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") == "tpl"


def test_multiple_sources_merge(tmp_path):
    """多个来源:各自独有的 OID 都能查到(内置 + 用户合并)。"""
    builtin = tmp_path / "builtin.json"
    user = tmp_path / "user.json"
    _write(builtin, {"templates": [{"oid": "1.1", "template": "builtin"}]})
    _write(user, {"templates": [{"oid": "2.2", "template": "user"}]})
    store = StringTemplateStore(builtin, user)
    store.reload()
    assert store.lookup("1.1") == "builtin"
    assert store.lookup("2.2") == "user"


def test_later_source_overrides_earlier(tmp_path):
    """重复 OID:后加载的来源覆盖先加载的(用户覆盖内置)。"""
    builtin = tmp_path / "builtin.json"
    user = tmp_path / "user.json"
    _write(builtin, {"templates": [{"oid": "1.1", "template": "builtin"}]})
    _write(user, {"templates": [{"oid": "1.1", "template": "user"}]})
    store = StringTemplateStore(builtin, user)
    store.reload()
    assert store.lookup("1.1") == "user"


def test_missing_source_keeps_other_sources(tmp_path):
    """某个来源缺失/损坏时只跳过该来源,不清空其他来源已加载的条目。"""
    builtin = tmp_path / "builtin.json"
    corrupt = tmp_path / "corrupt.json"
    _write(builtin, {"templates": [{"oid": "1.1", "template": "builtin"}]})
    corrupt.write_text("{not valid json", encoding="utf-8")
    store = StringTemplateStore(tmp_path / "missing.json", builtin, corrupt)
    store.reload()
    assert store.lookup("1.1") == "builtin"


def test_shape_malformed_json_does_not_crash(tmp_path):
    """合法 JSON 但形状错误(顶层非对象 / 数组元素非对象)→ 不崩溃,返回空表。

    回归: reload() 契约要求任何读取问题都不抛异常。顶层为数组时
    data.get() 会 AttributeError;templates 数组含非 dict 元素时
    entry.get() 会 AttributeError。isinstance 守卫已修复。
    """
    # 顶层是数组(非对象)
    f = tmp_path / "templates.json"
    _write(f, ["not", "an", "object"])
    store = StringTemplateStore(f)
    store.reload()
    assert store.lookup("1.1") is None
    # templates 数组含非 dict 元素
    _write(f, {"templates": ["a-string", 42, None, {"oid": "1.2", "template": "ok"}]})
    store.reload()
    assert store.lookup("1.2") == "ok"
    assert store.lookup("1.1") is None


# ---- 写入用户模板(P0:对话框内"保存为模板")----


def _entries(path):
    return json.loads(path.read_text(encoding="utf-8"))["templates"]


def test_set_template_writes_user_file(tmp_path):
    """写入后内存命中、磁盘文件也存在该条目。"""
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)
    store.reload()

    store.set_template("1.3.6.1.2.1.4.22.1.3", "192.168.1.1")

    assert store.lookup("1.3.6.1.2.1.4.22.1.3") == "192.168.1.1"
    assert {"oid": "1.3.6.1.2.1.4.22.1.3", "template": "192.168.1.1"} in _entries(user)
    # 重新加载仍能读到(落盘有效)
    again = StringTemplateStore(user)
    again.reload()
    assert again.lookup("1.3.6.1.2.1.4.22.1.3") == "192.168.1.1"


def test_set_template_preserves_entries_and_replaces_duplicate(tmp_path):
    """已有条目保留,同一 OID 只更新值不重复追加。"""
    user = tmp_path / "templates.json"
    _write(user, {"templates": [
        {"oid": "1.1", "template": "old"},
        {"oid": "2.2", "template": "keep"},
    ]})
    store = StringTemplateStore(user, write_path=user)
    store.reload()

    store.set_template("1.1", "new")

    pairs = [(e["oid"], e["template"]) for e in _entries(user)]
    assert pairs == [("1.1", "new"), ("2.2", "keep")]
    assert store.lookup("1.1") == "new"


def test_read_only_store_cannot_edit(tmp_path):
    """没有 write_path 的 store 只读,不提供编辑入口。"""
    store = StringTemplateStore(tmp_path / "templates.json")
    store.reload()

    assert store.can_edit is False
    with pytest.raises(RuntimeError):
        store.set_template("1.1", "x")


def test_set_template_creates_parent_directory(tmp_path):
    """用户模板目录不存在时自动创建。"""
    user = tmp_path / "nested" / "templates.json"
    store = StringTemplateStore(user, write_path=user)

    store.set_template("1.1", "v")

    assert user.is_file()
    assert store.lookup("1.1") == "v"
