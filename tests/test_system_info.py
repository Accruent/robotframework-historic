import datetime
from datetime import date

import MySQLdb
import pytest

import robotframework_historic.app as app_module
import robotframework_historic.system_info as system_info
from robotframework_historic.system_info import (
    build_info,
    months_before,
    mysql_major,
    mysql_support_status,
    safe,
)


@pytest.mark.parametrize(
    "today,expected",
    [
        (date(2026, 1, 30), "ok"),
        (date(2026, 1, 31), "yellow"),
        (date(2026, 7, 30), "yellow"),
        (date(2026, 7, 31), "red"),
        (date(2027, 1, 31), "red"),
        (date(2027, 2, 1), "red"),
    ],
)
def test_status_boundaries(today, expected):
    assert mysql_support_status("8.0.39", today) == expected


@pytest.mark.parametrize("version", ["5.7.44", None, "garbage"])
def test_status_unknown(version):
    assert mysql_support_status(version, date(2026, 12, 30)) == "unknown"


def test_status_84_ok():
    assert mysql_support_status("8.4.3", date(2026, 12, 30)) == "ok"


def test_mysql_major_azure_suffix():
    assert mysql_major("8.0.39-azure") == "8.0"


def test_months_before_clamps():
    assert months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)


def test_build_info_missing_stamp(monkeypatch):
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.delenv("BUILD_DATE", raising=False)
    info = build_info()
    assert info["commit"] == "dev"
    assert info["commit_full"] is None
    assert info["build_date"] is None


def test_build_info_stamped(monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "0123456789abcdef0123456789abcdef01234567")
    monkeypatch.setenv("BUILD_DATE", "2026-12-30T19:00:00Z")
    info = build_info()
    assert info["commit"] == "0123456"
    assert info["build_date"] == datetime.datetime(
        2026, 12, 30, 19, 0, tzinfo=datetime.UTC
    )


def test_build_info_bad_date(monkeypatch):
    monkeypatch.setenv("BUILD_DATE", "not-a-date")
    assert build_info()["build_date"] is None


def test_safe_returns_unknown():
    assert safe(lambda: 1 / 0) == "unknown"
    assert safe(lambda: 5) == 5


def test_footer_shown_unauthenticated(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"running since" in resp.data
    assert b"build " in resp.data


def test_footer_build_dev_without_stamp(client, monkeypatch):
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    assert b"build dev" in client.get("/").data


@pytest.mark.parametrize("who", ["client", "viewer"])
def test_footer_hides_mysql_details(request, who):
    body = request.getfixturevalue(who).get("/").data
    assert b"MySQL" not in body
    assert b"8.0." not in body


@pytest.mark.parametrize("status,shown", [("red", True), ("ok", False)])
def test_footer_marker_when_due(client, monkeypatch, status, shown):
    monkeypatch.setattr(system_info, "mysql_support_status", lambda v, today: status)
    assert (b"maintenance due" in client.get("/").data) is shown


def test_footer_marker_when_version_unreadable(client, monkeypatch):
    def boom():
        raise MySQLdb.Error("down")

    monkeypatch.setattr(app_module, "_mysql_version", boom)
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"maintenance due" in resp.data


def test_system_nav_link_lead_only(request):
    for who, shown in [("client", False), ("viewer", False), ("lead", True)]:
        body = request.getfixturevalue(who).get("/").data
        assert (b'href="/system"' in body) is shown, who


def test_system_page_lead(lead):
    resp = lead.get("/system")
    assert resp.status_code == 200
    for text in [
        b"MySQL",
        b"8.0.",
        b"Flask",
        b"flask-mysqldb",
        b"Python",
        b"rf_full_data",
        b"Azure standard support",
    ]:
        assert text in resp.data, text


def test_system_page_survives_unreadable_item(lead, monkeypatch):
    def boom():
        raise MySQLdb.Error("down")

    monkeypatch.setattr(app_module, "_schema_sizes", boom)
    resp = lead.get("/system")
    assert resp.status_code == 200
    assert b"unknown" in resp.data
