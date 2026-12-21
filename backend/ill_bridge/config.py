from __future__ import annotations

import os
from collections.abc import Mapping
from functools import lru_cache
from types import MappingProxyType
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ill_bridge import __version__
from ill_bridge.common.exceptions import FolioTenantConfigNotFoundError
from ill_bridge.common.models import FolioPatronGroup

Environment = Literal["local", "test", "staging", "production"]
AuthMode = Literal["oidc", "mock"]
KeycloakAdminLoginMethod = Literal["cli", "user"]


LIBRIS_BASE_URL = "https://iller.libris.kb.se/librisfjarrlan/api"

# TODO: Move it to the database and make it configurable per tenant. For now, we hardcode it here.
FOLIO_TENANT_PATRON_GROUPS: Mapping[str, FolioPatronGroup] = MappingProxyType(
    {
        "bth": FolioPatronGroup(
            name="Bibliotek", uuid="20b7c9c9-8dd9-422f-a672-16ffadd8302a"
        ),
        "mdu": FolioPatronGroup(
            name="Andra bibliotek", uuid="ec9e5bab-93ac-4de8-8cce-bedc39640d96"
        ),
        "hh": FolioPatronGroup(
            name="Bibliotek", uuid="8969727e-1ebf-4f68-9be8-69790f0d8da9"
        ),
    }
)


def get_folio_tenant_config(folio_tenant_key: str) -> FolioPatronGroup:
    key = folio_tenant_key.strip().lower()
    try:
        return FOLIO_TENANT_PATRON_GROUPS[key]
    except KeyError as exc:
        raise FolioTenantConfigNotFoundError(
            f"No FOLIO configuration exists for tenant {folio_tenant_key!r}"
        ) from exc


