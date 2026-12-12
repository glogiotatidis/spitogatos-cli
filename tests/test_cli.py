"""Offline CLI contract tests: exit codes, JSON, rendering."""

from __future__ import annotations

import json
from unittest import mock

from spitogatos_cli import api, cli


def test_help_lists_commands(capsys):
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "search" in out and "show" in out and "session" in out


def test_version(capsys):
    assert cli.main(["--version"]) == 0
    assert "spitogatos" in capsys.readouterr().out


def test_missing_command_is_usage_error(capsys):
    assert cli.main([]) == 2
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is False
    assert document["error"]["code"] == "usage"


def test_blank_query_is_usage_error(capsys):
    assert cli.main(["search", "   ", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_query"


def test_zero_limit_is_usage_error(capsys):
    assert cli.main(["search", "athina-kentro", "-n", "0", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_query"


def test_bad_price_range_is_usage_error(capsys):
    code = cli.main(["search", "x", "--min-price", "9", "--max-price", "1", "--json"])
    assert code == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_query"


def test_usage_error_is_json_even_on_a_tty(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    assert cli.main(["search", "", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_query"


RESULT = {
    "id": "1121493485",
    "url": "https://www.spitogatos.gr/aggelia/1121493485",
    "title": "Διαμέρισμα, 70τ.μ.",
    "price_eur": 130000.0,
    "area_sqm": 70,
    "bedrooms": 2,
    "bathrooms": 2,
    "floor": 0,
    "location": "Κέντρο Παγκρατίου (Αθήνα - Κέντρο)",
    "description": None,
    "image_url": None,
    "latitude": None,
    "longitude": None,
    "agent_name": None,
    "updated_at": "12/12/2026",
}


def test_search_success(capsys):
    client = mock.Mock()
    client.search.return_value = {
        "ok": True, "command": "search", "query": "athina-kentro",
        "source_url": "https://www.spitogatos.gr/pwliseis-diamerismata/athina-kentro",
        "total": 30258, "count": 1, "results": [RESULT],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "athina-kentro", "-n", "1", "--json"]) == 0
    client.search.assert_called_once()
    assert client.search.call_args.kwargs["limit"] == 1
    client.close.assert_called_once()
    document = json.loads(capsys.readouterr().out)
    assert document["ok"] is True
    assert document["count"] == len(document["results"]) == 1


def test_areas_success(capsys):
    client = mock.Mock()
    client.areas.return_value = {
        "ok": True, "command": "areas", "query": "Παγκράτι", "count": 1,
        "results": [{"id": "6013", "slug": "pagkrati", "name": "Pagkrati",
                     "full_name": "Pagkrati (Athens-Center)",
                     "parent_id": "100", "parent_slug": "athens-center",
                     "level": 4}],
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["areas", "Παγκράτι", "-n", "5", "--json"]) == 0
    client.areas.assert_called_once_with("Παγκράτι", limit=5)
    document = json.loads(capsys.readouterr().out)
    assert document["count"] == len(document["results"]) == 1


def test_show_invalid_id_is_usage_error(capsys):
    client = mock.Mock()
    client.show.side_effect = api.SiteError(
        "cannot find an /aggelia/<id>", code="invalid_id", exit_code=2
    )
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["show", "not-an-id", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_id"


def test_blocked_exits_four(capsys):
    client = mock.Mock()
    client.search.side_effect = api.SiteError(
        "blocked", code="blocked", exit_code=4, status=403
    )
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "athina-kentro", "--json"]) == 4
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["code"] == "blocked"
    assert error["status"] == 403


def test_auth_required_exits_three(capsys):
    client = mock.Mock()
    client.search.side_effect = api.AuthRequired()
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["search", "athina-kentro", "--json"]) == 3
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "auth_required"


def test_session_import_never_prints_cookie(capsys):
    client = mock.Mock()
    client.import_cookie.return_value = {
        "ok": True, "command": "session", "action": "import",
        "saved": True, "cookie_name": "reese84",
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(
            ["session", "import", "--cookie", "reese84=SECRET", "--json"]
        ) == 0
    out = capsys.readouterr().out
    assert "SECRET" not in out
    assert json.loads(out)["saved"] is True


def test_info_is_offline_and_json(capsys):
    client = mock.Mock()
    client.info.return_value = {
        "base_url": "https://www.spitogatos.gr",
        "config_dir": "/tmp/config",
        "cookie_file": "/tmp/config/cookies.json",
        "has_saved_cookies": False,
        "has_reese84": False,
        "version": "0.1.0",
        "user_agent": "test",
    }
    with mock.patch.object(cli, "build_client", return_value=client):
        assert cli.main(["info", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["command"] == "info"
