"""索引值编解码:把用户输入归一化成 PySnmp 期望的索引类型。

目前覆盖 DateAndTime(RFC 2579 的 OCTET STRING 派生类型):
- 无时区 → 8 字节(年高/低、月、日、时、分、秒、十分之一秒)
- 带时区 → 11 字节(追加 符号、时区小时、时区分钟)

PySnmp 的 prettyIn 只按 DISPLAY-HINT 拆字段、不校验范围,月份 13 也能
编码;这里做严格校验,并兼容 ISO 风格输入。
"""
from __future__ import annotations

import re

DATE_AND_TIME_HINT = "YYYY-MM-DD,HH:MM:SS.d[,±HH:MM]"

_DATE_TIME_RE = re.compile(
    r"^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"[ ,T]"
    r"(?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})"
    r"(?:\.(?P<deci>\d+))?"
    r"(?P<timezone>,?\s*(?:Z|[+-]\d{2}:?\d{2}))?$"
)


def parse_date_and_time(text: str) -> bytes:
    """解析 DateAndTime 输入为 8/11 字节;非法输入抛 ValueError(中文提示)。"""
    raw = (text or "").strip()
    match = _DATE_TIME_RE.match(raw)
    if match is None:
        raise ValueError(f"DateAndTime 格式应为 {DATE_AND_TIME_HINT},得到 {text!r}")

    year = int(match.group("year"))
    month = int(match.group("month"))
    day = int(match.group("day"))
    hour = int(match.group("hour"))
    minute = int(match.group("minute"))
    second = int(match.group("second"))
    deci = int(match.group("deci") or 0)

    if not 1 <= month <= 12:
        raise ValueError("DateAndTime 月份需在 1–12")
    if not 1 <= day <= 31:
        raise ValueError("DateAndTime 日期需在 1–31")
    if not 0 <= hour <= 23:
        raise ValueError("DateAndTime 小时需在 0–23")
    if not 0 <= minute <= 59:
        raise ValueError("DateAndTime 分钟需在 0–59")
    if not 0 <= second <= 60:  # RFC 2579 允许 60 表示闰秒
        raise ValueError("DateAndTime 秒需在 0–60")
    if not 0 <= deci <= 9:
        raise ValueError("DateAndTime 十分之一秒需在 0–9")

    payload = bytes(
        [year >> 8, year & 0xFF, month, day, hour, minute, second, deci]
    )

    timezone = match.group("timezone")
    if timezone is None:
        return payload

    zone = timezone.lstrip(",").strip()
    if zone == "Z":
        return payload + bytes([ord("+"), 0, 0])

    sign = ord(zone[0])
    digits = zone[1:].replace(":", "")
    zone_hours = int(digits[:2])
    zone_minutes = int(digits[2:])
    if zone_hours > 13 or zone_minutes > 59:
        raise ValueError("DateAndTime 时区需在 ±13:00 内")
    return payload + bytes([sign, zone_hours, zone_minutes])
