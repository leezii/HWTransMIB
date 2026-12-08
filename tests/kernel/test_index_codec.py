"""DateAndTime 索引值解析:常见格式归一化为 8/11 字节。"""
from __future__ import annotations

import pytest

from hwtransmib.kernel.index_codec import parse_date_and_time

# 2026 = 0x07EA
LOCAL = bytes([0x07, 0xEA, 12, 8, 19, 44, 43, 0])


def test_parse_rfc_display_local():
    """RFC 2579 显示格式(逗号、带十分之一秒)→ 8 字节本地时间。"""
    assert parse_date_and_time("2026-12-08,19:44:43.0") == LOCAL


def test_parse_iso_space_with_timezone():
    """ISO 风格(空格 + ±HH:MM)→ 11 字节,带符号与时区。"""
    parsed = parse_date_and_time("2026-12-08 19:44:43.0+08:00")
    assert parsed == LOCAL + bytes([ord("+"), 8, 0])
    assert len(parsed) == 11


def test_parse_iso_z_means_utc():
    """Z 后缀等价 +00:00。"""
    assert parse_date_and_time("2026-12-08T19:44:43.0Z") == LOCAL + bytes([ord("+"), 0, 0])


def test_parse_missing_deciseconds_defaults_to_zero():
    """省略十分之一秒时按 0 处理。"""
    assert parse_date_and_time("2026-12-08 19:44:43") == LOCAL


def test_parse_negative_timezone():
    parsed = parse_date_and_time("2026-12-08,19:44:43.0,-05:00")
    assert parsed == LOCAL + bytes([ord("-"), 5, 0])


def test_parse_leap_second_allowed():
    """RFC 2579 允许秒为 60(闰秒)。"""
    parsed = parse_date_and_time("2026-12-08,19:44:60.0")
    assert parsed[6] == 60


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("2026-13-08,19:44:43.0", "月份"),
        ("2026-12-32,19:44:43.0", "日期"),
        ("2026-12-08,25:44:43.0", "小时"),
        ("2026-12-08,19:60:43.0", "分钟"),
        ("2026-12-08,19:44:43.10", "十分之一秒"),
        ("2026-12-08,19:44:43.0,+14:00", "时区"),
        ("2026-12-08,19:44:43.0,+13:60", "时区"),
        ("not-a-date", "格式"),
        ("", "格式"),
    ],
)
def test_parse_rejects_invalid_values(value, message):
    with pytest.raises(ValueError) as excinfo:
        parse_date_and_time(value)
    assert message in str(excinfo.value)
