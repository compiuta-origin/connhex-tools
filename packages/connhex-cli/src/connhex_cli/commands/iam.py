from collections.abc import Callable, Sequence
from typing import TypeVar

import typer
from connhex.schemas.iam import (
    CreatePolicy,
    CreateRole,
    CreateTeam,
    UpdatePolicy,
    UpdateRole,
    UpdateTeam,
)
from connhex.sync.services.iam import IAMService
from pydantic import BaseModel, ValidationError

from connhex_cli.client import connhex_client
from connhex_cli.output import render

_Create = TypeVar("_Create", bound=BaseModel)
_Update = TypeVar("_Update", bound=BaseModel)
_Payload = TypeVar("_Payload", bound=BaseModel)


def _payload(model: type[_Payload], value: str) -> _Payload:
    try:
        return model.model_validate_json(value)
    except ValidationError as exc:
        raise typer.BadParameter(str(exc), param_hint="PAYLOAD") from exc


def _crud_app(
    singular: str,
    plural: str,
    *,
    create_model: type[_Create],
    update_model: type[_Update],
    list_resources: Callable[[IAMService], Sequence[BaseModel]],
    get_resource: Callable[[IAMService, str], BaseModel],
    create_resource: Callable[[IAMService, _Create], BaseModel],
    update_resource: Callable[[IAMService, str, _Update], BaseModel],
    delete_resource: Callable[[IAMService, str], BaseModel | None],
) -> typer.Typer:
    app = typer.Typer(help=f"Manage Connhex IAM {plural}.")

    @app.command("list", help=f"List {plural}.")
    def list_all(ctx: typer.Context) -> None:
        render(list_resources(connhex_client(ctx).iam), ctx.obj.output)

    @app.command("get", help=f"Get a {singular} by ID.")
    def get(ctx: typer.Context, resource_id: str) -> None:
        render(
            get_resource(connhex_client(ctx).iam, resource_id), ctx.obj.output
        )

    @app.command("create", help=f"Create a {singular}.")
    def create(
        ctx: typer.Context,
        payload: str = typer.Argument(..., help="JSON payload including id."),
    ) -> None:
        data = _payload(create_model, payload)
        render(create_resource(connhex_client(ctx).iam, data), ctx.obj.output)

    @app.command("update", help=f"Replace the {singular} definition.")
    def update(
        ctx: typer.Context,
        resource_id: str,
        payload: str = typer.Argument(
            ..., help="Full JSON definition, including tenants (can be [])."
        ),
    ) -> None:
        data = _payload(update_model, payload)
        render(
            update_resource(connhex_client(ctx).iam, resource_id, data),
            ctx.obj.output,
        )

    @app.command("delete", help=f"Delete a {singular} by ID.")
    def delete(ctx: typer.Context, resource_id: str) -> None:
        deleted = delete_resource(connhex_client(ctx).iam, resource_id)
        if deleted is None:
            render({"id": resource_id, "deleted": True}, ctx.obj.output)
        else:
            render(deleted, ctx.obj.output)

    return app


roles_app = _crud_app(
    "role",
    "roles",
    create_model=CreateRole,
    update_model=UpdateRole,
    list_resources=IAMService.list_roles,
    get_resource=IAMService.get_role,
    create_resource=IAMService.create_role,
    update_resource=IAMService.update_role,
    delete_resource=IAMService.delete_role,
)
policies_app = _crud_app(
    "policy",
    "policies",
    create_model=CreatePolicy,
    update_model=UpdatePolicy,
    list_resources=IAMService.list_policies,
    get_resource=IAMService.get_policy,
    create_resource=IAMService.create_policy,
    update_resource=IAMService.update_policy,
    delete_resource=IAMService.delete_policy,
)
teams_app = _crud_app(
    "team",
    "teams",
    create_model=CreateTeam,
    update_model=UpdateTeam,
    list_resources=IAMService.list_teams,
    get_resource=IAMService.get_team,
    create_resource=IAMService.create_team,
    update_resource=IAMService.update_team,
    delete_resource=IAMService.delete_team,
)


@policies_app.command("list-members")
def list_policy_members(ctx: typer.Context, policy_id: str) -> None:
    """List the IAM subjects affected by a policy."""
    result = connhex_client(ctx).iam.list_policy_members(policy_id)
    render(result, ctx.obj.output)


@policies_app.command("add-members")
def add_policy_members(
    ctx: typer.Context,
    policy_id: str,
    members: list[str] = typer.Argument(..., help="IAM subject(s) to add."),
) -> None:
    """Add IAM subjects to a policy."""
    result = connhex_client(ctx).iam.add_policy_members(policy_id, members)
    render(result, ctx.obj.output)


@policies_app.command("remove-members")
def remove_policy_members(
    ctx: typer.Context,
    policy_id: str,
    members: list[str] = typer.Argument(..., help="IAM subject(s) to remove."),
) -> None:
    """Remove IAM subjects from a policy."""
    result = connhex_client(ctx).iam.remove_policy_members(policy_id, members)
    render(result, ctx.obj.output)


@policies_app.command("replace-members")
def replace_policy_members(
    ctx: typer.Context,
    policy_id: str,
    members: list[str] | None = typer.Argument(None, help="New IAM subjects."),
    clear: bool = typer.Option(False, "--clear", help="Remove all members."),
) -> None:
    """Replace all policy members. Use --clear to remove everyone."""
    if bool(members) == clear:
        raise typer.BadParameter("Provide members or --clear, but not both.")
    result = connhex_client(ctx).iam.replace_policy_members(
        policy_id, members or []
    )
    render(result, ctx.obj.output)


@teams_app.command("list-members")
def list_team_members(ctx: typer.Context, team_id: str) -> None:
    """List the membership IDs of a team's users."""
    result = connhex_client(ctx).iam.list_team_members(team_id)
    render(result, ctx.obj.output)


@teams_app.command("add-members")
def add_team_members(
    ctx: typer.Context,
    team_id: str,
    membership_ids: list[str] = typer.Argument(
        ..., help="User membership IDs."
    ),
) -> None:
    """Add users to a team."""
    result = connhex_client(ctx).iam.add_team_members(team_id, membership_ids)
    render(result, ctx.obj.output)


@teams_app.command("remove-members")
def remove_team_members(
    ctx: typer.Context,
    team_id: str,
    membership_ids: list[str] = typer.Argument(
        ..., help="User membership IDs."
    ),
) -> None:
    """Remove users from a team."""
    result = connhex_client(ctx).iam.remove_team_members(
        team_id, membership_ids
    )
    render(result, ctx.obj.output)


@teams_app.command("for-member")
def list_teams_for_member(ctx: typer.Context, membership_id: str) -> None:
    """List teams for a user by membership ID."""
    result = connhex_client(ctx).iam.list_teams_for_member(membership_id)
    render(result, ctx.obj.output)
