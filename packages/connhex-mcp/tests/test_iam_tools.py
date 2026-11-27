import json
import sys

import httpx
import pytest
from connhex import AsyncConnhex
from connhex_mcp.main import mcp
from fastmcp import Client


@pytest.mark.asyncio
async def test_iam_tools_discovered_and_use_async_sdk(monkeypatch):
    statement = {
        "effect": "DENY",
        "role": "viewer",
        "actions": [],
        "resources": ["things:one"],
        "tenants": ["*"],
    }
    policy = {"id": "one", "name": "One", "statements": [statement]}
    requests = []

    def handler(request):
        endpoint = (request.method, request.url.path)
        requests.append(endpoint)
        match endpoint:
            case ("GET", "/iam/teams/one/users"):
                return httpx.Response(200, json={"membership_ids": ["a-user"]})
            case ("PUT", "/iam/policies/one/members"):
                assert json.loads(request.content) == {"members": []}
                return httpx.Response(200, json={})
            case ("POST", "/iam/policies"):
                assert json.loads(request.content) == {
                    **policy,
                    "tenants": [],
                    "members": [],
                }
                return httpx.Response(
                    200, json={"policy": {**policy, "type": "CUSTOM"}}
                )
            case _:
                pytest.fail(f"Unexpected IAM call: {endpoint}")

    async with AsyncConnhex(token="test", max_retries=0) as sdk:
        await sdk._http._http.aclose()
        sdk._http._http = httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        )
        # The server entry point must discover this module; do not import it here.
        monkeypatch.setattr(
            sys.modules["connhex_mcp.tools.iam"], "get_connhex", lambda: sdk
        )

        async with Client(mcp) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            assert tools["list_team_members"].annotations.readOnlyHint is True
            assert (
                tools["replace_policy_members"].annotations.destructiveHint
                is True
            )
            assert tools["add_team_members"].annotations.readOnlyHint is False

            result = await client.call_tool(
                "list_team_members", {"team_id": "one"}
            )
            assert result.data == ["a-user"]
            result = await client.call_tool(
                "replace_policy_members", {"policy_id": "one", "members": []}
            )
            assert result.data == []
            result = await client.call_tool(
                "add_team_members",
                {"team_id": "one", "membership_ids": []},
                raise_on_error=False,
            )
            assert result.is_error
            result = await client.call_tool("create_policy", {"data": policy})
            assert result.structured_content["type"] == "CUSTOM"
            assert result.structured_content["statements"] == [statement]

    assert requests == [
        ("GET", "/iam/teams/one/users"),
        ("PUT", "/iam/policies/one/members"),
        ("POST", "/iam/policies"),
    ]
