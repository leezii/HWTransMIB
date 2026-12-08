"""OidBuilderDialog 测试:标量显示 .0,表列实时预览。"""
import json

import pytest

from hwtransmib.kernel.string_templates import StringTemplateStore
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.services.oid_build_service import OidBuildService
from hwtransmib.ui.oid_builder_dialog import OidBuilderDialog


@pytest.fixture
def setup(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
    imp.import_files([str(fixtures_mibs_dir / "IF-MIB")])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    return svc, imp.get_root()


def test_scalar_dialog_shows_zero(qtbot, setup):
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.1")  # ifNumber 标量
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    assert ".0" in dlg.result_text()


def test_column_dialog_updates_on_input(qtbot, setup):
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr COLUMN
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ifIndex", "7")
    assert dlg.result_text().endswith(".7")


def test_column_invalid_input_shows_error(qtbot, setup):
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ifIndex", "abc")
    # 应显示错误提示而非有效 OID
    assert "需要整数" in dlg.result_text() or dlg.result_text().startswith("⚠")


@pytest.fixture
def ip_setup(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    from pathlib import Path

    from hwtransmib.persistence.user_data import UserData
    from hwtransmib.services.import_service import ImportService
    from hwtransmib.services.oid_build_service import OidBuildService
    # IP-MIB 仅存在于 standard_mibs 目录,指向其实际位置加载。
    ip_mib = Path("src/hwtransmib/kernel/standard_mibs/IP-MIB")
    imp = ImportService(
        extra_sources=[str(fixtures_mibs_dir), "src/hwtransmib/kernel/standard_mibs"],
        cache_dir=mib_cache_dir,
    )
    imp.import_files([str(ip_mib)])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    return svc, imp.get_root()


def test_enum_column_has_completer(qtbot, ip_setup):
    """带枚举的索引列(InetVersion)应挂 QCompleter,候选项含 'ipv4 (1)'。"""
    svc, root = ip_setup
    node = root.find("1.3.6.1.2.1.4.31.3.1.3")  # ipIfStatsInReceives COLUMN
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    edit = dlg._inputs["ipIfStatsIPVersion"]
    assert edit.completer() is not None
    model = edit.completer().model()
    labels = [model.data(model.index(r, 0)) for r in range(model.rowCount())]
    assert "ipv4 (1)" in labels


def test_non_enum_column_has_no_completer(qtbot, ip_setup):
    """无枚举的索引列(InterfaceIndex)不挂补全器。"""
    svc, root = ip_setup
    node = root.find("1.3.6.1.2.1.4.31.3.1.3")
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    assert dlg._inputs["ipIfStatsIfIndex"].completer() is None


def test_normalized_label_preview(qtbot, ip_setup):
    """选下拉 'ipv4 (1)' + 数字 5 → 规范化为枚举名,预览以 .1.5 结尾。"""
    svc, root = ip_setup
    node = root.find("1.3.6.1.2.1.4.31.3.1.3")
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ipIfStatsIPVersion", "ipv4 (1)")
    dlg.set_index_value("ipIfStatsIfIndex", "5")
    assert dlg.result_text().endswith(".1.5")


def test_numeric_input_preview(qtbot, ip_setup):
    """枚举列纯数字输入同样可用(数字路径)。"""
    svc, root = ip_setup
    node = root.find("1.3.6.1.2.1.4.31.3.1.3")
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ipIfStatsIPVersion", "1")
    dlg.set_index_value("ipIfStatsIfIndex", "5")
    assert dlg.result_text().endswith(".1.5")


@pytest.fixture
def ip_setup_with_templates(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    """IP-MIB + 一个含 IpAddress 列模板的 StringTemplateStore。

    ipNetToMediaNetAddress(OID 1.3.6.1.2.1.4.22.1.3,IpAddress 类型)是字符串类
    索引列;ipNetToMediaIfIndex(Integer32)是整数列。模板只对前者生效。
    """
    from pathlib import Path
    ip_mib = Path("src/hwtransmib/kernel/standard_mibs/IP-MIB")
    imp = ImportService(
        extra_sources=[str(fixtures_mibs_dir), "src/hwtransmib/kernel/standard_mibs"],
        cache_dir=mib_cache_dir,
    )
    imp.import_files([str(ip_mib)])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    # 预置模板:IpAddress 列(字符串类)有模板,整数列无
    tpl_file = tmp_path / "templates.json"
    tpl_file.write_text(json.dumps({"templates": [
        {"oid": "1.3.6.1.2.1.4.22.1.3", "template": "192.168.1.100"},
    ]}, ensure_ascii=False), encoding="utf-8")
    store = StringTemplateStore(tpl_file)
    store.reload()
    return svc, imp.get_root(), store


def test_string_column_prefilled_from_template(qtbot, ip_setup_with_templates):
    """字符串类索引列(IpAddress)命中模板 → 预填到输入框。"""
    svc, root, store = ip_setup_with_templates
    node = root.find("1.3.6.1.2.1.4.22.1.2")  # ipNetToMediaPhysAddress COLUMN
    dlg = OidBuilderDialog(node, svc, templates=store)
    qtbot.addWidget(dlg)
    assert dlg._inputs["ipNetToMediaNetAddress"].text() == "192.168.1.100"


def test_integer_column_not_prefilled(qtbot, ip_setup_with_templates):
    """整数列(Integer32)即使无模板也不预填(本就不查模板),保持空。"""
    svc, root, store = ip_setup_with_templates
    node = root.find("1.3.6.1.2.1.4.22.1.2")
    dlg = OidBuilderDialog(node, svc, templates=store)
    qtbot.addWidget(dlg)
    assert dlg._inputs["ipNetToMediaIfIndex"].text() == ""


def test_string_column_empty_when_no_template(qtbot, fixtures_mibs_dir, tmp_path, mib_cache_dir):
    """字符串类列未命中模板 → 留空(与现状一致)。"""
    from pathlib import Path
    ip_mib = Path("src/hwtransmib/kernel/standard_mibs/IP-MIB")
    imp = ImportService(
        extra_sources=[str(fixtures_mibs_dir), "src/hwtransmib/kernel/standard_mibs"],
        cache_dir=mib_cache_dir,
    )
    imp.import_files([str(ip_mib)])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    # 空模板表(不 reload,内存表为空,所有 lookup 返回 None)
    store = StringTemplateStore(tmp_path / "templates.json")
    root = imp.get_root()
    node = root.find("1.3.6.1.2.1.4.22.1.2")
    dlg = OidBuilderDialog(node, svc, templates=store)
    qtbot.addWidget(dlg)
    assert dlg._inputs["ipNetToMediaNetAddress"].text() == ""


def test_copy_success_flashes_button(qtbot, setup):
    """复制成功后按钮文字变'✓ 已复制',且按钮禁用。"""
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr COLUMN
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ifIndex", "7")
    dlg._copy()
    assert dlg._copy_btn.text() == "✓ 已复制"
    assert not dlg._copy_btn.isEnabled()
    # 恢复后按钮复原
    dlg._restore_copy_btn()
    assert dlg._copy_btn.text() == "复制 OID"
    assert dlg._copy_btn.isEnabled()


def test_preview_error_property(qtbot, setup):
    """错误时预览区 error 属性为 True。"""
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.2.1.2")  # ifDescr COLUMN
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    # 不填索引 → 校验错误
    dlg.set_index_value("ifIndex", "")
    assert dlg._preview.property("error") is True


def test_preview_ok_no_error_property(qtbot, setup):
    """正常 OID 时预览区 error 属性为 False。"""
    svc, root = setup
    node = root.find("1.3.6.1.2.1.2.1")  # ifNumber 标量
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)
    assert dlg._preview.property("error") is False


# ---- P0:对话框内"保存为模板" ----


@pytest.fixture
def community_setup(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    imp.import_files([str(fixtures_mibs_dir / "SNMP-COMMUNITY-MIB")])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    return svc, imp.get_root()


def _community_column(root):
    return root.find("1.3.6.1.6.3.18.1.1.1.2")  # snmpCommunityName


def test_save_template_button_saves_string_index(qtbot, community_setup, tmp_path):
    """字符串索引值可一键保存到用户模板文件,并立即生效。"""
    svc, root = community_setup
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)

    dlg = OidBuilderDialog(_community_column(root), svc, store)
    qtbot.addWidget(dlg)
    dlg.set_index_value("snmpCommunityIndex", "public")

    assert dlg._save_template_btn.isEnabled()
    dlg._save_template_btn.click()

    assert store.lookup("1.3.6.1.6.3.18.1.1.1.1") == "public"
    assert user.is_file()
    assert "已保存" in dlg._save_template_btn.text()


def test_save_template_button_requires_value(qtbot, community_setup, tmp_path):
    """没有填写可保存的字符串值时按钮不可用,填写后启用。"""
    svc, root = community_setup
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)
    dlg = OidBuilderDialog(_community_column(root), svc, store)
    qtbot.addWidget(dlg)

    assert not dlg._save_template_btn.isEnabled()

    dlg.set_index_value("snmpCommunityIndex", "public")
    assert dlg._save_template_btn.isEnabled()


def test_save_template_button_disabled_for_readonly_store(qtbot, community_setup, tmp_path):
    """只读 store(没有用户模板文件可写)时不提供保存。"""
    svc, root = community_setup
    store = StringTemplateStore(tmp_path / "templates.json")
    store.reload()
    dlg = OidBuilderDialog(_community_column(root), svc, store)
    qtbot.addWidget(dlg)

    dlg.set_index_value("snmpCommunityIndex", "public")

    assert not dlg._save_template_btn.isEnabled()


def test_save_template_skips_integer_and_enum_indexes(qtbot, ip_setup, tmp_path):
    """整数/枚举索引列不写入模板(只有字符串列才有预填价值)。"""
    svc, root = ip_setup
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)
    node = root.find("1.3.6.1.2.1.4.31.3.1.3")  # ipIfStatsInReceives
    dlg = OidBuilderDialog(node, svc, store)
    qtbot.addWidget(dlg)
    dlg.set_index_value("ipIfStatsIPVersion", "ipv4")
    dlg.set_index_value("ipIfStatsIfIndex", "5")

    assert not dlg._save_template_btn.isEnabled()
    dlg._save_template_btn.click()
    assert not user.exists()


