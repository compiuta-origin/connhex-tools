import json

import httpx
import pytest
from connhex import Connhex
from connhex.errors import (
    APITimeoutError,
    ConnhexError,
    InvalidResponseError,
    PermissionDeniedError,
)
from connhex.schemas.iam import (
    CreatePolicy,
    CreateRole,
    CreateTeam,
    Policy,
    Role,
    Team,
    UpdatePolicy,
    UpdateRole,
    UpdateTeam,
)
from pydantic import ValidationError

RESOURCE = {"id": "one", "name": "One"}
ROLE = {"name": "One", "actions": ["iam:teams:list"], "tenants": []}
POLICY = {
    "name": "One",
    "members": [],
    "statements": [
        {
            "effect": "DENY",
            "role": "",
            "actions": ["iam:teams:list"],
            "resources": ["iam:teams"],
            "tenants": ["*"],
        }
    ],
    "tenants": [],
}
TEAM = {"name": "One", "tenants": []}
SUBJECTS = ["team:local:viewers"]
MEMBERSHIPS = ["a-user"]


@pytest.fixture
def call():
    def invoke(handler, method, *args, max_retries=0):
        with Connhex(token="test", max_retries=max_retries) as client:
            client._http._http.close()
            client._http._http = httpx.Client(
                transport=httpx.MockTransport(handler)
            )
            return getattr(client.iam, method)(*args)

    return invoke


@pytest.mark.parametrize(
    "group, singular, model, create, update, payload",
    [
        ("roles", "role", Role, CreateRole, UpdateRole, ROLE),
        ("policies", "policy", Policy, CreatePolicy, UpdatePolicy, POLICY),
        ("teams", "team", Team, CreateTeam, UpdateTeam, TEAM),
    ],
)
def test_crud(call, group, singular, model, create, update, payload):
    path = f"/iam/{group}"
    response = {singular: RESOURCE}

    def check(operation, args, verb, suffix, body, result):
        def handler(request):
            assert request.method == verb
            assert request.url.path == path + suffix
            assert not request.url.query
            assert (
                json.loads(request.content) if request.content else None
            ) == body
            return httpx.Response(200, json=result)

        return call(handler, operation, *args)

    expected = model(**RESOURCE)
    assert check(f"list_{group}", (), "GET", "", None, {group: [RESOURCE]}) == [
        expected
    ]
    assert check(f"list_{group}", (), "GET", "", None, {}) == []
    assert (
        check(f"get_{singular}", ("one",), "GET", "/one", None, response)
        == expected
    )
    create_payload = {"id": "one", **payload}
    assert (
        check(
            f"create_{singular}",
            (create(**create_payload),),
            "POST",
            "",
            create_payload,
            response,
        )
        == expected
    )
    assert (
        check(
            f"update_{singular}",
            ("one", update(**payload)),
            "PUT",
            "/one",
            payload,
            response,
        )
        == expected
    )
    deleted = expected if singular == "team" else None
    assert (
        check(
            f"delete_{singular}",
            ("one",),
            "DELETE",
            "/one",
            None,
            response if deleted else {},
        )
        == deleted
    )


@pytest.mark.parametrize(
    "operation, verb, suffix, key, value, result",
    [
        (
            "list_policy_members",
            "GET",
            "policies/one/members",
            "members",
            None,
            SUBJECTS,
        ),
        (
            "add_policy_members",
            "POST",
            "policies/one/members:add",
            "members",
            SUBJECTS,
            SUBJECTS,
        ),
        (
            "remove_policy_members",
            "POST",
            "policies/one/members:remove",
            "members",
            SUBJECTS,
            [],
        ),
        (
            "replace_policy_members",
            "PUT",
            "policies/one/members",
            "members",
            [],
            [],
        ),
        (
            "list_team_members",
            "GET",
            "teams/one/users",
            "membership_ids",
            None,
            MEMBERSHIPS,
        ),
        (
            "add_team_members",
            "POST",
            "teams/one/users:add",
            "membership_ids",
            MEMBERSHIPS,
            MEMBERSHIPS,
        ),
        (
            "remove_team_members",
            "POST",
            "teams/one/users:remove",
            "membership_ids",
            MEMBERSHIPS,
            [],
        ),
        (
            "list_teams_for_member",
            "GET",
            "users/one/teams",
            "teams",
            None,
            [Team(**RESOURCE)],
        ),
    ],
)
def test_membership(call, operation, verb, suffix, key, value, result):
    def handler(request):
        assert request.method == verb
        assert request.url.path == f"/iam/{suffix}"
        if value is not None:
            assert json.loads(request.content) == {key: value}
        else:
            assert not request.content
        if key == "teams":
            return httpx.Response(200, json={key: [RESOURCE]})
        return httpx.Response(200, json={key: result} if result else {})

    args = ("one",) if value is None else ("one", value)
    assert call(handler, operation, *args) == result


def test_replace_policy_members_rejects_none_before_sending(call):
    def handler(_):
        pytest.fail("An implicit member list must not be sent")

    with pytest.raises(ConnhexError, match=r"use \[\] to clear"):
        call(handler, "replace_policy_members", "one", None)


def test_iam_errors(call):
    def malformed(_):
        return httpx.Response(200, json={"roles": None})

    def denied(_):
        return httpx.Response(403, json={"message": "denied"})

    with pytest.raises(InvalidResponseError, match="roles"):
        call(malformed, "list_roles")
    with pytest.raises(PermissionDeniedError) as exc:
        call(denied, "delete_policy", "one")
    assert exc.value.detail == "denied"
    with pytest.raises(ConnhexError, match="path segment"):
        call(lambda _: pytest.fail("invalid ID was sent"), "get_team", "..")


@pytest.mark.parametrize("model", [CreatePolicy, UpdatePolicy])
def test_policy_write_requires_explicit_resources(model):
    statement = POLICY["statements"][0].copy()
    del statement["resources"]
    payload = {**POLICY, "statements": [statement]}
    if model is CreatePolicy:
        payload["id"] = "one"

    with pytest.raises(ValidationError) as exc:
        model.model_validate(payload)
    (error,) = exc.value.errors()
    assert error["loc"] == ("statements", 0, "resources")
    assert error["type"] == "missing"

    statement["resources"] = []
    assert model.model_validate(payload).statements[0].resources == []


@pytest.mark.parametrize(
    "model, payload",
    [(CreateRole, ROLE), (CreatePolicy, POLICY), (CreateTeam, TEAM)],
)
@pytest.mark.parametrize("resource_id", ["ops/eu", "ops\\eu", ".", ".."])
def test_create_rejects_ids_that_cannot_be_used_in_paths(
    model, payload, resource_id
):
    with pytest.raises(ValidationError, match="path segment"):
        model(id=resource_id, **payload)


@pytest.mark.parametrize(
    "method, args",
    [
        ("create_team", (CreateTeam(id="one", name="One"),)),
        ("delete_team", ("one",)),
        ("delete_role", ("one",)),
        ("delete_policy", ("one",)),
        ("replace_policy_members", ("one", [])),
    ],
)
def test_iam_write_is_not_retried_after_a_lost_response(call, method, args):
    calls = []

    def handler(request):
        assert not calls, "The write already reached the gateway"
        calls.append(request)
        raise httpx.ReadTimeout("Response lost after commit")

    with pytest.raises(APITimeoutError, match="Response lost after commit"):
        call(handler, method, *args, max_retries=1)
    assert len(calls) == 1


def test_iam_read_is_retried(call):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"team": RESOURCE})

    assert call(handler, "get_team", "one", max_retries=1) == Team(**RESOURCE)
    assert len(calls) == 2
