from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from connhex.schemas._base import ConnhexBaseModel


class IdentityAddress(ConnhexBaseModel):
    value: str
    via: str
    id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class VerifiableIdentityAddress(IdentityAddress):
    verified: bool = False
    status: str | None = None
    verified_at: datetime | None = None


class Identity(ConnhexBaseModel):
    id: str
    schema_id: str | None = None
    schema_url: str | None = None
    state: str | None = None
    state_changed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    organization_id: str | None = None
    traits: dict[str, Any] = Field(default_factory=dict)
    metadata_public: Any = None
    metadata_admin: Any = None
    recovery_addresses: list[IdentityAddress] = Field(default_factory=list)
    verifiable_addresses: list[VerifiableIdentityAddress] = Field(
        default_factory=list
    )

    @model_validator(mode="before")
    @classmethod
    def _omit_credentials(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k != "credentials"}
        return value


class IdentitiesPage(ConnhexBaseModel):
    identities: list[Identity]
    limit: int
    offset: int
    has_more: bool
    next_offset: int | None = None


class _IAMResource(ConnhexBaseModel):
    id: str
    name: str
    tenants: list[str] = Field(default_factory=list)


class Team(_IAMResource):
    pass


class Role(_IAMResource):
    type: Literal["COMPIUTA_MANAGED", "CUSTOM"] = "COMPIUTA_MANAGED"
    actions: list[str] = Field(default_factory=list)


class PolicyStatement(ConnhexBaseModel):
    effect: Literal["ALLOW", "DENY"] = "ALLOW"
    role: str = ""
    actions: list[str] = Field(default_factory=list)
    resources: list[str] = Field(default_factory=list)
    tenants: list[str] = Field(default_factory=list)


class Policy(_IAMResource):
    type: Literal["COMPIUTA_MANAGED", "CUSTOM"] = "COMPIUTA_MANAGED"
    members: list[str] = Field(default_factory=list)
    statements: list[PolicyStatement] = Field(default_factory=list)


class _IAMUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    tenants: list[str] = Field(
        description="Complete tenant list. Use [] for no tenant assignments."
    )


def validate_iam_id(value: str) -> str:
    if value in ("", ".", "..") or "/" in value or "\\" in value:
        raise ValueError("IAM ID must be a non-empty path segment")
    return value


IAMId = Annotated[str, Field(min_length=1), AfterValidator(validate_iam_id)]


class UpdateTeam(_IAMUpdate):
    pass


class CreateTeam(UpdateTeam):
    id: IAMId
    tenants: list[str] = Field(default_factory=list)


class UpdateRole(_IAMUpdate):
    actions: list[str] = Field(min_length=1)


class CreateRole(UpdateRole):
    id: IAMId
    tenants: list[str] = Field(default_factory=list)


class PolicyStatementInput(PolicyStatement):
    model_config = ConfigDict(extra="forbid")

    effect: Literal["ALLOW", "DENY"]
    resources: list[str] = Field(
        description="Resources to match. An empty list matches all resources."
    )
    tenants: list[str] = Field(min_length=1)


class UpdatePolicy(_IAMUpdate):
    members: list[str] = Field(
        description="Complete list of IAM subjects, e.g. team:local:viewers."
    )
    statements: list[PolicyStatementInput] = Field(min_length=1)


class CreatePolicy(UpdatePolicy):
    id: IAMId
    tenants: list[str] = Field(default_factory=list)
    members: list[str] = Field(default_factory=list)
