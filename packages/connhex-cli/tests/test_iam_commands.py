import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from connhex import Connhex
from connhex_cli.commands import iam
from connhex_cli.main import app
from typer.testing import CliRunner

runner = CliRunner()


@pytest.fixture
def invoke_with_transport(monkeypatch):
    def invoke(handler, args):
        with Connhex(token="test", max_retries=0) as client:
            client._http._http.close()
            client._http._http = httpx.Client(
                transport=httpx.MockTransport(handler)
            )
            monkeypatch.setattr(iam, "connhex_client", lambda _: client)
            return runner.invoke(app, args)

    return invoke


def test_role_create_delegates_to_sdk(invoke_with_transport):
    payload = {"id": "one", "name": "One", "actions": ["iam:teams:list"]}

    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/iam/roles"
        assert json.loads(request.content) == {**payload, "tenants": []}
        return httpx.Response(200, json={"role": payload})

    result = invoke_with_transport(
        handler, ["roles", "create", json.dumps(payload)]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["id"] == "one"


@pytest.mark.parametrize("group", ["roles", "policies", "teams"])
def test_delete_outputs_json(invoke_with_transport, group):
    team = {"id": "one", "name": "One", "tenants": []}

    def handler(request):
        assert request.method == "DELETE"
        assert request.url.path == f"/iam/{group}/one"
        return httpx.Response(
            200, json={"team": team} if group == "teams" else {}
        )

    result = invoke_with_transport(
        handler, ["--output", "json", group, "delete", "one"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == (
        team if group == "teams" else {"id": "one", "deleted": True}
    )


def test_team_update_displays_gateway_error(invoke_with_transport):
    def handler(request):
        assert request.method == "PUT"
        assert request.url.path == "/iam/teams/one"
        return httpx.Response(403, json={"message": "Cannot assign tenant"})

    result = invoke_with_transport(
        handler,
        ["teams", "update", "one", '{"name":"One","tenants":["example"]}'],
    )
    assert result.exit_code == 1
    assert "Connhex API returned 403: Cannot assign tenant" in result.stderr


def test_policy_replacement_requires_explicit_members(monkeypatch):
    service = Mock()
    service.replace_policy_members.return_value = []
    monkeypatch.setattr(
        iam, "connhex_client", lambda _: SimpleNamespace(iam=service)
    )

    result = runner.invoke(app, ["policies", "replace-members", "one"])
    assert result.exit_code == 2
    result = runner.invoke(
        app,
        ["policies", "replace-members", "one", "team:local:viewers", "--clear"],
    )
    assert result.exit_code == 2
    result = runner.invoke(
        app, ["policies", "update", "one", '{"name":"One","tenants":[]}']
    )
    assert result.exit_code == 2
    assert not service.mock_calls

    result = runner.invoke(
        app, ["policies", "replace-members", "one", "--clear"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == []
    service.replace_policy_members.assert_called_once_with("one", [])
