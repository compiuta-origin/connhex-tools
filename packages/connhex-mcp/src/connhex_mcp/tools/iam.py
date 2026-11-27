from typing import Annotated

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
from mcp.types import ToolAnnotations
from pydantic import Field

from connhex_mcp.client import get_connhex
from connhex_mcp.mcp_instance import mcp

_READ = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, openWorldHint=False
)
_ADD = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, openWorldHint=False
)
_CHANGE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, openWorldHint=False
)

PolicyMembers = Annotated[
    list[str],
    Field(min_length=1, description="IAM subjects, e.g. team:local:viewers."),
]
MembershipIDs = Annotated[
    list[str], Field(min_length=1, description="User membership IDs.")
]


@mcp.tool(title="List IAM Roles", annotations=_READ)
async def list_roles() -> list[Role]:
    """List Connhex IAM roles and their allowed actions."""
    return await get_connhex().iam.list_roles()


@mcp.tool(title="Get IAM Role", annotations=_READ)
async def get_role(role_id: str) -> Role:
    """Get a Connhex IAM role by ID."""
    return await get_connhex().iam.get_role(role_id)


@mcp.tool(title="Create IAM Role", annotations=_ADD)
async def create_role(data: CreateRole) -> Role:
    """Create a custom Connhex IAM role."""
    return await get_connhex().iam.create_role(data)


@mcp.tool(title="Update IAM Role", annotations=_CHANGE)
async def update_role(role_id: str, data: UpdateRole) -> Role:
    """Replace a role definition, including its actions and tenants."""
    return await get_connhex().iam.update_role(role_id, data)


@mcp.tool(title="Delete IAM Role", annotations=_CHANGE)
async def delete_role(role_id: str) -> str:
    """Delete a Connhex IAM role by ID."""
    await get_connhex().iam.delete_role(role_id)
    return f"Role {role_id} deleted."


@mcp.tool(title="List IAM Policies", annotations=_READ)
async def list_policies() -> list[Policy]:
    """List Connhex IAM policies."""
    return await get_connhex().iam.list_policies()


@mcp.tool(title="Get IAM Policy", annotations=_READ)
async def get_policy(policy_id: str) -> Policy:
    """Get a Connhex IAM policy by ID."""
    return await get_connhex().iam.get_policy(policy_id)


@mcp.tool(title="Create IAM Policy", annotations=_CHANGE)
async def create_policy(data: CreatePolicy) -> Policy:
    """Create a custom policy. Its statements can grant or deny access."""
    return await get_connhex().iam.create_policy(data)


@mcp.tool(title="Update IAM Policy", annotations=_CHANGE)
async def update_policy(policy_id: str, data: UpdatePolicy) -> Policy:
    """Replace the entire policy, including members, statements and tenants."""
    return await get_connhex().iam.update_policy(policy_id, data)


@mcp.tool(title="Delete IAM Policy", annotations=_CHANGE)
async def delete_policy(policy_id: str) -> str:
    """Delete a policy and its effect on access."""
    await get_connhex().iam.delete_policy(policy_id)
    return f"Policy {policy_id} deleted."


@mcp.tool(title="List IAM Policy Members", annotations=_READ)
async def list_policy_members(policy_id: str) -> list[str]:
    """List the IAM subjects affected by a policy."""
    return await get_connhex().iam.list_policy_members(policy_id)


@mcp.tool(title="Replace IAM Policy Members", annotations=_CHANGE)
async def replace_policy_members(
    policy_id: str,
    members: Annotated[
        list[str], "Complete list of IAM subjects, e.g. team:local:viewers."
    ],
) -> list[str]:
    """Replace every policy member. An empty list removes all members."""
    return await get_connhex().iam.replace_policy_members(policy_id, members)


@mcp.tool(title="Add IAM Policy Members", annotations=_CHANGE)
async def add_policy_members(
    policy_id: str, members: PolicyMembers
) -> list[str]:
    """Add IAM subjects to a policy. This can grant or deny access."""
    return await get_connhex().iam.add_policy_members(policy_id, members)


@mcp.tool(title="Remove IAM Policy Members", annotations=_CHANGE)
async def remove_policy_members(
    policy_id: str, members: PolicyMembers
) -> list[str]:
    """Remove subjects from a policy. This changes their effective access."""
    return await get_connhex().iam.remove_policy_members(policy_id, members)


@mcp.tool(title="List IAM Teams", annotations=_READ)
async def list_teams() -> list[Team]:
    """List Connhex IAM teams."""
    return await get_connhex().iam.list_teams()


@mcp.tool(title="Get IAM Team", annotations=_READ)
async def get_team(team_id: str) -> Team:
    """Get a Connhex IAM team by ID."""
    return await get_connhex().iam.get_team(team_id)


@mcp.tool(title="Create IAM Team", annotations=_ADD)
async def create_team(data: CreateTeam) -> Team:
    """Create a Connhex IAM team."""
    return await get_connhex().iam.create_team(data)


@mcp.tool(title="Update IAM Team", annotations=_CHANGE)
async def update_team(team_id: str, data: UpdateTeam) -> Team:
    """Replace a team's name and tenant assignments."""
    return await get_connhex().iam.update_team(team_id, data)


@mcp.tool(title="Delete IAM Team", annotations=_CHANGE)
async def delete_team(team_id: str) -> Team:
    """Delete a team and its memberships."""
    return await get_connhex().iam.delete_team(team_id)


@mcp.tool(title="List IAM Team Members", annotations=_READ)
async def list_team_members(team_id: str) -> list[str]:
    """List the membership IDs of a team's users."""
    return await get_connhex().iam.list_team_members(team_id)


@mcp.tool(title="Add IAM Team Members", annotations=_CHANGE)
async def add_team_members(
    team_id: str, membership_ids: MembershipIDs
) -> list[str]:
    """Add users by membership ID. Team policies can grant or deny access."""
    return await get_connhex().iam.add_team_members(team_id, membership_ids)


@mcp.tool(title="Remove IAM Team Members", annotations=_CHANGE)
async def remove_team_members(
    team_id: str, membership_ids: MembershipIDs
) -> list[str]:
    """Remove users from a team by membership ID. This can revoke access."""
    return await get_connhex().iam.remove_team_members(team_id, membership_ids)


@mcp.tool(title="List IAM Teams for Member", annotations=_READ)
async def list_teams_for_member(membership_id: str) -> list[Team]:
    """List all teams for a user by membership ID."""
    return await get_connhex().iam.list_teams_for_member(membership_id)
