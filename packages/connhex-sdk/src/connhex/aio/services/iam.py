from typing import TypeVar
from urllib.parse import parse_qs, quote, urlsplit

from pydantic import TypeAdapter, ValidationError

from connhex.aio._base_client import ConnhexClient
from connhex.errors import ConnhexError, InvalidResponseError
from connhex.schemas.iam import (
    CreatePolicy,
    CreateRole,
    CreateTeam,
    IdentitiesPage,
    Identity,
    Policy,
    Role,
    Team,
    UpdatePolicy,
    UpdateRole,
    UpdateTeam,
    validate_iam_id,
)

_IDENTITIES = TypeAdapter(list[Identity])
_ROLE = TypeAdapter(Role)
_ROLES = TypeAdapter(list[Role])
_POLICY = TypeAdapter(Policy)
_POLICIES = TypeAdapter(list[Policy])

_TEAM = TypeAdapter(Team)
_TEAMS = TypeAdapter(list[Team])
_MEMBERS = TypeAdapter(list[str])
_T = TypeVar("_T")


def _path_id(value: str) -> str:
    try:
        validate_iam_id(value)
    except ValueError as exc:
        raise ConnhexError(str(exc)) from exc
    return quote(value, safe="")


class IAMService:
    def __init__(self, client: ConnhexClient):
        self.client = client

    async def get_identity(self, identity_id: str) -> Identity:
        """Get a Connhex identity, excluding credential information."""
        resp = await self.client.request(
            "GET", f"/iam/identities/{identity_id}"
        )
        try:
            return Identity.model_validate(resp.json())
        except (ValueError, ValidationError) as exc:
            raise InvalidResponseError("Invalid identity response") from exc

    async def list_identities(
        self,
        *,
        limit: int = 10,
        offset: int = 0,
        credentials_identifier: str | None = None,
    ) -> IdentitiesPage:
        """List Connhex identities with offset pagination and exact matching.

        Pagination cursors are internal. Each call scans from the first page,
        so larger offsets require more HTTP requests. Concurrent identity
        changes may affect pagination; this is not a snapshot.
        """
        if limit <= 0 or offset < 0:
            raise ValueError("limit must be positive and offset non-negative")

        identities: list[Identity] = []
        seen = 0
        target = offset + limit + 1
        token: str | None = None
        visited: set[str] = set()
        while seen < target:
            params: dict = {"page_size": min(100, target - seen)}
            if token is not None:
                params["page_token"] = token
            if credentials_identifier is not None:
                params["credentials_identifier"] = credentials_identifier
            resp = await self.client.request(
                "GET", "/iam/identities", params=params
            )
            try:
                page = _IDENTITIES.validate_python(resp.json())
            except (ValueError, ValidationError) as exc:
                raise InvalidResponseError(
                    "Invalid identities response"
                ) from exc
            identities.extend(page[max(0, offset - seen) : target - seen])
            seen += len(page)

            next_link = resp.links.get("next")
            if next_link is None:
                break
            tokens = parse_qs(urlsplit(next_link.get("url", "")).query).get(
                "page_token", []
            )
            if len(tokens) != 1 or not tokens[0] or not page:
                raise InvalidResponseError(
                    "Invalid identities pagination continuation"
                )
            token = tokens[0]
            if token in visited:
                raise InvalidResponseError(
                    "Repeated identities pagination cursor"
                )
            visited.add(token)

        has_more = len(identities) > limit
        return IdentitiesPage(
            identities=identities[:limit],
            limit=limit,
            offset=offset,
            has_more=has_more,
            next_offset=offset + limit if has_more else None,
        )

    async def whoami(self) -> dict:
        resp = await self.client.request(
            "GET", "/auth/sessions/whoami", base="accounts"
        )
        return resp.json()

    async def get_identity_schemas(self) -> list:
        resp = await self.client.request(
            "GET", "/auth/schemas", base="accounts"
        )
        return resp.json()

    async def _request_iam(
        self,
        method: str,
        path: str,
        key: str,
        adapter: TypeAdapter[_T],
        *,
        empty_list: bool = False,
        json: dict | None = None,
    ) -> _T:
        # A failed response does not mean the IAM write was never applied.
        resp = await self.client.request(
            method, path, json=json, retry=method == "GET"
        )
        try:
            body = resp.json()
            # The protobuf gateway omits empty repeated fields.
            if empty_list and body == {}:
                return adapter.validate_python([])
            return adapter.validate_python(body[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidResponseError(f"Invalid IAM {key} response") from exc

    async def list_roles(self) -> list[Role]:
        return await self._request_iam(
            "GET", "/iam/roles", "roles", _ROLES, empty_list=True
        )

    async def get_role(self, role_id: str) -> Role:
        return await self._request_iam(
            "GET", f"/iam/roles/{_path_id(role_id)}", "role", _ROLE
        )

    async def create_role(self, data: CreateRole) -> Role:
        return await self._request_iam(
            "POST",
            "/iam/roles",
            "role",
            _ROLE,
            json=data.model_dump(mode="json"),
        )

    async def update_role(self, role_id: str, data: UpdateRole) -> Role:
        return await self._request_iam(
            "PUT",
            f"/iam/roles/{_path_id(role_id)}",
            "role",
            _ROLE,
            json=data.model_dump(mode="json", exclude={"id"}),
        )

    async def delete_role(self, role_id: str) -> None:
        await self.client.request(
            "DELETE", f"/iam/roles/{_path_id(role_id)}", retry=False
        )

    async def list_policies(self) -> list[Policy]:
        return await self._request_iam(
            "GET", "/iam/policies", "policies", _POLICIES, empty_list=True
        )

    async def get_policy(self, policy_id: str) -> Policy:
        return await self._request_iam(
            "GET", f"/iam/policies/{_path_id(policy_id)}", "policy", _POLICY
        )

    async def create_policy(self, data: CreatePolicy) -> Policy:
        return await self._request_iam(
            "POST",
            "/iam/policies",
            "policy",
            _POLICY,
            json=data.model_dump(mode="json"),
        )

    async def update_policy(self, policy_id: str, data: UpdatePolicy) -> Policy:
        """Replace the policy definition, including all members."""
        return await self._request_iam(
            "PUT",
            f"/iam/policies/{_path_id(policy_id)}",
            "policy",
            _POLICY,
            json=data.model_dump(mode="json", exclude={"id"}),
        )

    async def delete_policy(self, policy_id: str) -> None:
        await self.client.request(
            "DELETE", f"/iam/policies/{_path_id(policy_id)}", retry=False
        )

    async def list_policy_members(self, policy_id: str) -> list[str]:
        return await self._request_iam(
            "GET",
            f"/iam/policies/{_path_id(policy_id)}/members",
            "members",
            _MEMBERS,
            empty_list=True,
        )

    async def replace_policy_members(
        self, policy_id: str, members: list[str]
    ) -> list[str]:
        """Replace the entire member list; pass [] to clear it."""
        if members is None:
            raise ConnhexError(
                "Policy members cannot be None; use [] to clear them"
            )
        return await self._request_iam(
            "PUT",
            f"/iam/policies/{_path_id(policy_id)}/members",
            "members",
            _MEMBERS,
            empty_list=True,
            json={"members": members},
        )

    async def add_policy_members(
        self, policy_id: str, members: list[str]
    ) -> list[str]:
        if not members:
            raise ConnhexError("At least one policy member is required")
        return await self._request_iam(
            "POST",
            f"/iam/policies/{_path_id(policy_id)}/members:add",
            "members",
            _MEMBERS,
            empty_list=True,
            json={"members": members},
        )

    async def remove_policy_members(
        self, policy_id: str, members: list[str]
    ) -> list[str]:
        if not members:
            raise ConnhexError("At least one policy member is required")
        return await self._request_iam(
            "POST",
            f"/iam/policies/{_path_id(policy_id)}/members:remove",
            "members",
            _MEMBERS,
            empty_list=True,
            json={"members": members},
        )

    async def list_teams(self) -> list[Team]:
        return await self._request_iam(
            "GET", "/iam/teams", "teams", _TEAMS, empty_list=True
        )

    async def get_team(self, team_id: str) -> Team:
        return await self._request_iam(
            "GET", f"/iam/teams/{_path_id(team_id)}", "team", _TEAM
        )

    async def create_team(self, data: CreateTeam) -> Team:
        return await self._request_iam(
            "POST",
            "/iam/teams",
            "team",
            _TEAM,
            json=data.model_dump(mode="json"),
        )

    async def update_team(self, team_id: str, data: UpdateTeam) -> Team:
        return await self._request_iam(
            "PUT",
            f"/iam/teams/{_path_id(team_id)}",
            "team",
            _TEAM,
            json=data.model_dump(mode="json", exclude={"id"}),
        )

    async def delete_team(self, team_id: str) -> Team:
        return await self._request_iam(
            "DELETE", f"/iam/teams/{_path_id(team_id)}", "team", _TEAM
        )

    async def list_team_members(self, team_id: str) -> list[str]:
        return await self._request_iam(
            "GET",
            f"/iam/teams/{_path_id(team_id)}/users",
            "membership_ids",
            _MEMBERS,
            empty_list=True,
        )

    async def add_team_members(
        self, team_id: str, membership_ids: list[str]
    ) -> list[str]:
        if not membership_ids:
            raise ConnhexError("At least one team membership ID is required")
        return await self._request_iam(
            "POST",
            f"/iam/teams/{_path_id(team_id)}/users:add",
            "membership_ids",
            _MEMBERS,
            empty_list=True,
            json={"membership_ids": membership_ids},
        )

    async def remove_team_members(
        self, team_id: str, membership_ids: list[str]
    ) -> list[str]:
        if not membership_ids:
            raise ConnhexError("At least one team membership ID is required")
        return await self._request_iam(
            "POST",
            f"/iam/teams/{_path_id(team_id)}/users:remove",
            "membership_ids",
            _MEMBERS,
            empty_list=True,
            json={"membership_ids": membership_ids},
        )

    async def list_teams_for_member(self, membership_id: str) -> list[Team]:
        return await self._request_iam(
            "GET",
            f"/iam/users/{_path_id(membership_id)}/teams",
            "teams",
            _TEAMS,
            empty_list=True,
        )