def test_saved_template_prefills_next_dialog(qtbot, community_setup, tmp_path):
    """保存后再打开同一列,自动预填刚才记住的值。"""
    svc, root = community_setup
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)

    first = OidBuilderDialog(_community_column(root), svc, store)
    qtbot.addWidget(first)
    first.set_index_value("snmpCommunityIndex", "private")
    first._save_template_btn.click()

    second = OidBuilderDialog(_community_column(root), svc, store)
    qtbot.addWidget(second)

    assert second._inputs["snmpCommunityIndex"].text() == "private"


@pytest.fixture
def datetime_setup(fixtures_mibs_dir, tmp_path, mib_cache_dir):
    imp = ImportService(extra_sources=[str(fixtures_mibs_dir)], cache_dir=mib_cache_dir)
    imp.import_files([str(fixtures_mibs_dir / "TEST-DATETIME-MIB")])
    svc = OidBuildService(parser=imp.get_parser(), root=imp.get_root(),
                          user_data=UserData(base_dir=tmp_path))
    return svc, imp.get_root()


def test_datetime_index_placeholder_shows_format(qtbot, datetime_setup):
    """DateAndTime 索引输入框应提示可接受的格式,而不是只显示类型名。"""
    svc, root = datetime_setup
    node = root.find("1.3.6.1.4.1.99999.1.1.1.2")
    dlg = OidBuilderDialog(node, svc)
    qtbot.addWidget(dlg)

    placeholder = dlg._inputs["testDatetimeIndex"].placeholderText()
    assert "YYYY-MM-DD" in placeholder


def test_save_template_works_for_datetime_index(qtbot, datetime_setup, tmp_path):
    """DateAndTime 属于字符串类索引,保存模板同样可用。"""
    svc, root = datetime_setup
    user = tmp_path / "templates.json"
    store = StringTemplateStore(user, write_path=user)
    node = root.find("1.3.6.1.4.1.99999.1.1.1.2")
    dlg = OidBuilderDialog(node, svc, store)
    qtbot.addWidget(dlg)

    dlg.set_index_value("testDatetimeIndex", "2026-12-08,19:44:43.0")
    assert dlg._save_template_btn.isEnabled()
    dlg._save_template_btn.click()

    assert store.lookup("1.3.6.1.4.1.99999.1.1.1.1") == "2026-12-08,19:44:43.0"
