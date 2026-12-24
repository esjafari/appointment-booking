import datetime

import pytest

from apps.common.jalali import (
    TEHRAN,
    format_jalali_date,
    format_jalali_datetime,
    gregorian_to_jalali,
    iranian_weekday,
    jalali_to_gregorian,
    parse_jalali_date,
    to_tehran_date,
)


def test_roundtrip_normal():
    gregorian = parse_jalali_date("1405-10-01")
    assert format_jalali_date(gregorian) == "1405-10-01"
    assert jalali_to_gregorian("1405-10-01") == gregorian
    assert gregorian_to_jalali(gregorian) == "1405-10-01"


def test_nowruz_boundary():
    last_day = parse_jalali_date("1404-12-29")
    next_day = last_day + datetime.timedelta(days=1)
    assert format_jalali_date(next_day) == "1405-01-01"


def test_leap_year_1403():
    gregorian = parse_jalali_date("1403-12-30")
    assert format_jalali_date(gregorian) == "1403-12-30"


def test_invalid_dates():
    for value in ("1405-13-40", "1404-12-30"):
        with pytest.raises(ValueError):
            parse_jalali_date(value)
    with pytest.raises(ValueError):
        parse_jalali_date("1405-10-01-")
    with pytest.raises(ValueError):
        parse_jalali_date("۱۴۰۵-۱۰-۰۱")


def test_iranian_weekday_and_tehran_day():
    date_value = datetime.date(2026, 3, 21)
    assert iranian_weekday(date_value) == (date_value.weekday() + 2) % 7

    from zoneinfo import ZoneInfo

    utc = ZoneInfo("UTC")
    late = datetime.datetime(2026, 3, 20, 22, 0, tzinfo=utc)
    assert to_tehran_date(late) == datetime.date(2026, 3, 21)
    assert iranian_weekday(late) == (
        datetime.date(2026, 3, 21).weekday() + 2
    ) % 7


def test_format_jalali_datetime():
    dt = datetime.datetime(2026, 3, 21, 9, 30, tzinfo=TEHRAN)
    assert format_jalali_datetime(dt) == "1405-01-01 09:30"