class Settings(BaseSettings):
    """Runtime configuration, validated once at startup."""

    # Precedence -> [Settings(...) keyword arguments, os.environ, .env file, field defaults]
    model_config = SettingsConfigDict(
        env_prefix="ILL_",
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,  # Make Settings(libris_sigel="Hal") = Settings(ILL_LIBRIS_SIGEL="Hal") = Settings(HALMSTAD_LIBRIS_USERNAME="Hal")
        extra="forbid",  # Forbid unknown fields in Settings(...) constructor extra = "forbid" | "allow" | "ignore"
    )

    # --- Libris provider -------------------------------------------------
    # SecretStr keeps the key out of repr(), tracebacks and log dumps.
    libris_api_key: SecretStr = Field(
        validation_alias=AliasChoices(
            "ILL_LIBRIS_API_KEY",
            "HALMSTAD_LIBRIS_PASSWORD",  # secretspec.toml name
        ),
    )
    libris_sigel: str = Field(
        validation_alias=AliasChoices(
            "ILL_LIBRIS_SIGEL",
            "HALMSTAD_LIBRIS_USERNAME",
        ),
    )
    libris_allowed_sigels: list[str] = Field(default_factory=list)
    libris_base_url: str = LIBRIS_BASE_URL
    libris_writes_enabled: bool = False  # Libris has no undo. Opt in explicitly.
    libris_poll_interval_seconds: int = Field(default=60, ge=10)

    # --- Ill-bridge ----------------------------------------------------
    api_title: str = "ILL Bridge"
    api_version: str = __version__
    api_root_path: str = ""
    cors_origins: list[str] = Field(default_factory=list)
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    database_url: str | None = None
    redis_url: str | None = None
    api_admin_username: str | None = Field(
        default="admin",
        validation_alias=AliasChoices(
            "ILL_API_ADMIN_USERNAME",
            "API_ADMIN_USERNAME",
            "api_admin_username",
        ),
    )
    api_admin_password: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_API_ADMIN_PASSWORD",
            "API_ADMIN_PASSWORD",
            "api_admin_password",
        ),
    )
    api_admin_password_hashed: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_API_ADMIN_PASSWORD_HASHED",
            "API_ADMIN_PASSWORD_HASHED",
            "api_admin_password_hashed",
        ),
    )

    # --- FOLIO --------------------------------------------------------
    tenant_name: str = Field(
        default="bth",
        validation_alias=AliasChoices("ILL_TENANT_NAME", "TENANT_NAME"),
    )
    folio_tenant: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ILL_FOLIO_TENANT", "FOLIO_TENANT"),
    )
    folio_tenant_realm: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_FOLIO_TENANT_REALM",
            "ILL_FOLIO_REALM",
            "FOLIO_TENANT_REALM",
        ),
    )
    folio_tenant_username: str | None = Field(
        default="sidecar-module-access-client",
        validation_alias=AliasChoices(
            "ILL_FOLIO_TENANT_USERNAME",
            "ILL_FOLIO_USERNAME",
            "FOLIO_TENANT_USERNAME",
        ),
    )
    folio_tenant_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_FOLIO_TENANT_SECRET",
            "ILL_FOLIO_SECRET",
            "FOLIO_TENANT_SECRET",
        ),
    )
    folio_tenant_bth: str = Field(
        default="bth",
        validation_alias=AliasChoices("ILL_FOLIO_TENANT_BTH", "FOLIO_TENANT_BTH"),
    )
    folio_realm_bth: str = Field(
        default="bth",
        validation_alias=AliasChoices(
            "ILL_FOLIO_REALM_BTH",
            "ILL_FOLIO_TENANT_REALM_BTH",
            "FOLIO_REALM_BTH",
        ),
    )
    folio_username_bth: str = Field(
        default="sidecar-module-access-client",
        validation_alias=AliasChoices(
            "ILL_FOLIO_USERNAME_BTH",
            "ILL_FOLIO_TENANT_USERNAME_BTH",
            "FOLIO_USERNAME_BTH",
        ),
    )
    folio_secret_bth: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_FOLIO_SECRET_BTH",
            "ILL_FOLIO_TENANT_SECRET_BTH",
            "FOLIO_SECRET_BTH",
        ),
    )
    folio_default_number_generator_bth: str = Field(
        default="fcd2d3d5-c7b8-4328-9b4a-067441f35bfb",
        validation_alias=AliasChoices(
            "ILL_FOLIO_DEFAULT_NUMBER_GENERATOR_BTH",
            "FOLIO_DEFAULT_NUMBER_GENERATOR_BTH",
        ),
    )
    folio_default_number_sequence_bth: str = Field(
        default="29d3841e-9124-4dca-a3e7-db95c4ae5016",
        validation_alias=AliasChoices(
            "ILL_FOLIO_DEFAULT_NUMBER_SEQUENCE_BTH",
            "FOLIO_DEFAULT_NUMBER_SEQUENCE_BTH",
        ),
    )
    folio_tenant_hh: str = Field(
        default="diku",
        validation_alias=AliasChoices("ILL_FOLIO_TENANT_HH", "FOLIO_TENANT_HH"),
    )
    folio_realm_hh: str = Field(
        default="diku",
        validation_alias=AliasChoices(
            "ILL_FOLIO_REALM_HH",
            "ILL_FOLIO_TENANT_REALM_HH",
            "FOLIO_REALM_HH",
        ),
    )
    folio_username_hh: str = Field(
        default="sidecar-module-access-client",
        validation_alias=AliasChoices(
            "ILL_FOLIO_USERNAME_HH",
            "ILL_FOLIO_TENANT_USERNAME_HH",
            "FOLIO_USERNAME_HH",
        ),
    )
    folio_secret_hh: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_FOLIO_SECRET_HH",
            "ILL_FOLIO_TENANT_SECRET_HH",
            "FOLIO_SECRET_HH",
        ),
    )
    folio_default_number_generator_hh: str = Field(
        default="7253d23c-1b81-4575-83f6-19f61c780caa",
        validation_alias=AliasChoices(
            "ILL_FOLIO_DEFAULT_NUMBER_GENERATOR_HH",
            "FOLIO_DEFAULT_NUMBER_GENERATOR_HH",
        ),
    )
    folio_default_number_sequence_hh: str = Field(
        default="2721d06b-ab1a-4485-8daa-2f9c6f3a17c6",
        validation_alias=AliasChoices(
            "ILL_FOLIO_DEFAULT_NUMBER_SEQUENCE_HH",
            "FOLIO_DEFAULT_NUMBER_SEQUENCE_HH",
        ),
    )
    folio_tenant_mdu: str = Field(
        default="diku",
        validation_alias=AliasChoices("ILL_FOLIO_TENANT_MDU", "FOLIO_TENANT_MDU"),
    )
    folio_realm_mdu: str = Field(
        default="diku",
        validation_alias=AliasChoices(
            "ILL_FOLIO_REALM_MDU",
            "ILL_FOLIO_TENANT_REALM_MDU",
            "FOLIO_REALM_MDU",
        ),
    )
    folio_username_mdu: str = Field(
        default="sidecar-module-access-client",
        validation_alias=AliasChoices(
            "ILL_FOLIO_USERNAME_MDU",
            "ILL_FOLIO_TENANT_USERNAME_MDU",
            "FOLIO_USERNAME_MDU",
        ),
    )
    folio_secret_mdu: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_FOLIO_SECRET_MDU",
            "ILL_FOLIO_TENANT_SECRET_MDU",
            "FOLIO_SECRET_MDU",
        ),
    )

    # --- SMTP ---------------------------------------------------------
    smtp_host: str = Field(
        default="mailpit",
        validation_alias=AliasChoices("ILL_SMTP_HOST", "SMTP_HOST", "ill_smtp_host"),
    )
    smtp_port: int = Field(
        default=1025,
        validation_alias=AliasChoices("ILL_SMTP_PORT", "SMTP_PORT", "ill_smtp_port"),
    )
    smtp_username: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_SMTP_USERNAME",
            "SMTP_USERNAME",
            "ill_smtp_username",
        ),
    )
    smtp_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_SMTP_SECRET",
            "SMTP_SECRET",
            "ill_smtp_secret",
        ),
    )

    # --- Keycloak (admin provisioning) -------------------------------
    # Aliases accept the bare KEYCLOAK_* names used by the ops scripts as
    # well as the ILL_-prefixed form.
    keycloak_url: str = Field(
        default="http://localhost:8081",
        validation_alias=AliasChoices("ILL_KEYCLOAK_URL", "KEYCLOAK_URL"),
    )
    keycloak_realm: str = Field(
        default="ill-bridge",
        validation_alias=AliasChoices("ILL_KEYCLOAK_REALM", "KEYCLOAK_REALM"),
    )
    keycloak_admin_realm: str = Field(
        default="ill-bridge",
        validation_alias=AliasChoices(
            "ILL_KEYCLOAK_ADMIN_REALM", "KEYCLOAK_ADMIN_REALM"
        ),
    )
    keycloak_admin_login_method: KeycloakAdminLoginMethod = Field(
        default="user",
        validation_alias=AliasChoices(
            "ILL_KEYCLOAK_ADMIN_LOGIN_METHOD",
            "KEYCLOAK_ADMIN_LOGIN_METHOD",
            "keycloak_admin_login_method",
        ),
    )
    keycloak_admin_client_id: str | None = Field(
        default="ill-bridge-provisioner",
        validation_alias=AliasChoices(
            "ILL_KEYCLOAK_ADMIN_CLIENT_ID", "KEYCLOAK_ADMIN_CLIENT_ID"
        ),
    )
    # SecretStr keeps the client secret out of repr(), tracebacks and logs.
    keycloak_admin_client_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ILL_KEYCLOAK_ADMIN_CLIENT_SECRET", "KEYCLOAK_ADMIN_CLIENT_SECRET"
        ),
    )
    keycloak_api_audience: str = Field(
        default="ill-bridge-api",
        validation_alias=AliasChoices(
            "ILL_KEYCLOAK_API_AUDIENCE", "KEYCLOAK_API_AUDIENCE"
        ),
    )
    keycloak_timeout: float = Field(
        default=30.0,
        validation_alias=AliasChoices("ILL_KEYCLOAK_TIMEOUT", "KEYCLOAK_TIMEOUT"),
    )
    keycloak_verify_ssl: bool = Field(
        default=False,
        validation_alias=AliasChoices("ILL_KEYCLOAK_VERIFY_SSL", "KEYCLOAK_VERIFY_SSL"),
    )

    # --- Environment -----------------------------------------------------
    environment: Environment = "local"
    auth_mode: AuthMode = "oidc"
    log_level: str = "INFO"

    @field_validator("libris_sigel")
    @classmethod
    def _strip_sigel(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def _check_consistency(self) -> Settings:
        if not self.libris_allowed_sigels:
            self.libris_allowed_sigels = [self.libris_sigel]

        cleaned = [s.strip() for s in self.libris_allowed_sigels if s.strip()]
        if self.libris_sigel not in cleaned:
            raise ValueError(
                f"libris_sigel {self.libris_sigel!r} is not in "
                f"libris_allowed_sigels {cleaned}"
            )
        self.libris_allowed_sigels = cleaned

        if self.auth_mode == "mock" and self.environment != "local":
            raise ValueError(
                f"auth_mode='mock' is forbidden outside local "
                f"(environment={self.environment!r})"
            )

        if self.environment in ("staging", "production"):
            missing = [
                name
                for name, value in (
                    ("ILL_DATABASE_URL", self.database_url),
                    ("ILL_REDIS_URL", self.redis_url),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    f"{', '.join(missing)} required when environment="
                    f"{self.environment!r}"
                )

            if not self.libris_base_url.startswith("https://"):
                raise ValueError(
                    "libris_base_url must use https outside local development"
                )

        # The API is served with allow_credentials=True, and browsers reject
        # a wildcard origin in that combination.
        self.cors_origins = [
            origin.strip() for origin in self.cors_origins if origin.strip()
        ]
        if "*" in self.cors_origins:
            raise ValueError(
                'cors_origins cannot contain "*" because credentials are '
                "allowed; list explicit origins instead"
            )

        return self

    def is_sigel_allowed(self, sigel: str) -> bool:
        """Guard for any request that selects data by library code."""
        return sigel.strip() in self.libris_allowed_sigels

    def get_folio_credentials(
        self, tenant_key: str | None = None
    ) -> tuple[str, str | None, str | None, str | None, str | None]:
        """Resolve (library_tenant, folio_tenant, folio_realm, username, secret) for a tenant."""
        library_tenant = (tenant_key or self.tenant_name or "bth").strip().lower()
        default_secret = (
            self.folio_tenant_secret.get_secret_value()
            if self.folio_tenant_secret is not None
            else None
        )

        tenant_field = getattr(self, f"folio_tenant_{library_tenant}", None)
        realm_field = getattr(self, f"folio_realm_{library_tenant}", None)
        username_field = getattr(self, f"folio_username_{library_tenant}", None)
        secret_field = getattr(self, f"folio_secret_{library_tenant}", None)

        folio_tenant = tenant_field or self.folio_tenant
        folio_realm = realm_field or self.folio_tenant_realm
        username = username_field or self.folio_tenant_username
        secret = (
            secret_field.get_secret_value()
            if secret_field is not None
            else default_secret
        )
        return library_tenant, folio_tenant, folio_realm, username, secret

    def get_folio_number_generator(
        self, tenant_key: str | None = None
    ) -> tuple[str | None, str | None]:
        """Resolve (generator, sequence) for a tenant."""
        library_tenant = (tenant_key or self.tenant_name or "bth").strip().lower()
        generator = getattr(
            self, f"folio_default_number_generator_{library_tenant}", None
        )
        sequence = getattr(
            self, f"folio_default_number_sequence_{library_tenant}", None
        )
        return generator, sequence


def _accepted_env_names() -> set[str]:
    """Every ILL_* variable name the Settings model will actually read [fields + aliases]."""
    prefix = Settings.model_config.get("env_prefix", "")
    names: set[str] = set()
    for field_name, field in Settings.model_fields.items():
        names.add(f"{prefix}{field_name}".upper())
        alias = field.validation_alias
        if isinstance(alias, AliasChoices):
            names.update(str(choice).upper() for choice in alias.choices)
        elif isinstance(alias, str):
            names.add(alias.upper())
    return names


def check_for_unknown_env_vars() -> list[str]:
    """
    Return ILL_* variables in the environment that nothing will read.
    Catch cases where env contains ILL_LIBRIS_API_KEI instead of ILL_LIBRIS_API_KEY
    """
    prefix = Settings.model_config.get("env_prefix", "")
    accepted = _accepted_env_names()
    return sorted(
        name
        for name in os.environ
        if name.startswith(prefix) and name.upper() not in accepted
    )


@lru_cache
def get_settings(*, strict_env: bool = True) -> Settings:
    """Return the validated settings, loaded once per process.

    Lazy so that importing this module never requires a populated
    environment. Use as a FastAPI dependency:

        @app.get("/health")
        def health(settings: Settings = Depends(get_settings)): ...

    Set ``strict_env=False`` to tolerate unrecognised ``ILL_*`` variables,
    for example when several services share one environment.
    """
    if strict_env:
        unknown = check_for_unknown_env_vars()
        if unknown:
            raise ValueError(
                f"unrecognised environment variables (typo?): {', '.join(unknown)}"
            )
    return Settings()


if __name__ == "__main__":
    settings = get_settings(strict_env=False)
    print(settings.model_dump_json(indent=2, exclude_none=True))
    print("Environment variables read by Settings:", _accepted_env_names())
    unknown = check_for_unknown_env_vars()
    if unknown:
        print("Unrecognised environment variables (typo?):", unknown)
    print(settings.database_url)
