"""Persian (Jalali) calendar helpers.

All conversion between Jalali and Gregorian lives here. No other module
may import ``jdatetime`` directly.
"""

import datetime
import re
from zoneinfo import ZoneInfo

import jdatetime

TEHRAN = ZoneInfo("Asia/Tehran")

_ASCII_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def parse_jalali_date(value):
    """Parse a Jalali ``YYYY-MM-DD`` string (ASCII digits only) to a Gregorian date."""
    if not isinstance(value, str):
        raise ValueError("Jalali date must be a string.")
    if not _ASCII_DATE_RE.match(value):
        raise ValueError("Invalid Jalali date format.")
    year_str, month_str, day_str = value.split("-")
    year = int(year_str)
    month = int(month_str)
    day = int(day_str)
    jalali_date = jdatetime.date(year, month, day)
    return jalali_date.togregorian()


def format_jalali_date(value):
    """Format a Gregorian ``date`` or ``datetime`` as a Jalali ``YYYY-MM-DD`` string."""
    if isinstance(value, datetime.datetime):
        value = value.date()
    jalali_date = jdatetime.date.fromgregorian(date=value)
    return jalali_date.strftime("%Y-%m-%d")


def format_jalali_datetime(value):
    """Format an aware datetime as a Jalali ``YYYY-MM-DD HH:MM`` string in Tehran time."""
    local = value.astimezone(TEHRAN)
    jalali_dt = jdatetime.datetime.fromgregorian(
        year=local.year,
        month=local.month,
        day=local.day,
        hour=local.hour,
        minute=local.minute,
    )
    return jalali_dt.strftime("%Y-%m-%d %H:%M")


def to_tehran_date(value):
    """Return the Tehran-local date of an aware datetime."""
    return value.astimezone(TEHRAN).date()


def iranian_weekday(value):
    """Return Iranian weekday (0=Saturday .. 6=Friday) for a date or aware datetime."""
    if isinstance(value, datetime.datetime):
        value = value.astimezone(TEHRAN).date()
    return (value.weekday() + 2) % 7


# Compatibility aliases.
jalali_to_gregorian = parse_jalali_date
gregorian_to_jalali = format_jalali_date