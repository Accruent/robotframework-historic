import calendar
import datetime
import importlib.metadata
import logging
import os
import re
from collections.abc import Callable
from typing import NamedTuple, TypeVar

import pytz

UNKNOWN = "unknown"
T = TypeVar("T")
log = logging.getLogger(__name__)


class SupportEnd(NamedTuple):
    date: datetime.date
    source: str


MYSQL_SUPPORT_END: dict[str, SupportEnd] = {
    "8.0": SupportEnd(datetime.date(2027, 1, 31), "Azure standard support"),
    "8.4": SupportEnd(
        datetime.date(2032, 4, 30), "MySQL community (Azure date not yet published)"
    ),
}

STARTED_AT = datetime.datetime.now(datetime.UTC)
_CENTRAL = pytz.timezone("US/Central")


def months_before(d: datetime.date, months: int) -> datetime.date:
    total = d.year * 12 + (d.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


def mysql_major(version: str | None) -> str | None:
    if not version:
        return None
    match = re.match(r"(\d+\.\d+)\.", version)
    return match.group(1) if match else None


def support_end(version: str | None) -> SupportEnd | None:
    major = mysql_major(version)
    return MYSQL_SUPPORT_END.get(major) if major else None


def mysql_support_status(version: str | None, today: datetime.date) -> str:
    end = support_end(version)
    if end is None:
        return UNKNOWN
    if today >= months_before(end.date, 6):
        return "red"
    if today >= months_before(end.date, 12):
        return "yellow"
    return "ok"


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return UNKNOWN


def _parse_build_date(value: str) -> datetime.datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.UTC)
    return parsed


def build_info() -> dict:
    commit_full = os.environ.get("GIT_COMMIT") or None
    return {
        "version": package_version("robotframework-historic"),
        "commit": commit_full[:7] if commit_full else "dev",
        "commit_full": commit_full,
        "build_date": _parse_build_date(os.environ.get("BUILD_DATE", "")),
        "started": STARTED_AT,
    }


def to_central(dt: datetime.datetime | None) -> datetime.datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.UTC)
    return dt.astimezone(_CENTRAL)


def safe(fn: Callable[[], T]) -> T | str:
    try:
        return fn()
    except Exception:
        log.warning("system info item unreadable", exc_info=True)
        return UNKNOWN
